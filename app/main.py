"""QR chek o'quvchi — veb ilova (Windows dasturi ham, server ham shu ilovani ishlatadi)."""

from __future__ import annotations

import asyncio
import base64
import hmac
import io
import os
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.exports import didox_filename, didox_xls, reestr_workbook, write_didox
from core.fetcher import FetchError, SoliqFetcher
from core.receipt import QRData, Receipt, manual_qr, parse_qr, r2
from core.store import Duplicate, Store

VERSION = "1.0.0"
STATIC = Path(__file__).with_name("static")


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
JOB: dict = {"running": False, "done": 0, "total": 0, "results": []}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global store, fetcher, kabinet, bot
    from core.kabinet import Kabinet
    from core.tgbot import Bot

    store = Store(data_dir() / "cheklar.db")
    fetcher = app.state.fetcher if hasattr(app.state, "fetcher") else SoliqFetcher()
    kabinet = Kabinet(data_dir() / "soliq-profil")
    bot = Bot(store.settings, store.save_settings, bot_text, bot_image)
    if not os.environ.get("QRCHEK_NO_BOT"):
        bot.start()
    yield
    await bot.stop()
    await kabinet.close()
    await fetcher.close()


app = FastAPI(title="QR chek o'quvchi", version=VERSION, lifespan=lifespan)


@app.middleware("http")
async def password_gate(request: Request, call_next):
    """Tarmoqdan (telefondan) kirish faqat sozlamada yoqilgan bo'lsa va PIN bilan.
    Kompyuterning o'zidan (127.0.0.1) kirish har doim ochiq. Serverda QRCHEK_PASSWORD."""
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
            rid = ex["id"] if ex else store.add_pending(qr, msg)
            return {"ok": False, "pending": True, "message": msg, "row": row_json(store.get_row(rid))}
        raise HTTPException(502, {"message": msg})
    try:
        rid = store.save_ok(qr, rc, raw)
    except Duplicate as d:
        raise HTTPException(409, {"message": "Bu chek avval kiritilgan", "id": d.row["id"]})
    store.match_open_slips()
    auto_export(rid)
    return {"ok": True, "row": row_json(store.get_row(rid), detail=True)}


def auto_export(rid: int):
    """Sozlamada yoqilgan bo'lsa, 1C uchun Didox faylini papkaga o'zi yozadi."""
    st = store.settings()
    folder = (st.get("export_dir") or "").strip()
    if not (st.get("auto_export") and folder):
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
    return {"ok": True, "version": VERSION}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.post("/api/scan")
async def scan(body: ScanIn):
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


async def bot_text(url: str) -> list[str]:
    try:
        return [short(await ingest(parse_qr(url)))]
    except ValueError as e:
        return ["❌ " + str(e)]
    except HTTPException as e:
        return ["❌ " + _detail(e).get("message", "Xato")]


async def bot_image(data: bytes, name: str) -> list[str]:
    return [short(r) for r in await process_image(data, name)]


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
    rows = store.list_rows(month)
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
        "months": store.months(),
    }


@app.get("/api/receipts/{rid}")
def receipt(rid: int):
    row = store.get_row(rid)
    if not row:
        raise HTTPException(404, {"message": "Chek topilmadi"})
    return row_json(row, detail=True)


@app.post("/api/receipts/{rid}/retry")
async def retry(rid: int):
    row = store.get_row(rid)
    if not row:
        raise HTTPException(404, {"message": "Chek topilmadi"})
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
    try:
        store.set_override(rid, body.item, body.unit.strip())
    except KeyError:
        raise HTTPException(404, {"message": "Chek topilmadi"})
    return row_json(store.get_row(rid), detail=True)


@app.post("/api/receipts/{rid}/note")
def set_note(rid: int, body: NoteIn):
    store.set_note(rid, body.note)
    return {"ok": True}


@app.post("/api/receipts/{rid}/rrn")
def set_rrn(rid: int, body: RrnIn):
    try:
        store.set_rrn(rid, body.rrn)
    except ValueError as e:
        _bad(str(e))
    return row_json(store.get_row(rid), detail=True)


