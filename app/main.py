"""QR chek o'quvchi — veb ilova (Windows dasturi ham, server ham shu ilovani ishlatadi)."""

from __future__ import annotations

import asyncio
import base64
import hmac
import io
import os
import zipfile
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.exports import didox_filename, didox_xls, reestr_workbook, write_didox
from core.fetcher import FetchError, SoliqFetcher
from core.receipt import QRData, Receipt, fix_layout, manual_qr, parse_qr, r2
from core.store import Duplicate, Store

VERSION = "1.3.0"
STATIC = Path(__file__).with_name("static")

# desktop — Windows dasturi (bitta foydalanuvchi, my.soliq.uz shu kompyuterda);
# server — Bayan ERP serveridagi umumiy baza (login, xodimlar, my.soliq.uz — kompyuter agenti orqali).
MODE = os.environ.get("QRCHEK_MODE", "desktop")
SERVER = MODE == "server"
LOCAL_ADMIN = {"id": None, "username": "", "full_name": "", "role": "admin", "can_view_all": True, "can_send_soliq": True}
CURRENT_USER: ContextVar[dict] = ContextVar("current_user", default=LOCAL_ADMIN)
SESSION_COOKIE = "qrchek_session"
PUBLIC_PATHS = ("/health", "/api/login", "/api/logout", "/api/me", "/api/setup-admin", "/api/agent/")


def me() -> dict:
    return CURRENT_USER.get()


def by_me() -> tuple[int | None, str]:
    u = me()
    return (u["id"], u.get("full_name") or u.get("username") or "")


def owner_filter() -> int | None:
    """Barcha cheklarni ko'rish huquqi bo'lmasa — faqat o'zi kiritganlari."""
    u = me()
    return None if u.get("can_view_all") else u["id"]


def check_access(row: dict | None) -> dict:
    if not row or (owner_filter() is not None and row.get("created_by") != me()["id"]):
        raise HTTPException(404, {"message": "Chek topilmadi"})
    return row


def require_admin():
    if me().get("role") != "admin":
        raise HTTPException(403, {"message": "Bu amal faqat administrator uchun"})


def require_soliq():
    if not me().get("can_send_soliq"):
        raise HTTPException(403, {"message": "my.soliq.uz ga yuborishga ruxsatingiz yo'q"})


def data_dir() -> Path:
    if os.environ.get("QRCHEK_DATA"):
        return Path(os.environ["QRCHEK_DATA"])
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "QR chek"
    return Path.home() / ".qrchek"


store: Store
fetcher: SoliqFetcher
kabinet = None  # my.soliq.uz oynasi (Windows)
bot = None  # Telegram bot


@asynccontextmanager
async def lifespan(app: FastAPI):
    global store, fetcher, kabinet, bot
    from core.kabinet import Kabinet
    from core.tgbot import Bot

    store = Store(data_dir() / "cheklar.db")
    fetcher = app.state.fetcher if hasattr(app.state, "fetcher") else SoliqFetcher()
    kabinet = Kabinet(data_dir() / "soliq-profil")
    bot = Bot(store.settings, store.save_settings, bot_text, bot_image, resolve_user=store.user_by_tg if SERVER else None)
    tasks = []
    if SERVER:
        from app.server import bootstrap_admin, nightly_backup

        bootstrap_admin()
        tasks.append(asyncio.create_task(nightly_backup()))
    elif not os.environ.get("QRCHEK_NO_AGENT"):
        from core.agent import agent_loop

        tasks.append(asyncio.create_task(agent_loop(store, kabinet)))
    if not os.environ.get("QRCHEK_NO_BOT"):
        bot.start()
    yield
    for t in tasks:
        t.cancel()
    await bot.stop()
    await kabinet.close()
    await fetcher.close()


app = FastAPI(title="QR chek o'quvchi", version=VERSION, lifespan=lifespan)


