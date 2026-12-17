"""Cheklarni saqlash (SQLite). Bitta fayl: Windows'da foydalanuvchi papkasida, serverda /data."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta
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
  created_by INTEGER,
  created_by_name TEXT NOT NULL DEFAULT '',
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
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  full_name TEXT NOT NULL DEFAULT '',
  pw_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','user')),
  can_view_all INTEGER NOT NULL DEFAULT 0,
  can_send_soliq INTEGER NOT NULL DEFAULT 0,
  tg_id TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  receipt_id INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('fill','send','refresh')),
  status TEXT NOT NULL CHECK (status IN ('queued','running','done','error')) DEFAULT 'queued',
  message TEXT NOT NULL DEFAULT '',
  created_by INTEGER,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, id);
"""

ROLES = ("admin", "user")
SESSION_DAYS = 30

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
    "agent_token_hash": "",  # server: kompyuter agenti (my.soliq.uz) tokeni xeshi
    "server_url": "",  # kompyuter: ulangan server manzili
    "server_agent_token": "",  # kompyuter: agent tokeni (faqat shu kompyuterda)
    "faktura_pdf_waiting": [],  # .xls fayli hali kelmagan faktura PDF lari (ID lar)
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
        for col in ("rrn", "soliq_sent", "soliq_status", "soliq_date", "created_by_name"):
            if col not in have:
                self.db.execute(f"ALTER TABLE receipts ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        if "created_by" not in have:
            self.db.execute("ALTER TABLE receipts ADD COLUMN created_by INTEGER")
        add_sync_columns(self.db, "receipts")
        from .fstore import SCHEMA as FSCHEMA

        self.db.executescript(FSCHEMA)
        add_sync_columns(self.db, "fakturas")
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

    def add_pending(self, qr: QRData, error: str, by: tuple[int | None, str] = (None, "")) -> int:
        with self._lock:
            ex = self.find_key(qr.key)
            if ex:
                raise Duplicate(ex)
            cur = self.db.execute(
                "INSERT INTO receipts(key, url, status, error, dt, number, created_by, created_by_name, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (qr.key, qr.url, "pending", error, datetime.strptime(qr.when, "%Y%m%d%H%M%S").isoformat(), qr.number, *by, _now()),
            )
            self.db.commit()
            return cur.lastrowid

    def save_ok(self, qr: QRData, rc: Receipt, raw: dict, by: tuple[int | None, str] = (None, "")) -> int:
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
                    "INSERT INTO receipts(key, url, status, raw, dt, seller, stir, number, total, vat, created_by, created_by_name, created_at)"
                    " VALUES (?,?,'ok',?,?,?,?,?,?,?,?,?,?)",
                    (qr.key, qr.url, *vals, *by, _now()),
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

    def list_rows(self, month: str | None = None, owner: int | None = None) -> list[dict]:
        """owner berilsa — faqat shu foydalanuvchi kiritgan cheklar."""
        q = "SELECT * FROM receipts WHERE 1=1"
        args: list = []
        if month:
            q += " AND substr(dt,1,7)=?"
            args.append(month)
        if owner is not None:
            q += " AND created_by=?"
            args.append(owner)
        q += " ORDER BY dt DESC, id DESC"
        return [dict(r) for r in self.db.execute(q, args)]

    def months(self, owner: int | None = None) -> list[str]:
        q, a = "SELECT DISTINCT substr(dt,1,7) m FROM receipts WHERE dt IS NOT NULL", []
        if owner is not None:
            q += " AND created_by=?"
            a.append(owner)
        return [r[0] for r in self.db.execute(q + " ORDER BY m DESC", a)]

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

    # ---- foydalanuvchilar (server rejimi) ----
    def users(self) -> list[dict]:
        return [_user_public(dict(r)) for r in self.db.execute("SELECT * FROM users ORDER BY role, full_name, username")]

    def user(self, uid: int) -> dict | None:
        r = self.db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return _user_public(dict(r)) if r else None

    def user_by_tg(self, tg_id: str) -> dict | None:
        r = self.db.execute("SELECT * FROM users WHERE tg_id=? AND tg_id<>'' AND active=1", (str(tg_id),)).fetchone()
        return _user_public(dict(r)) if r else None

    def save_user(self, data: dict, uid: int | None = None) -> int:
        """Yangi foydalanuvchi (uid=None) yoki mavjudini yangilash. Parol bo'sh bo'lsa — o'zgarmaydi."""
        username = (data.get("username") or "").strip()
        if uid is None and not re.fullmatch(r"[A-Za-z0-9._-]{3,40}", username):
            raise ValueError("Login 3–40 ta lotin harfi, raqam yoki . _ - bo'lsin")
        role = data.get("role", "user")
        if role not in ROLES:
            raise ValueError("Noto'g'ri rol")
        pw = data.get("password") or ""
        if (uid is None or pw) and len(pw) < 8:
            raise ValueError("Parol kamida 8 belgidan iborat bo'lsin")
        fields = {
            "full_name": (data.get("full_name") or "").strip()[:100],
            "role": role,
            "can_view_all": 1 if (role == "admin" or data.get("can_view_all")) else 0,
            "can_send_soliq": 1 if (role == "admin" or data.get("can_send_soliq")) else 0,
            "tg_id": re.sub(r"\D", "", str(data.get("tg_id") or "")),
            "active": 1 if data.get("active", True) else 0,
        }
        if pw:
            fields["pw_hash"] = hash_password(pw)
        with self._lock:
            if uid is None:
                try:
                    cur = self.db.execute(
                        "INSERT INTO users(username, created_at, "
                        + ", ".join(fields)
                        + ") VALUES (?,?,"
                        + ",".join("?" * len(fields))
                        + ")",
                        (username, _now(), *fields.values()),
                    )
                except sqlite3.IntegrityError:
                    raise ValueError("Bunday login bor") from None
                uid = cur.lastrowid
            else:
                self.db.execute("UPDATE users SET " + ", ".join(f"{k}=?" for k in fields) + " WHERE id=?", (*fields.values(), uid))
                if not fields["active"] or pw:
                    self.db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            self.db.commit()
        return uid

    def admins_count(self) -> int:
        return self.db.execute("SELECT count(*) FROM users WHERE role='admin' AND active=1").fetchone()[0]

    def check_login(self, username: str, password: str) -> dict | None:
        r = self.db.execute("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),)).fetchone()
        if not r or not verify_password(password, r["pw_hash"]):
            return None
        return _user_public(dict(r))

    def new_session(self, uid: int) -> str:
        token = secrets.token_urlsafe(32)
        exp = (datetime.now() + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")
        with self._lock:
            self.db.execute("DELETE FROM sessions WHERE expires<?", (_now(),))
            self.db.execute("INSERT INTO sessions(token_hash, user_id, expires) VALUES (?,?,?)", (_sha(token), uid, exp))
            self.db.commit()
        return token

    def session_user(self, token: str) -> dict | None:
        if not token:
            return None
        r = self.db.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.active=1",
            (_sha(token), _now()),
        ).fetchone()
        return _user_public(dict(r)) if r else None

    def end_session(self, token: str):
        with self._lock:
            self.db.execute("DELETE FROM sessions WHERE token_hash=?", (_sha(token),))
            self.db.commit()

    # ---- kompyuter agenti tokeni (my.soliq.uz) ----
    def new_agent_token(self) -> str:
        token = "agt_" + secrets.token_urlsafe(32)
        self.save_settings({"agent_token_hash": _sha(token)})
        return token

    def check_agent_token(self, token: str) -> bool:
        h = self.settings().get("agent_token_hash") or ""
        return bool(token and h and hmac.compare_digest(h, _sha(token)))

    # ---- my.soliq.uz navbati ----
    def enqueue(self, receipt_id: int, kind: str, by: int | None) -> int:
        with self._lock:
            ex = self.db.execute(
                "SELECT id FROM jobs WHERE receipt_id=? AND kind=? AND status IN ('queued','running')", (receipt_id, kind)
            ).fetchone()
            if ex:
                return ex["id"]
            cur = self.db.execute(
                "INSERT INTO jobs(receipt_id, kind, created_by, created_at, updated_at) VALUES (?,?,?,?,?)",
                (receipt_id, kind, by, _now(), _now()),
            )
            self.db.commit()
            return cur.lastrowid

    def claim_job(self) -> dict | None:
        """Agent uchun navbatdagi ish. 10 daqiqadan beri «running» bo'lib qolganlari qayta beriladi."""
        stale = (datetime.now() - timedelta(minutes=10)).isoformat(timespec="seconds")
        with self._lock:
            r = self.db.execute(
                "SELECT * FROM jobs WHERE status='queued' OR (status='running' AND updated_at<?) ORDER BY id LIMIT 1", (stale,)
            ).fetchone()
            if not r:
                return None
            self.db.execute("UPDATE jobs SET status='running', updated_at=? WHERE id=?", (_now(), r["id"]))
            self.db.commit()
            return dict(r)

    def finish_job(self, job_id: int, ok: bool, message: str):
        with self._lock:
            self.db.execute(
                "UPDATE jobs SET status=?, message=?, updated_at=? WHERE id=?", ("done" if ok else "error", message[:500], _now(), job_id)
            )
            self.db.commit()

    def get_job(self, job_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(r) if r else None

    def jobs_since(self, after_id: int = 0, limit: int = 200) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM jobs WHERE id>? ORDER BY id LIMIT ?", (after_id, limit))]

    def queue_size(self) -> int:
        return self.db.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]

    # ---- kompyuterdan serverga ko'chirish ----
    def export_all(self) -> dict:
        return {
            "receipts": [dict(r) for r in self.db.execute("SELECT * FROM receipts ORDER BY id")],
            "slips": [dict(r) for r in self.db.execute("SELECT * FROM slips ORDER BY id")],
            "fakturas": self._fakturas_export(),
        }

    def export_unsynced(self, limit: int = 300) -> dict:
        """Serverga hali o'tmagan cheklar va fakturalar (server ishlamagan vaqtda kiritilganlari)."""
        rec = [dict(r) for r in self.db.execute("SELECT * FROM receipts WHERE synced=0 ORDER BY id LIMIT ?", (limit,))]
        ids = {r["id"] for r in rec}
        slips = [dict(r) for r in self.db.execute("SELECT * FROM slips ORDER BY id") if r["receipt_id"] in ids or r["receipt_id"] is None]
        fak = []
        if self._has_table("fakturas"):
            for r in self.db.execute("SELECT * FROM fakturas WHERE synced=0 ORDER BY id LIMIT ?", (limit,)):
                d = dict(r)
                d["xls"] = base64.b64encode(bytes(d["xls"])).decode()
                fak.append(d)
        return {"receipts": rec, "slips": slips, "fakturas": fak}

    def unsynced_count(self) -> int:
        n = self.db.execute("SELECT COUNT(*) FROM receipts WHERE synced=0").fetchone()[0]
        if self._has_table("fakturas"):
            n += self.db.execute("SELECT COUNT(*) FROM fakturas WHERE synced=0").fetchone()[0]
        return n

    def mark_synced(self, data: dict):
        """Yuborilgan nusxa (id, ver) bo'yicha: yuborish paytida o'zgargan yozuv keyingi safar qayta yuboriladi."""
        with self._lock:
            for table, key in (("receipts", "receipts"), ("fakturas", "fakturas")):
                for r in data.get(key, []):
                    self.db.execute(f"UPDATE {table} SET synced=1 WHERE id=? AND ver=?", (r["id"], r.get("ver", 0)))
            self.db.commit()

    def _has_table(self, name: str) -> bool:
        return bool(self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())

    def _fakturas_export(self) -> list[dict]:
        if not self._has_table("fakturas"):
            return []
        out = []
        for r in self.db.execute("SELECT * FROM fakturas ORDER BY id"):
            d = dict(r)
            d["xls"] = base64.b64encode(bytes(d["xls"])).decode()
            out.append(d)
        return out

    def _fakturas_import(self, rows: list[dict], by: tuple[int | None, str]) -> int:
        """Hisob-fakturalar: kalit bo'yicha takrorsiz; mavjudiga faqat kirim belgisi va ID lar to'ldiriladi."""
        if not rows:
            return 0
        from .fstore import SCHEMA as FSCHEMA

        self.db.executescript(FSCHEMA)
        cols = ("key", "kind", "number", "fdate", "seller", "seller_inn", "buyer_inn", "cost", "vat", "excise", "total",
                "items", "data", "file_name", "roaming_id", "didox_id", "kirim", "kirim_by", "note", "created_at")  # fmt: skip
        n = 0
        for r in rows:
            if not r.get("key") or not r.get("xls"):
                continue
            ex = self.db.execute(
                "SELECT id FROM fakturas WHERE key=? OR (seller_inn=? AND number=? AND fdate=?)",
                (r["key"], r.get("seller_inn", ""), r.get("number", ""), r.get("fdate", "")),
            ).fetchone()
            if ex:
                self.db.execute(
                    "UPDATE fakturas SET kirim=CASE WHEN kirim='' THEN ? ELSE kirim END,"
                    " kirim_by=CASE WHEN kirim_by='' THEN ? ELSE kirim_by END,"
                    " roaming_id=CASE WHEN roaming_id='' THEN ? ELSE roaming_id END,"
                    " didox_id=CASE WHEN didox_id='' THEN ? ELSE didox_id END WHERE id=?",
                    (r.get("kirim", ""), r.get("kirim_by", ""), r.get("roaming_id", ""), r.get("didox_id", ""), ex["id"]),
                )
                continue
            vals = [r.get(c) if r.get(c) is not None else "" for c in cols]
            self.db.execute(
                f"INSERT INTO fakturas({', '.join(cols)}, xls, created_by, created_by_name) VALUES ({','.join('?' * len(cols))},?,?,?)",
                (*vals, base64.b64decode(r["xls"]), by[0], r.get("created_by_name") or by[1]),
            )
            n += 1
        return n

    def import_all(self, data: dict, by: tuple[int | None, str]) -> dict:
        """Takrorlarsiz qo'shadi (kalit — terminal:raqam:fiskal belgi). Mavjud chekka faqat bo'sh RRN/holat to'ldiriladi."""
        cols = ("key", "url", "status", "error", "raw", "dt", "seller", "stir", "number", "total", "vat", "overrides", "note",
                "exported_1c", "rrn", "soliq_sent", "soliq_status", "soliq_date", "created_at")  # fmt: skip
        added = updated = 0
        idmap: dict[int, int] = {}
        with self._lock:
            for r in data.get("receipts", []):
                if not r.get("key") or r.get("status") not in ("ok", "pending"):
                    continue
                ex = self.db.execute("SELECT id, rrn, soliq_status, status FROM receipts WHERE key=?", (r["key"],)).fetchone()
                if ex:
                    idmap[r.get("id")] = ex["id"]
                    sets, args = [], []
                    if not ex["rrn"] and r.get("rrn"):
                        sets.append("rrn=?")
                        args.append(r["rrn"])
                    if not ex["soliq_status"] and r.get("soliq_status"):
                        sets += ["soliq_status=?", "soliq_date=?", "soliq_sent=?"]
                        args += [r["soliq_status"], r.get("soliq_date", ""), r.get("soliq_sent", "")]
                    if ex["status"] == "pending" and r["status"] == "ok":
                        sets += ["status='ok'", "error=''", "raw=?", "dt=?", "seller=?", "stir=?", "number=?", "total=?", "vat=?"]
                        args += [r.get(k) for k in ("raw", "dt", "seller", "stir", "number", "total", "vat")]
                    if sets:
                        self.db.execute(f"UPDATE receipts SET {', '.join(sets)} WHERE id=?", (*args, ex["id"]))
                        updated += 1
                    continue
                vals = [r.get(c) if r.get(c) is not None else ("" if c not in ("total", "vat") else 0) for c in cols]
                vals[cols.index("overrides")] = r.get("overrides") or "{}"
                cur = self.db.execute(
                    f"INSERT INTO receipts({', '.join(cols)}, created_by, created_by_name) VALUES ({','.join('?' * len(cols))},?,?)",
                    (*vals, by[0], r.get("created_by_name") or by[1]),
                )
                idmap[r.get("id")] = cur.lastrowid
                added += 1
            for sl in data.get("slips", []):
                if not sl.get("rrn"):
                    continue
                self.db.execute(
                    "INSERT OR IGNORE INTO slips(rrn, amount, dt, receipt_id, created_at) VALUES (?,?,?,?,?)",
                    (sl["rrn"], sl.get("amount"), sl.get("dt"), idmap.get(sl.get("receipt_id")), sl.get("created_at") or _now()),
                )
            fadded = self._fakturas_import(data.get("fakturas", []), by)
            self.db.commit()
        return {"added": added, "updated": updated, "fakturas": fadded}

    def backup(self, dest: Path) -> Path:
        """Ishlab turgan bazaning izchil nusxasi (SQLite backup API)."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        out = sqlite3.connect(str(dest))
        with self._lock:
            self.db.backup(out)
        out.close()
        return dest


def add_sync_columns(db, table: str):
    """Serverga sinxronlash belgisi: synced=0 — serverga hali o'tmagan yoki o'zgargan.
    Har o'zgarishda trigger ver ni oshiradi va synced=0 qiladi; serverga o'tgach synced=1 (ver o'zgarmagan bo'lsa)."""
    have = {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}
    if "synced" not in have:
        db.execute(f"ALTER TABLE {table} ADD COLUMN synced INTEGER NOT NULL DEFAULT 0")
    if "ver" not in have:
        db.execute(f"ALTER TABLE {table} ADD COLUMN ver INTEGER NOT NULL DEFAULT 0")
    db.execute(
        f"CREATE TRIGGER IF NOT EXISTS {table}_dirty AFTER UPDATE ON {table} "
        f"WHEN NEW.ver = OLD.ver AND NEW.synced = OLD.synced "
        f"BEGIN UPDATE {table} SET ver = ver + 1, synced = 0 WHERE id = NEW.id; END"
    )


def hash_password(pw: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 240_000)
    return f"pbkdf2_sha256$240000${salt}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _algo, it, salt, h = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(dk.hex(), h)
    except Exception:
        return False


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _user_public(u: dict) -> dict:
    u.pop("pw_hash", None)
    for k in ("can_view_all", "can_send_soliq", "active"):
        u[k] = bool(u.get(k))
    return u


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