@app.delete("/api/receipts/{rid}")
def delete(rid: int):
    store.delete(rid)
    return {"ok": True}


SECRET_KEYS = ("tg_token",)


def public_settings() -> dict:
    st = store.settings()
    for k in SECRET_KEYS:
        st[k + "_set"] = bool(st.get(k))
        st[k] = ""
    st["bot_status"] = bot.status if bot else ""
    st["bot_name"] = bot.bot_name if bot else ""
    st["lan_urls"] = lan_urls()
    return st


def lan_urls() -> list[str]:
    import socket

    port = int(os.environ.get("QRCHEK_PORT", "8765"))
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return [f"http://{ip}:{port}" for ip in sorted(ips) if not ip.startswith("127.")]


@app.get("/api/settings")
def get_settings():
    return public_settings()


@app.put("/api/settings")
async def put_settings(body: dict):
    body = {k: v for k, v in body.items() if not (k in SECRET_KEYS and not v)}  # bo'sh token eskisini o'chirmasin
    token_changed = "tg_token" in body
    if body.get("tg_token") == "-":
        body["tg_token"] = ""
    store.save_settings(body)
    if token_changed and bot and not os.environ.get("QRCHEK_NO_BOT"):
        bot.start()
    return public_settings()


@app.post("/api/bot/restart")
async def bot_restart():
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


@app.get("/api/kabinet/state")
async def kabinet_state():
    return {"state": await kabinet.state(), "job": JOB}


@app.post("/api/kabinet/open")
async def kabinet_open():
    from core.kabinet import KabinetError

    try:
        return {"state": await kabinet.open()}
    except KabinetError as e:
        raise HTTPException(502, {"message": str(e)})


@app.post("/api/kabinet/fill/{rid}")
async def kabinet_fill(rid: int):
    """Bitta chek: formani to'ldiradi, «Юбориш» ni foydalanuvchi o'zi bosadi."""
    from core.kabinet import KabinetError

    row = store.get_row(rid)
    if not row:
        raise HTTPException(404, {"message": "Chek topilmadi"})
    rc = store.receipt(row)
    why = _eligible(row, rc)
    if why:
        _bad(why)
    async with kabinet.lock:
        try:
            await kabinet.open()
            st = await kabinet.read_status(rc.sign)
            if st and st["status"] == "registered":
                store.mark_soliq_sent(rid, st["status"], st["date"])
                return {
                    "ok": True,
                    "already": True,
                    "message": "Bu chek my.soliq.uz da allaqachon ro'yxatga olingan",
                    "row": row_json(store.get_row(rid), True),
                }
            res = await kabinet.fill(rc.terminal, rc.number, rc.sign, row["rrn"], rc.total, rc.vat_total)
        except KabinetError as e:
            raise HTTPException(502, {"message": str(e)})
    msg = "Forma to'ldirildi. Ochilgan oynada tekshirib «Юбориш» ni bosing, keyin «Yuborildimi?» ni bosing."
    if not res.rrn_filled:
        msg = "Forma to'ldirildi, lekin RRN yo'q — oynada RRN ni yozing yoki bank cheki rasmini yuklang. " + msg
    return {"ok": True, "message": msg, "fill": res.as_dict()}


@app.post("/api/kabinet/verify/{rid}")
async def kabinet_verify(rid: int):
    from core.kabinet import KabinetError

    row = store.get_row(rid)
    rc = store.receipt(row) if row else None
    if not rc:
        raise HTTPException(404, {"message": "Chek topilmadi"})
    async with kabinet.lock:
        try:
            await kabinet.open()
            st = await kabinet.read_status(rc.sign)
        except KabinetError as e:
            raise HTTPException(502, {"message": str(e)})
    if st:
        store.mark_soliq_sent(rid, st["status"], st["date"])
    msg = (
        {"registered": "Soliqda ro'yxatga olingan", "deleted": "Soliqda o'chirilgan"}[st["status"]]
        if st
        else "Hali ro'yxatda ko'rinmayapti"
    )
    return {"ok": bool(st and st["status"] == "registered"), "status": st, "message": msg, "row": row_json(store.get_row(rid), True)}