@app.middleware("http")
async def password_gate(request: Request, call_next):
    """Desktop: tarmoqdan (telefondan) kirish faqat sozlamada yoqilgan bo'lsa va PIN bilan; kompyuterning o'zidan ochiq.
    Server: /api va /export faqat login qilgan foydalanuvchi uchun (sessiya cookie)."""
    path = request.url.path
    if SERVER:
        if (path.startswith("/api/") or path.startswith("/export/")) and not path.startswith(PUBLIC_PATHS):
            user = store.session_user(request.cookies.get(SESSION_COOKIE, ""))
            if not user:
                return JSONResponse({"message": "Tizimga kiring", "login": True}, status_code=401)
            tok = CURRENT_USER.set(user)
            try:
                return await call_next(request)
            finally:
                CURRENT_USER.reset(tok)
        return await call_next(request)
    client = request.client.host if request.client else ""
    local = client in ("127.0.0.1", "::1", "testclient", "localhost")
    pw = os.environ.get("QRCHEK_PASSWORD")
    if not local and not pw and request.url.path != "/health":
        st = store.settings()
        if not st.get("lan_enabled"):
            return Response(
                "Telefondan ulanish o'chiq. Kompyuterdagi dasturda: Sozlamalar → Telefondan ulanish.",
                status_code=403,
                media_type="text/plain; charset=utf-8",
            )
        pw = str(st.get("lan_pin") or "")
    if pw and request.url.path != "/health":
        auth = request.headers.get("authorization", "")
        ok = False
        if auth.lower().startswith("basic "):
            try:
                user_pw = base64.b64decode(auth[6:]).decode("utf-8").split(":", 1)[1]
                ok = hmac.compare_digest(user_pw, pw)
            except Exception:
                ok = False
        if not ok:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="QR chek"'})
    return await call_next(request)


# ---------- yordamchi ----------


def _f(x) -> float:
    return float(r2(x))


def item_json(rc: Receipt) -> list[dict]:
    return [
        {
            "i": n,
            "name": it.name,
            "qty": float(it.qty),
            "unit": it.unit,
            "mxik": it.mxik,
            "mxik_name": it.mxik_name,
            "barcode": it.barcode,
            "marking": it.marking,
            "vat_rate": float(it.vat_rate),
            "vat": _f(it.vat),
            "net": _f(it.net),
            "total": _f(it.total),
            "price_net": _f(it.price_net),
        }
        for n, it in enumerate(rc.items)
    ]


def row_json(row: dict, detail: bool = False) -> dict:
    out = {
        k: row[k]
        for k in (
            "id",
            "status",
            "error",
            "dt",
            "seller",
            "stir",
            "number",
            "total",
            "vat",
            "note",
            "exported_1c",
            "url",
            "rrn",
            "soliq_sent",
            "soliq_status",
            "soliq_date",
            "created_by",
            "created_by_name",
        )
    }
    out["net"] = round(row["total"] - row["vat"], 2)
    rc = store.receipt(row)
    if rc:
        out["items_count"] = len(rc.items)
        out["warnings"] = rc.check()
        out["first_item"] = rc.items[0].mxik_name or rc.items[0].name if rc.items else ""
        if detail:
            out.update(
                items=item_json(rc),
                address=rc.address,
                terminal=rc.terminal,
                kind=rc.kind,
                cash=_f(rc.cash),
                card=_f(rc.card),
                card_type=rc.card_type,
                kkm=rc.kkm_name,
            )
    else:
        out.update(items_count=0, warnings=[], first_item="")
    return out


async def ingest(qr: QRData) -> dict:
    """QR ma'lumotidan chekni soliqdan olib saqlaydi."""
    ex = store.find_key(qr.key)
    if ex and ex["status"] == "ok":
        raise HTTPException(409, {"message": f"Bu chek avval kiritilgan ({ex['seller']}, {ex['dt'][:10]})", "id": ex["id"]})
    try:
        rc, raw = await fetcher.fetch(qr)
    except FetchError as e:
        msg = str(e)
        if "shakllanmagan" in msg:
            rid = ex["id"] if ex else store.add_pending(qr, msg, by_me())
            return {"ok": False, "pending": True, "message": msg, "row": row_json(store.get_row(rid))}
        raise HTTPException(502, {"message": msg})
    try:
        rid = store.save_ok(qr, rc, raw, by_me())
    except Duplicate as d:
        raise HTTPException(409, {"message": "Bu chek avval kiritilgan", "id": d.row["id"]})
    store.match_open_slips()
    auto_export(rid)
    return {"ok": True, "row": row_json(store.get_row(rid), detail=True)}


def auto_export(rid: int):
    """Sozlamada yoqilgan bo'lsa, 1C uchun Didox faylini papkaga o'zi yozadi."""
    st = store.settings()
    folder = (st.get("export_dir") or "").strip()
    if SERVER or not (st.get("auto_export") and folder):
        return
    row = store.get_row(rid)
    rc = store.receipt(row)
    if rc and rc.vat_total > 0 or (rc and st.get("export_no_vat")):
        try:
            write_didox(rc, store.company(), Path(folder))
            store.mark_exported([rid])
        except OSError:
            pass


