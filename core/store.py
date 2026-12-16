"""Cheklarni saqlash (SQLite). Bitta fayl: Windows'da foydalanuvchi papkasida, serverda /data."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from .exports import Company
from .receipt import QRData, Receipt, from_page

SCHEMA = """
CREATE TABLE IF NOT EXISTS receipts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL UNIQUE,
  url TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('ok','pending')),
  error TEXT NOT NULL DEFAULT '',
  raw TEXT,
  dt TEXT,
  seller TEXT NOT NULL DEFAULT '',
  stir TEXT NOT NULL DEFAULT '',
  number TEXT NOT NULL DEFAULT '',
  total REAL NOT NULL DEFAULT 0,
  vat REAL NOT NULL DEFAULT 0,
  overrides TEXT NOT NULL DEFAULT '{}',
  note TEXT NOT NULL DEFAULT '',
  exported_1c TEXT NOT NULL DEFAULT '',
  rrn TEXT NOT NULL DEFAULT '',
  soliq_sent TEXT NOT NULL DEFAULT '',
  soliq_status TEXT NOT NULL DEFAULT '',
  soliq_date TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS receipts_dt ON receipts(dt);
CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS slips (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rrn TEXT NOT NULL UNIQUE,
  amount REAL,
  dt TEXT,
  receipt_id INTEGER REFERENCES receipts(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "company": Company().__dict__,
    "fuel_liter": True,  # benzin: soliqdagi «тонна» o'rniga «литр»
    "export_dir": "",  # 1C fayllari avtomatik tushadigan papka (bo'sh — avtomatik emas)
    "auto_export": False,
    "export_no_vat": False,
    "tg_token": "",
    "tg_allowed": [],
    "tg_requests": [],
    "tg_claim_owner": True,  # birinchi yozgan odam — bot egasi
    "lan_enabled": False,  # telefondan Wi-Fi orqali kirish
    "lan_pin": "",
}

SLIP_WINDOW_MIN = 20  # bank cheki va fiskal chek vaqti orasidagi ruxsat etilgan farq

_FUEL_NAME = re.compile(r"(\d\s*л\b|литр|litr)", re.I)


class Duplicate(Exception):
    def __init__(self, row: dict):
        self.row = row
        super().__init__("Bu chek avval kiritilgan")


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._migrate()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.commit()

    def _migrate(self):
        """Eski bazaga yangi ustunlarni qo'shadi (ma'lumot o'chmaydi)."""
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(receipts)")}
        for col in ("rrn", "soliq_sent", "soliq_status", "soliq_date"):
            if col not in have:
                self.db.execute(f"ALTER TABLE receipts ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        self.db.commit()

    # ---- sozlamalar ----
    def settings(self) -> dict:
        out = json.loads(json.dumps(DEFAULT_SETTINGS))
        for r in self.db.execute("SELECT k, v FROM settings"):
            out[r["k"]] = json.loads(r["v"])
        return out

    def save_settings(self, data: dict):
        allowed = set(DEFAULT_SETTINGS)
        with self._lock:
            for k, v in data.items():
                if k in allowed:
                    self.db.execute("INSERT OR REPLACE INTO settings(k, v) VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))
            self.db.commit()

    def company(self) -> Company:
        c = self.settings()["company"]
        return Company(**{k: str(c.get(k, "")) for k in Company().__dict__})

    # ---- cheklar ----
    def find_key(self, key: str) -> dict | None:
        r = self.db.execute("SELECT id, dt, seller, status FROM receipts WHERE key=?", (key,)).fetchone()
        return dict(r) if r else None

    def add_pending(self, qr: QRData, error: str) -> int:
        with self._lock:
            ex = self.find_key(qr.key)
            if ex:
                raise Duplicate(ex)
            cur = self.db.execute(
                "INSERT INTO receipts(key, url, status, error, dt, number, created_at) VALUES (?,?,?,?,?,?,?)",
                (qr.key, qr.url, "pending", error, datetime.strptime(qr.when, "%Y%m%d%H%M%S").isoformat(), qr.number, _now()),
            )
            self.db.commit()
            return cur.lastrowid

    def save_ok(self, qr: QRData, rc: Receipt, raw: dict) -> int:
        """Yangi chekni saqlaydi yoki kutilayotgan (pending) chekni yangilaydi."""
        vals = (
            json.dumps(raw, ensure_ascii=False),
            rc.dt.isoformat(),
            rc.seller,
            rc.stir,
            rc.number,
            float(rc.total),
            float(rc.vat_total),
        )
        with self._lock:
            ex = self.find_key(qr.key)
            if ex and ex["status"] == "ok":
                raise Duplicate(ex)
            if ex:
                self.db.execute(
                    "UPDATE receipts SET status='ok', error='', raw=?, dt=?, seller=?, stir=?, number=?, total=?, vat=? WHERE id=?",
                    (*vals, ex["id"]),
                )
                rid = ex["id"]
            else:
                cur = self.db.execute(
                    "INSERT INTO receipts(key, url, status, raw, dt, seller, stir, number, total, vat, created_at)"
                    " VALUES (?,?,'ok',?,?,?,?,?,?,?,?)",
                    (qr.key, qr.url, *vals, _now()),
                )
                rid = cur.lastrowid
            self.db.commit()
            return rid

    def get_row(self, rid: int) -> dict | None:
        r = self.db.execute("SELECT * FROM receipts WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def receipt(self, row: dict) -> Receipt | None:
        """Saqlangan qatordan Receipt (o'lchov birligi tuzatishlari bilan)."""
        if row["status"] != "ok" or not row["raw"]:
            return None
        rc = from_page(json.loads(row["raw"]))
        ov = json.loads(row["overrides"] or "{}")
        fuel = self.settings().get("fuel_liter", True)
        for i, it in enumerate(rc.items):
            u = ov.get(str(i), {}).get("unit")
            if u:
                it.unit = u
            elif fuel and it.unit.lower().startswith("тонн") and _FUEL_NAME.search(it.name):
                it.unit = "литр"
        return rc

    def list_rows(self, month: str | None = None) -> list[dict]:
        q = "SELECT * FROM receipts"
        args: tuple = ()
        if month:
            q += " WHERE substr(dt,1,7)=?"
            args = (month,)
        q += " ORDER BY dt DESC, id DESC"
        return [dict(r) for r in self.db.execute(q, args)]

    def months(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT DISTINCT substr(dt,1,7) m FROM receipts WHERE dt IS NOT NULL ORDER BY m DESC")]

    def set_override(self, rid: int, item: int, unit: str):
        with self._lock:
            row = self.get_row(rid)
            if not row:
                raise KeyError(rid)
            ov = json.loads(row["overrides"] or "{}")
            if unit:
                ov[str(item)] = {"unit": unit}
            else:
                ov.pop(str(item), None)
            self.db.execute("UPDATE receipts SET overrides=? WHERE id=?", (json.dumps(ov, ensure_ascii=False), rid))
            self.db.commit()

    def set_note(self, rid: int, note: str):
        with self._lock:
            self.db.execute("UPDATE receipts SET note=? WHERE id=?", (note[:500], rid))
            self.db.commit()

    def set_rrn(self, rid: int, rrn: str):
        rrn = re.sub(r"\D", "", rrn or "")
        if rrn and len(rrn) != 12:
            raise ValueError("RRN 12 xonali raqam bo'lishi kerak")
        with self._lock:
            self.db.execute("UPDATE receipts SET rrn=? WHERE id=?", (rrn, rid))
            self.db.commit()

    # ---- bank cheklari (RRN) ----
    def add_slip(self, rrn: str, amount: float | None, dt: datetime | None) -> dict:
        """Bank chekini saqlab, mos fiskal chekka RRN ni biriktiradi. Natija: {slip_id, receipt_id}."""
        with self._lock:
            ex = self.db.execute("SELECT id, receipt_id FROM slips WHERE rrn=?", (rrn,)).fetchone()
            if ex:
                sid = ex["id"]
            else:
                sid = self.db.execute(
                    "INSERT INTO slips(rrn, amount, dt, created_at) VALUES (?,?,?,?)",
                    (rrn, amount, dt.isoformat() if dt else None, _now()),
                ).lastrowid
            self.db.commit()
        rid = self._match_slip(sid)
        return {"slip_id": sid, "receipt_id": rid}

    def _match_slip(self, sid: int) -> int | None:
        sl = self.db.execute("SELECT * FROM slips WHERE id=?", (sid,)).fetchone()
        if not sl or sl["receipt_id"]:
            return sl["receipt_id"] if sl else None
        if sl["amount"] is None:
            return None
        best = None
        for r in self.db.execute("SELECT id, dt, total FROM receipts WHERE status='ok' AND rrn='' AND abs(total-?)<0.01", (sl["amount"],)):
            if sl["dt"] and r["dt"]:
                diff = abs((datetime.fromisoformat(r["dt"]) - datetime.fromisoformat(sl["dt"])).total_seconds()) / 60
                if diff > SLIP_WINDOW_MIN:
                    continue
            else:
                diff = 10**6
            if best is None or diff < best[0]:
                best = (diff, r["id"])
        if not best:
            return None
        with self._lock:
            self.db.execute("UPDATE receipts SET rrn=? WHERE id=?", (sl["rrn"], best[1]))
            self.db.execute("UPDATE slips SET receipt_id=? WHERE id=?", (best[1], sid))
            self.db.commit()
        return best[1]

    def match_open_slips(self):
        """Yangi chek qo'shilganda, avval yuklangan bog'lanmagan bank cheklarini qayta moslash."""
        for r in self.db.execute("SELECT id FROM slips WHERE receipt_id IS NULL").fetchall():
            self._match_slip(r["id"])

    def mark_soliq_sent(self, rid: int, status: str = "registered", date: str = ""):
        """status: registered (ro'yxatga olingan) | deleted (o'chirilgan) | accounted (hisobga olingan)."""
        with self._lock:
            self.db.execute(
                "UPDATE receipts SET soliq_sent=CASE WHEN soliq_sent='' THEN ? ELSE soliq_sent END, soliq_status=?, soliq_date=? WHERE id=?",
                (_now(), status, date, rid),
            )
            self.db.commit()

    def mark_exported(self, ids: list[int]):
        with self._lock:
            self.db.executemany("UPDATE receipts SET exported_1c=? WHERE id=?", [(_now(), i) for i in ids])
            self.db.commit()

    def delete(self, rid: int):
        with self._lock:
            self.db.execute("DELETE FROM receipts WHERE id=?", (rid,))
            self.db.commit()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
