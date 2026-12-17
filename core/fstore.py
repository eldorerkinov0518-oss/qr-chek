"""Hisob-fakturalar bazasi (cheklar bilan bitta SQLite faylda, alohida jadval)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal

from .faktura import Faktura, ids_from_pdf_text, parse_didox_xls

SCHEMA = """
CREATE TABLE IF NOT EXISTS fakturas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL,
  number TEXT NOT NULL,
  fdate TEXT NOT NULL,
  seller TEXT NOT NULL DEFAULT '',
  seller_inn TEXT NOT NULL DEFAULT '',
  buyer_inn TEXT NOT NULL DEFAULT '',
  cost REAL NOT NULL DEFAULT 0,
  vat REAL NOT NULL DEFAULT 0,
  excise REAL NOT NULL DEFAULT 0,
  total REAL NOT NULL DEFAULT 0,
  items INTEGER NOT NULL DEFAULT 0,
  data TEXT NOT NULL,
  xls BLOB NOT NULL,
  file_name TEXT NOT NULL DEFAULT '',
  roaming_id TEXT NOT NULL DEFAULT '',
  didox_id TEXT NOT NULL DEFAULT '',
  kirim TEXT NOT NULL DEFAULT '',
  kirim_by TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  created_by INTEGER,
  created_by_name TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS fakturas_date ON fakturas(fdate);
CREATE INDEX IF NOT EXISTS fakturas_roaming ON fakturas(roaming_id);
CREATE INDEX IF NOT EXISTS fakturas_seller ON fakturas(seller_inn, number);
"""

LIST_COLS = (
    "id, kind, number, fdate, seller, seller_inn, buyer_inn, cost, vat, excise, total, items, file_name, "
    "roaming_id, didox_id, kirim, kirim_by, note, created_by, created_by_name, created_at"
)


class FDuplicate(Exception):
    def __init__(self, row: dict):
        self.row = row
        super().__init__("Bu faktura avval kiritilgan")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _jsonable(o):
    if isinstance(o, Decimal):
        return str(o)
    return o.isoformat() if hasattr(o, "isoformat") else str(o)


def pdf_info(data: bytes) -> dict:
    """PDF dan: Didox/Rouming ID, faktura raqami va sanasi, sotuvchi STIR (bog'lash uchun)."""
    import io

    from pypdf import PdfReader

    text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages[:2])
    didox, roaming = ids_from_pdf_text(text)
    m = re.search(r"№\s*(\S+)\s+от\s+(\d{2})\.(\d{2})\.(\d{4})", text)
    inns = re.findall(r"\(ИНН\):?\s*(\d{9})|\b(\d{9})\b", text)
    first_inn = next((a or b for a, b in inns), "")
    return {
        "didox_id": didox,
        "roaming_id": roaming,
        "number": m.group(1) if m else "",
        "date": f"{m.group(4)}-{m.group(3)}-{m.group(2)}" if m else "",
        "seller_inn": first_inn,
    }