def _bad(msg: str):
    raise HTTPException(400, {"message": msg})


# ---------- API ----------


class ScanIn(BaseModel):
    text: str


class ManualIn(BaseModel):
    terminal: str
    number: str
    date: str
    time: str = "00:00"
    sign: str = ""


class UnitIn(BaseModel):
    item: int
    unit: str


class NoteIn(BaseModel):
    note: str


class RrnIn(BaseModel):
    rrn: str


@app.get("/health")
def health():
    return {"ok": True, "version": VERSION, "mode": MODE}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.post("/api/scan")
async def scan(body: ScanIn):
    if "roaming-viewer" in fix_layout(body.text):  # hisob-faktura QR kodi — faqat tekshiramiz
        from app.faktura_api import check_qr_text

        try:
            return {"faktura_check": check_qr_text(body.text)}
        except ValueError as e:
            _bad(str(e))
    try:
        qr = parse_qr(body.text)
    except ValueError as e:
        _bad(str(e))
    return await ingest(qr)


@app.post("/api/manual")
async def manual(body: ManualIn):
    try:
        qr = manual_qr(body.terminal, body.number, body.date, body.time, body.sign)
    except ValueError as e:
        _bad(str(e))
    return await ingest(qr)


async def process_image(data: bytes, name: str = "") -> list[dict]:
    """Rasm: QR → chek; QR bo'lmasa OCR → chek raqamlari; bank cheki → RRN."""
    from core.ocr import ocr_lines, parse_fiscal, parse_slip
    from core.qrimage import decode_image_bytes

    out: list[dict] = []
    try:
        texts = decode_image_bytes(data)
    except ValueError as e:
        return [{"file": name, "ok": False, "message": str(e)}]
    for t in texts:
        try:
            out.append({"file": name, **(await ingest(parse_qr(t)))})
        except ValueError as e:
            out.append({"file": name, "ok": False, "message": str(e)})
        except HTTPException as e:
            out.append({"file": name, "ok": False, **_detail(e)})
    lines = await asyncio.to_thread(ocr_lines, data)
    slip = parse_slip(lines)
    if slip.rrn:
        m = store.add_slip(slip.rrn, float(slip.amount) if slip.amount is not None else None, slip.dt)
        if m["receipt_id"]:
            r = store.get_row(m["receipt_id"])
            out.append(
                {
                    "file": name,
                    "ok": True,
                    "slip": True,
                    "message": f"Bank cheki: RRN {slip.rrn} → {r['seller']}, {r['total']:,.0f}".replace(",", " "),
                }
            )
        else:
            out.append(
                {
                    "file": name,
                    "ok": True,
                    "slip": True,
                    "message": f"Bank cheki saqlandi (RRN {slip.rrn}). Fiskal chek kiritilganda o'zi biriktiriladi.",
                }
            )
    if not texts:
        g = parse_fiscal(lines)
        if g.complete:
            last = None
            for num in (g.number, *g.alt_numbers):
                try:
                    res = await ingest(manual_qr(g.terminal, num, g.date, g.time, g.sign))
                    out.append({"file": name, "ocr": True, **res})
                    last = None
                    break
                except HTTPException as e:
                    last = _detail(e)
                    if e.status_code == 409:
                        break
            if last:
                out.append({"file": name, "ok": False, "guess": g.__dict__, **last})
        elif not slip.rrn:
            out.append(
                {
                    "file": name,
                    "ok": False,
                    "guess": g.__dict__,
                    "message": "Rasmda QR ham, chek raqamlari ham aniq o'qilmadi. Aniqroq rasm oling yoki qo'lda kiriting.",
                }
            )
    store.match_open_slips()
    return out


def short(res: dict) -> str:
    """Natijani bot uchun bir qatorga."""
    if res.get("ok") and res.get("row"):
        r = res["row"]
        txt = f"✅ {r['seller']} · {r['total']:,.2f} · QQS {r['vat']:,.2f}".replace(",", " ")
        if r.get("rrn"):
            txt += f" · RRN {r['rrn']}"
        if r.get("warnings"):
            txt += "\n   ⚠️ " + "; ".join(r["warnings"])
        return txt
    if res.get("pending"):
        return "⏳ " + res["message"]
    if res.get("slip"):
        return "💳 " + res["message"]
    return "❌ " + res.get("message", "Xato")