class IdsIn(BaseModel):
    ids: list[int]


@app.post("/api/kabinet/refresh")
async def kabinet_refresh(body: IdsIn):
    """Yuborilgan cheklarning holatini my.soliq.uz ro'yxatidan yangilaydi."""
    from core.kabinet import KabinetError

    out = []
    async with kabinet.lock:
        try:
            await kabinet.open()
            for rid in body.ids[:100]:
                row = store.get_row(rid)
                rc = store.receipt(row) if row else None
                if not rc or not rc.sign:
                    continue
                st = await kabinet.read_status(rc.sign)
                if st:
                    store.mark_soliq_sent(rid, st["status"], st["date"])
                out.append({"id": rid, "status": st["status"] if st else ""})
        except KabinetError as e:
            raise HTTPException(502, {"message": str(e)})
    return {"results": out}


@app.post("/api/kabinet/send")
async def kabinet_send(body: SendIn):
    """Ko'p chek: tasdiqdan keyin dastur har birini to'ldirib, o'zi yuboradi va tekshiradi."""
    if not body.confirm:
        _bad("Yuborishni tasdiqlang")
    if JOB["running"]:
        _bad("Yuborish allaqachon ketyapti")
    JOB.update(running=True, done=0, total=len(body.ids), results=[])
    asyncio.create_task(_send_job(body.ids))
    return JOB


async def _send_job(ids: list[int]):
    from core.kabinet import KabinetError

    try:
        async with kabinet.lock:
            await kabinet.open()
            for rid in ids:
                row = store.get_row(rid)
                rc = store.receipt(row) if row else None
                res = {"id": rid, "seller": row["seller"] if row else "", "ok": False, "message": ""}
                try:
                    why = _eligible(row, rc) if row else "Chek topilmadi"
                    if why:
                        res["message"] = why
                    elif row["soliq_status"] == "registered":
                        res.update(ok=True, message="Avval yuborilgan")
                    elif not row["rrn"]:
                        res["message"] = "RRN yo'q — bank cheki rasmini yuklang yoki RRN ni yozing"
                    elif (st := await kabinet.read_status(rc.sign)) and st["status"] == "registered":
                        store.mark_soliq_sent(rid, st["status"], st["date"])
                        res.update(ok=True, message="Saytda allaqachon bor")
                    else:
                        f = await kabinet.fill(rc.terminal, rc.number, rc.sign, row["rrn"], rc.total, rc.vat_total)
                        if f.mismatches:
                            res["message"] = "Yuborilmadi: " + "; ".join(f.mismatches)
                        else:
                            _msg, st = await kabinet.submit(rc.sign)
                            store.mark_soliq_sent(rid, st["status"], st["date"])
                            res.update(ok=True, message="Yuborildi — soliqda ro'yxatga olindi")
                except KabinetError as e:
                    res["message"] = str(e)
                    if "kirilmagan" in str(e):
                        JOB["results"].append(res)
                        break
                JOB["results"].append(res)
                JOB["done"] += 1
    except KabinetError as e:
        JOB["results"].append({"id": 0, "ok": False, "message": str(e)})
    finally:
        JOB["running"] = False


@app.get("/api/report")
def report(month: str):
    sellers: dict = {}
    goods: dict = {}
    for r in store.list_rows(month):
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
    rows = store.list_rows(month)
    if ids:
        want = {int(x) for x in ids.split(",") if x.strip().isdigit()}
        rows = [r for r in rows if r["id"] in want] if month else [store.get_row(i) for i in want if store.get_row(i)]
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


@app.exception_handler(HTTPException)
async def http_err(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    return JSONResponse(detail, status_code=exc.status_code, headers=getattr(exc, "headers", None))


app.mount("/static", StaticFiles(directory=STATIC), name="static")