class FakturaStore:
    def __init__(self, store):
        self.s = store
        self.db = store.db
        self.db.executescript(SCHEMA)
        from .store import add_sync_columns

        add_sync_columns(self.db, "fakturas")
        self.db.commit()

    # --- kiritish ---
    def add_xls(self, content: bytes, file_name: str, by: tuple[int | None, str]) -> tuple[int, Faktura]:
        fk = parse_didox_xls(content)
        dup = self.find(fk.seller_inn, fk.number, fk.date.isoformat())
        if dup:
            raise FDuplicate(dup)
        data = json.dumps(asdict(fk), default=_jsonable, ensure_ascii=False)
        with self.s._lock:
            cur = self.db.execute(
                "INSERT INTO fakturas (key, kind, number, fdate, seller, seller_inn, buyer_inn, cost, vat, excise, total, "
                "items, data, xls, file_name, created_by, created_by_name, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    fk.key, fk.kind, fk.number, fk.date.isoformat(), fk.seller, fk.seller_inn, fk.buyer_inn,
                    float(fk.cost), float(fk.vat), float(fk.excise), float(fk.total), len(fk.items),
                    data, content, file_name, by[0], by[1], _now(),
                ),
            )  # fmt: skip
            self.db.commit()
        fid = cur.lastrowid
        self._attach_waiting_pdf(fid)
        return fid, fk

    def add_pdf(self, data: bytes) -> dict:
        """PDF faqat ID larni beradi — mos faktura bo'lsa unga bog'lanadi, bo'lmasa kutib turadi."""
        info = pdf_info(data)
        if not info["roaming_id"] and not info["didox_id"]:
            raise ValueError("PDF da Didox/Rouming ID topilmadi")
        row = self.find(info["seller_inn"], info["number"], info["date"]) if info["number"] else None
        if row is None and info["number"]:
            row = self.find("", info["number"], info["date"])
        if row:
            self.set_ids(row["id"], info["roaming_id"], info["didox_id"])
            return {"linked": row["id"], **info}
        waiting = self.s.settings().get("faktura_pdf_waiting", [])
        waiting = [w for w in waiting if w.get("roaming_id") != info["roaming_id"]][-200:] + [info]
        self.s.save_settings({"faktura_pdf_waiting": waiting})
        return {"linked": None, **info}

    def _attach_waiting_pdf(self, fid: int):
        row = self.get(fid)
        waiting = self.s.settings().get("faktura_pdf_waiting", [])
        for w in waiting:
            if w.get("number") == row["number"] and w.get("date") == row["fdate"] and w.get("seller_inn") in ("", row["seller_inn"]):
                self.set_ids(fid, w.get("roaming_id", ""), w.get("didox_id", ""))
                self.s.save_settings({"faktura_pdf_waiting": [x for x in waiting if x is not w]})
                return

    def set_ids(self, fid: int, roaming_id: str, didox_id: str):
        with self.s._lock:
            self.db.execute(
                "UPDATE fakturas SET roaming_id=COALESCE(NULLIF(?,''),roaming_id), didox_id=COALESCE(NULLIF(?,''),didox_id),"
                " key=CASE WHEN ?<>'' THEN ? ELSE key END WHERE id=?",
                (roaming_id, didox_id, roaming_id, roaming_id, fid),
            )
            self.db.commit()

    # --- o'qish ---
    def find(self, seller_inn: str, number: str, fdate: str) -> dict | None:
        q, a = "SELECT " + LIST_COLS + " FROM fakturas WHERE number=? AND fdate=?", [number, fdate]
        if seller_inn:
            q += " AND seller_inn=?"
            a.append(seller_inn)
        r = self.db.execute(q, a).fetchone()
        return dict(r) if r else None

    def get(self, fid: int, with_data: bool = False) -> dict | None:
        cols = LIST_COLS + (", data" if with_data else "")
        r = self.db.execute(f"SELECT {cols} FROM fakturas WHERE id=?", (fid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        if with_data:
            d["data"] = json.loads(d["data"])
        return d

    def xls(self, fid: int) -> tuple[bytes, str] | None:
        r = self.db.execute("SELECT xls, file_name FROM fakturas WHERE id=?", (fid,)).fetchone()
        return (bytes(r["xls"]), r["file_name"]) if r else None

    def list(self, month: str | None = None, owner: int | None = None) -> list[dict]:
        q, a = f"SELECT {LIST_COLS} FROM fakturas WHERE 1=1", []
        if month:
            q += " AND substr(fdate,1,7)=?"
            a.append(month)
        if owner is not None:
            q += " AND created_by=?"
            a.append(owner)
        return [dict(r) for r in self.db.execute(q + " ORDER BY fdate DESC, id DESC", a)]

    def months(self, owner: int | None = None) -> list[str]:
        q, a = "SELECT DISTINCT substr(fdate,1,7) m FROM fakturas", []
        if owner is not None:
            q += " WHERE created_by=?"
            a.append(owner)
        return [r["m"] for r in self.db.execute(q + " ORDER BY m DESC", a)]

    def check_qr(self, roaming_id: str, seller_inn: str) -> dict:
        """Qog'ozdagi faktura QR kodi: bazada bormi va kirim qilinganmi."""
        r = self.db.execute(f"SELECT {LIST_COLS} FROM fakturas WHERE roaming_id=?", (roaming_id,)).fetchone()
        if r:
            return {"found": True, "row": dict(r)}
        same = [dict(x) for x in self.db.execute(
            f"SELECT {LIST_COLS} FROM fakturas WHERE seller_inn=? AND roaming_id='' ORDER BY fdate DESC LIMIT 20", (seller_inn,)
        )]  # fmt: skip
        return {"found": False, "candidates": same}

    # --- o'zgartirish ---
    def set_kirim(self, fid: int, done: bool, who: str):
        with self.s._lock:
            self.db.execute("UPDATE fakturas SET kirim=?, kirim_by=? WHERE id=?", (_now() if done else "", who if done else "", fid))
            self.db.commit()

    def set_note(self, fid: int, note: str):
        with self.s._lock:
            self.db.execute("UPDATE fakturas SET note=? WHERE id=?", (note[:500], fid))
            self.db.commit()

    def delete(self, fid: int):
        with self.s._lock:
            self.db.execute("DELETE FROM fakturas WHERE id=?", (fid,))
            self.db.commit()