def _bot_user(sender: dict) -> dict:
    """Botga yozgan odam: serverda — unga biriktirilgan foydalanuvchi, aks holda Telegram ismi bilan."""
    u = sender.get("user")
    if u:
        return u
    return {**LOCAL_ADMIN, "full_name": "Telegram: " + (sender.get("name") or sender.get("id") or "")}


async def bot_text(url: str, sender: dict | None = None) -> list[str]:
    tok = CURRENT_USER.set(_bot_user(sender or {}))
    try:
        if "roaming-viewer" in url:
            from app.faktura_api import bot_check_line

            return [bot_check_line(url)]
        return [short(await ingest(parse_qr(url)))]
    except ValueError as e:
        return ["❌ " + str(e)]
    except HTTPException as e:
        return ["❌ " + _detail(e).get("message", "Xato")]
    finally:
        CURRENT_USER.reset(tok)


async def bot_image(data: bytes, name: str, sender: dict | None = None) -> list[str]:
    tok = CURRENT_USER.set(_bot_user(sender or {}))
    try:
        if name.lower().endswith((".xls", ".pdf")):
            from app.faktura_api import bot_line, ingest_file

            return [bot_line(ingest_file(data, name))]
        return [short(r) for r in await process_image(data, name)]
    finally:
        CURRENT_USER.reset(tok)


def _detail(e: HTTPException) -> dict:
    return e.detail if isinstance(e.detail, dict) else {"message": str(e.detail)}


@app.post("/api/image")
async def image(files: list[UploadFile] = File(...)):
    results = []
    for f in files[:30]:
        results += await process_image(await f.read(), f.filename or "")
    return {"results": results}


@app.get("/api/receipts")
def receipts(month: str | None = None):
    rows = store.list_rows(month, owner_filter())
    items = [row_json(r) for r in rows]
    ok = [r for r in items if r["status"] == "ok"]
    return {
        "receipts": items,
        "summary": {
            "count": len(ok),
            "pending": len(items) - len(ok),
            "total": round(sum(r["total"] for r in ok), 2),
            "vat": round(sum(r["vat"] for r in ok), 2),
            "net": round(sum(r["net"] for r in ok), 2),
            "warnings": sum(1 for r in ok if r["warnings"]),
        },
        "months": store.months(owner_filter()),
    }


@app.get("/api/receipts/{rid}")
def receipt(rid: int):
    return row_json(check_access(store.get_row(rid)), detail=True)


@app.post("/api/receipts/{rid}/retry")
async def retry(rid: int):
    row = check_access(store.get_row(rid))
    if row["status"] == "ok":
        return {"ok": True, "row": row_json(row, detail=True)}
    qr = parse_qr(row["url"])
    try:
        rc, raw = await fetcher.fetch(qr)
    except FetchError as e:
        return {"ok": False, "message": str(e)}
    store.save_ok(qr, rc, raw)
    return {"ok": True, "row": row_json(store.get_row(rid), detail=True)}


@app.post("/api/receipts/{rid}/unit")
def set_unit(rid: int, body: UnitIn):
    check_access(store.get_row(rid))
    try:
        store.set_override(rid, body.item, body.unit.strip())
    except KeyError:
        raise HTTPException(404, {"message": "Chek topilmadi"})
    return row_json(store.get_row(rid), detail=True)


@app.post("/api/receipts/{rid}/note")
def set_note(rid: int, body: NoteIn):
    check_access(store.get_row(rid))
    store.set_note(rid, body.note)
    return {"ok": True}


@app.post("/api/receipts/{rid}/rrn")
def set_rrn(rid: int, body: RrnIn):
    check_access(store.get_row(rid))
    try:
        store.set_rrn(rid, body.rrn)
    except ValueError as e:
        _bad(str(e))
    return row_json(store.get_row(rid), detail=True)


@app.delete("/api/receipts/{rid}")
def delete(rid: int):
    row = check_access(store.get_row(rid))
    if me().get("role") != "admin" and (row.get("created_by") != me()["id"] or row.get("soliq_status")):
        raise HTTPException(403, {"message": "Bu chekni faqat administrator o'chira oladi"})
    store.delete(rid)
    return {"ok": True}


SECRET_KEYS = ("tg_token", "server_agent_token", "agent_token_hash")


def public_settings() -> dict:
    st = store.settings()
    for k in SECRET_KEYS:
        st[k + "_set"] = bool(st.get(k))
        st[k] = ""
    st.pop("faktura_pdf_waiting", None)
    st["bot_status"] = bot.status if bot else ""
    st["bot_name"] = bot.bot_name if bot else ""
    # Ichki (Windows) serverda administratorga xodimlar kiradigan manzil ko'rsatiladi
    st["lan_urls"] = lan_urls() if (not SERVER or os.environ.get("QRCHEK_LOCAL_SETUP") == "1") else []
    st["mode"] = MODE
    st["me"] = me()
    if SERVER and me().get("role") != "admin":  # xodimga faqat kerakli qismi
        st = {k: st[k] for k in ("mode", "me", "fuel_liter")} | {"company": {"name": st["company"].get("name", "")}}
    if not SERVER:
        from core.agent import AGENT

        st["agent"] = dict(AGENT)
    return st


def lan_urls() -> list[str]:
    import socket

    port = int(os.environ.get("QRCHEK_PORT", "8765"))
    # Asosiy manzil: internetga chiqadigan tarmoq kartasi (paket yuborilmaydi — faqat yo'nalish aniqlanadi).
    # getaddrinfo VPN/virtual kartalarning manzillarini ham beradi — ular faqat asosiysi topilmasa.
    primary = ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("10.255.255.255", 1))
            primary = sk.getsockname()[0]
    except OSError:
        pass
    others = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            others.add(info[4][0])
    except OSError:
        pass
    # .0 bilan tugaydigan manzil ham to'g'ri bo'lishi mumkin (katta tarmoqlarda, masalan 192.168.152.0/20)
    ok = lambda ip: ip and not ip.startswith(("127.", "169.254.", "0."))  # noqa: E731
    ips = [primary] if ok(primary) else sorted(ip for ip in others if ok(ip))
    urls = [f"http://{ip}:{port}" for ip in ips]
    if SERVER:  # kompyuter nomi bilan ham (IP o'zgarsa ham ishlaydi)
        urls.insert(0, f"http://{socket.gethostname()}:{port}")
    return urls


@app.get("/api/settings")
def get_settings():
    return public_settings()


@app.put("/api/settings")
async def put_settings(body: dict):
    require_admin()
    for k in ("agent_token_hash", "server_url", "server_agent_token", "faktura_pdf_waiting"):
        body.pop(k, None)  # bular alohida yo'l bilan o'rnatiladi
    body = {k: v for k, v in body.items() if not (k in SECRET_KEYS and not v)}  # bo'sh token eskisini o'chirmasin
    token_changed = "tg_token" in body
    if body.get("tg_token") == "-":
        body["tg_token"] = ""
    before = {str(x) for x in store.settings().get("tg_allowed", [])}
    store.save_settings(body)
    new_ids = [str(x) for x in body.get("tg_allowed", []) if str(x) not in before] if "tg_allowed" in body else []
    if new_ids and bot and not os.environ.get("QRCHEK_NO_BOT"):
        from core.tgbot import HELP

        # xodim ruxsat berilganini darhol bilsin
        app.state.notify_task = asyncio.create_task(
            bot.notify(new_ids, "✅ Sizga ruxsat berildi — endi cheklarni yuborishingiz mumkin.\n\n" + HELP)
        )
    if token_changed and bot and not os.environ.get("QRCHEK_NO_BOT"):
        bot.start()
    return public_settings()


@app.post("/api/bot/restart")
async def bot_restart():
    require_admin()
    bot.start()
    await asyncio.sleep(1.5)
    return public_settings()


# ---------- my.soliq.uz (korporativ karta cheklari) ----------


class SendIn(BaseModel):
    ids: list[int]
    confirm: bool = False


def _eligible(row: dict, rc: Receipt | None) -> str:
    if not rc:
        return "Chek soliqdan hali olinmagan"
    if rc.vat_total <= 0:
        return "Chekda QQS yo'q"
    if rc.card <= 0:
        return "Chek bank kartasi bilan to'lanmagan"
    if not rc.sign:
        return "Fiskal belgi yo'q"
    return ""


class IdsIn(BaseModel):
    ids: list[int]


@app.get("/api/kabinet/state")
async def kabinet_state():
    if SERVER:
        from app.server import agent_online

        return {"server": True, "agent_online": agent_online(), "queue": store.queue_size()}
    from core.agent import AGENT

    return {"server": False, "state": await kabinet.state(), "queue": store.queue_size(), "agent": AGENT}


@app.post("/api/kabinet/open")
async def kabinet_open():
    """Desktop: my.soliq.uz oynasini ochadi (ЭЦП bilan kirish uchun)."""
    from core.kabinet import KabinetError

    if SERVER:
        _bad("my.soliq.uz oynasi ЭЦП kaliti turgan kompyuterdagi dasturda ochiladi")
    require_soliq()
    try:
        async with kabinet.lock:
            return {"state": await kabinet.open()}
    except KabinetError as e:
        raise HTTPException(502, {"message": str(e)})


def _enqueue(ids: list[int], kind: str) -> list[dict]:
    """my.soliq.uz ishlarini navbatga qo'yadi. Har chek uchun: {id, job} yoki {id, ok, message}."""
    require_soliq()
    out = []
    for rid in ids[:200]:
        row = store.get_row(rid)
        if not row or (owner_filter() is not None and row.get("created_by") != me()["id"]):
            out.append({"id": rid, "ok": False, "message": "Chek topilmadi"})
            continue
        rc = store.receipt(row)
        why = _eligible(row, rc) if kind != "refresh" else ("" if rc and rc.sign else "Fiskal belgi yo'q")
        if why:
            out.append({"id": rid, "seller": row["seller"], "ok": False, "message": why})
        elif kind == "send" and row["soliq_status"] == "registered":
            out.append({"id": rid, "seller": row["seller"], "ok": True, "message": "Avval yuborilgan"})
        else:
            out.append({"id": rid, "seller": row["seller"], "job": store.enqueue(rid, kind, me()["id"])})
    return out


@app.post("/api/kabinet/fill/{rid}")
async def kabinet_fill(rid: int):
    """Bitta chek: forma to'ldiriladi, «Юбориш» ni foydalanuvchi o'zi bosadi."""
    return {"items": _enqueue([rid], "fill")}


@app.post("/api/kabinet/verify/{rid}")
async def kabinet_verify(rid: int):
    return {"items": _enqueue([rid], "refresh")}


@app.post("/api/kabinet/refresh")
async def kabinet_refresh(body: IdsIn):
    """Cheklarning holatini my.soliq.uz ro'yxatidan yangilash."""
    return {"items": _enqueue(body.ids, "refresh")}


@app.post("/api/kabinet/send")
async def kabinet_send(body: SendIn):
    """Ko'p chek: tasdiqdan keyin har biri to'ldiriladi, solishtiriladi, yuboriladi va holati olinadi."""
    if not body.confirm:
        _bad("Yuborishni tasdiqlang")
    return {"items": _enqueue(body.ids, "send")}


@app.get("/api/jobs")
def jobs(ids: str = ""):
    out = []
    for j in (int(x) for x in ids.split(",") if x.strip().isdigit()):
        job = store.get_job(j)
        if job and (me().get("can_view_all") or job["created_by"] == me()["id"]):
            row = store.get_row(job["receipt_id"]) or {}
            out.append({k: job[k] for k in ("id", "receipt_id", "kind", "status", "message")} | {"seller": row.get("seller", "")})
    return {"jobs": out}


@app.get("/api/report")
def report(month: str):
    sellers: dict = {}
    goods: dict = {}
    for r in store.list_rows(month, owner_filter()):
        rc = store.receipt(r)
        if not rc:
            continue
        sign = -1 if rc.is_refund else 1
        s = sellers.setdefault(
            (rc.seller, rc.stir), {"seller": rc.seller, "stir": rc.stir, "count": 0, "net": 0.0, "vat": 0.0, "total": 0.0}
        )
        s["count"] += 1
        s["net"] += _f(rc.net_total) * sign
        s["vat"] += _f(rc.vat_total) * sign
        s["total"] += _f(rc.total) * sign
        for it in rc.items:
            g = goods.setdefault(
                (it.mxik, it.unit),
                {"mxik": it.mxik, "name": it.mxik_name or it.name, "unit": it.unit, "qty": 0.0, "net": 0.0, "vat": 0.0, "total": 0.0},
            )
            g["qty"] += float(it.qty) * sign
            g["net"] += _f(it.net) * sign
            g["vat"] += _f(it.vat) * sign
            g["total"] += _f(it.total) * sign
    rnd = lambda d: {k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()}  # noqa: E731
    return {
        "sellers": sorted((rnd(x) for x in sellers.values()), key=lambda x: -x["total"]),
        "goods": sorted((rnd(x) for x in goods.values()), key=lambda x: -x["total"]),
    }


# ---------- eksport ----------


def _attachment(name: str) -> dict:
    ascii_name = name.encode("ascii", "ignore").decode() or "file"
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"}


def _selected(month: str | None, ids: str | None) -> list[tuple[dict, Receipt]]:
    rows = store.list_rows(month, owner_filter())
    if ids:
        want = {int(x) for x in ids.split(",") if x.strip().isdigit()}
        rows = [r for r in rows if r["id"] in want] if month else [r for r in store.list_rows(None, owner_filter()) if r["id"] in want]
    out = []
    for r in rows:
        rc = store.receipt(r)
        if rc:
            out.append((r, rc))
    return out


@app.get("/export/reestr.xlsx")
def export_reestr(month: str | None = None, ids: str | None = None):
    sel = _selected(month, ids)
    if not sel:
        raise HTTPException(404, {"message": "Eksport uchun chek yo'q"})
    wb = reestr_workbook([rc for _, rc in sel])
    buf = io.BytesIO()
    wb.save(buf)
    name = f"Cheklar reestri {month or 'tanlangan'}.xlsx"
    return Response(
        buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=_attachment(name)
    )


@app.get("/export/1c")
def export_1c(month: str | None = None, ids: str | None = None):
    sel = _selected(month, ids)
    if not sel:
        raise HTTPException(404, {"message": "Eksport uchun chek yo'q"})
    company = store.company()
    store.mark_exported([r["id"] for r, _ in sel])
    if len(sel) == 1:
        rc = sel[0][1]
        return Response(
            didox_xls(rc, company).encode("utf-8"), media_type="application/vnd.ms-excel", headers=_attachment(didox_filename(rc))
        )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        used = set()
        for _, rc in sel:
            n = didox_filename(rc)
            if n in used:
                n = n.replace(" .xls", f" {rc.terminal}.xls")
            used.add(n)
            z.writestr(n, didox_xls(rc, company))
    return StreamingResponse(
        io.BytesIO(buf.getvalue()),
        media_type="application/zip",
        headers=_attachment(f"1C uchun cheklar {month or ''}.zip".replace(" .zip", ".zip")),
    )


# ---------- avtomatik yangilanish (o'rnatilgan Windows dasturi) ----------


@app.get("/api/update")
async def update_info():
    from core import updater

    if not updater.can_install() or me().get("role") != "admin":
        return {"current": VERSION, "available": False}
    st = await updater.check()
    return {
        "current": VERSION,
        "latest": st["latest"],
        "available": updater.available(VERSION),
        "installing": st["installing"],
        "error": st["error"] if st["installing"] is False else "",
        "page": updater.RELEASES_PAGE,
    }


async def _do_update():
    from core import updater

    try:
        path = await updater.download(data_dir() / "update")
        for b in (fetcher, kabinet):  # brauzerlar yopilsin — o'rnatuvchi fayllarni almashtira olishi uchun
            try:
                await b.close()
            except Exception:  # noqa: BLE001
                pass
        updater.run_installer(path)
    except Exception as e:  # noqa: BLE001
        updater.STATE.update(installing=False, error=f"Yangilab bo'lmadi: {str(e)[:150]}")


@app.post("/api/update/install")
async def update_install():
    from core import updater

    require_admin()
    if not updater.can_install():
        raise HTTPException(400, {"message": "Bu yerda dastur o'zini yangilay olmaydi"})
    await updater.check(force=True)
    if not updater.available(VERSION):
        raise HTTPException(400, {"message": "Yangi versiya yo'q — dastur eng oxirgi versiyada"})
    if not updater.STATE["installing"]:
        updater.STATE.update(installing=True, error="")
        app.state.update_task = asyncio.create_task(_do_update())
    return {"ok": True, "latest": updater.STATE["latest"]}


@app.exception_handler(HTTPException)
async def http_err(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    return JSONResponse(detail, status_code=exc.status_code, headers=getattr(exc, "headers", None))


from app.faktura_api import router as faktura_router  # noqa: E402

app.include_router(faktura_router)

if SERVER:
    from app.server import router as server_router

    app.include_router(server_router)
else:
    from app.desktop_api import router as desktop_router

    app.include_router(desktop_router)

app.mount("/static", StaticFiles(directory=STATIC), name="static")
