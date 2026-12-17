"""Hisob-fakturalar: Didox .xls/PDF yuklash, ro'yxat, kirim belgisi, 1C fayli, qog'ozdagi QR ni tekshirish."""

from __future__ import annotations

import io
import zipfile
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from app import main as m
from core.faktura import ids_from_qr
from core.fstore import FakturaStore, FDuplicate

router = APIRouter()
MAX_FILE = 5 * 1024 * 1024
KIND_UZ = {"oddiy": "Oddiy", "farm": "Farm", "aksiz": "Aksizli"}

_fs: FakturaStore | None = None


def fs() -> FakturaStore:
    global _fs
    if _fs is None or _fs.s is not m.store:
        _fs = FakturaStore(m.store)
    return _fs


def _access(row: dict | None) -> dict:
    if not row or (m.owner_filter() is not None and row.get("created_by") != m.me()["id"]):
        raise HTTPException(404, {"message": "Faktura topilmadi"})
    return row


def _warn(row: dict) -> list[str]:
    inn = m.store.company().inn
    out = []
    if inn and row.get("buyer_inn") and row["buyer_inn"] != inn:
        out.append(f"Xaridor STIR {row['buyer_inn']} — bizning korxona emas ({inn})")
    return out


def row_out(row: dict) -> dict:
    return {**row, "kind_name": KIND_UZ.get(row["kind"], row["kind"]), "warnings": _warn(row)}


def ingest_file(data: bytes, name: str) -> dict:
    """Bitta fayl: .xls → faktura; .pdf → ID larni bog'lash. Natija: {ok, message, row?}."""
    low = name.lower()
    if len(data) > MAX_FILE:
        return {"ok": False, "message": f"{name}: fayl juda katta"}
    try:
        if low.endswith(".pdf"):
            r = fs().add_pdf(data)
            if r["linked"]:
                return {"ok": True, "message": f"PDF № {r['number']} fakturaga bog'landi", "row": row_out(fs().get(r["linked"]))}
            return {"ok": True, "message": f"PDF № {r['number'] or '?'} saqlandi — .xls fayli kelganda bog'lanadi"}
        fid, fk = fs().add_xls(data, name, m.by_me())
        return {"ok": True, "message": f"№ {fk.number} qo'shildi", "row": row_out(fs().get(fid))}
    except FDuplicate as e:
        return {"ok": False, "duplicate": True, "message": f"№ {e.row['number']} avval kiritilgan", "row": row_out(e.row)}
    except ValueError as e:
        return {"ok": False, "message": f"{name}: {e}"}
    except Exception:  # noqa: BLE001 — buzuq fayl butun yuklashni to'xtatmasin
        return {"ok": False, "message": f"{name}: faylni o'qib bo'lmadi"}


def check_qr_text(text: str) -> dict:
    rid, inn = ids_from_qr(text)
    res = fs().check_qr(rid, inn)
    if res["found"]:
        row = res["row"]
        if m.owner_filter() is not None and row.get("created_by") != m.me()["id"]:
            return {"found": True, "kirim": bool(row["kirim"]), "message": "Faktura bazada bor (boshqa xodim kiritgan)"}
        state = "kirim qilingan" if row["kirim"] else "bazada bor, lekin kirim qilinmagan"
        return {"found": True, "kirim": bool(row["kirim"]), "message": f"№ {row['number']} — {state}", "row": row_out(row)}
    cands = [c for c in res["candidates"] if m.owner_filter() is None or c.get("created_by") == m.me()["id"]]
    msg = "Bu faktura bazada yo'q — kirim qilinmagan"
    if cands:
        msg += f". Shu sotuvchidan ID siz {len(cands)} ta faktura bor (PDF yuklanmagan) — ulardan biri bo'lishi mumkin"
    return {"found": False, "kirim": False, "message": msg, "seller_inn": inn, "candidates": [row_out(c) for c in cands]}


def bot_line(res: dict) -> str:
    return ("✅ " if res.get("ok") else "❌ ") + res["message"]


def bot_check_line(text: str) -> str:
    try:
        r = check_qr_text(text)
    except ValueError as e:
        return "❌ " + str(e)
    return ("✅ " if r["kirim"] else "⚠️ ") + r["message"]


@router.post("/api/fakturas")
async def upload(files: list[UploadFile] = File(...)):
    out = []
    xls = [f for f in files[:50] if not (f.filename or "").lower().endswith(".pdf")]
    pdf = [f for f in files[:50] if (f.filename or "").lower().endswith(".pdf")]
    for f in xls + pdf:  # avval .xls, keyin PDF — bir vaqtda yuklansa ham bog'lanadi
        out.append(ingest_file(await f.read(MAX_FILE + 1), f.filename or "faktura.xls"))
    return {"results": out}


@router.get("/api/fakturas")
def list_fakturas(month: str | None = None):
    rows = [row_out(r) for r in fs().list(month, m.owner_filter())]
    return {
        "fakturas": rows,
        "months": fs().months(m.owner_filter()),
        "summary": {
            "count": len(rows),
            "kirim": sum(1 for r in rows if r["kirim"]),
            "total": round(sum(r["total"] for r in rows), 2),
            "vat": round(sum(r["vat"] for r in rows), 2),
            "excise": round(sum(r["excise"] for r in rows), 2),
        },
    }


@router.get("/api/fakturas/{fid}")
def get_faktura(fid: int):
    return row_out(_access(fs().get(fid, with_data=True)))


class KirimIn(BaseModel):
    done: bool = True


@router.post("/api/fakturas/{fid}/kirim")
def set_kirim(fid: int, body: KirimIn):
    _access(fs().get(fid))
    fs().set_kirim(fid, body.done, m.by_me()[1] or "admin")
    return row_out(fs().get(fid))


class NoteIn(BaseModel):
    note: str


@router.post("/api/fakturas/{fid}/note")
def set_note(fid: int, body: NoteIn):
    _access(fs().get(fid))
    fs().set_note(fid, body.note)
    return row_out(fs().get(fid))


@router.delete("/api/fakturas/{fid}")
def delete_faktura(fid: int):
    row = _access(fs().get(fid))
    if row["kirim"] and m.me().get("role") != "admin":
        raise HTTPException(403, {"message": "Kirim qilingan fakturani faqat administrator o'chiradi"})
    fs().delete(fid)
    return {"ok": True}


class QrIn(BaseModel):
    text: str


@router.post("/api/fakturas/check")
def check(body: QrIn):
    try:
        return check_qr_text(body.text)
    except ValueError as e:
        raise HTTPException(400, {"message": str(e)}) from e


def _attachment(name: str) -> dict:
    return {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"}


@router.get("/export/faktura/{fid}")
def export_one(fid: int):
    """1C uchun — Didox'ning asl fayli o'zgarishsiz (1C qayta ishlash aynan shu formatni o'qiydi)."""
    _access(fs().get(fid))
    data, name = fs().xls(fid)
    return Response(data, media_type="application/vnd.ms-excel", headers=_attachment(name or f"faktura {fid}.xls"))


@router.get("/export/fakturas")
def export_many(ids: str):
    sel = [int(x) for x in ids.split(",") if x.strip().isdigit()][:200]
    buf = io.BytesIO()
    used = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for fid in sel:
            row = fs().get(fid)
            if not row or (m.owner_filter() is not None and row.get("created_by") != m.me()["id"]):
                continue
            data, name = fs().xls(fid)
            name = name or f"faktura {fid}.xls"
            if name in used:
                name = name.replace(".xls", f" ({fid}).xls")
            used.add(name)
            z.writestr(name, data)
    return StreamingResponse(io.BytesIO(buf.getvalue()), media_type="application/zip", headers=_attachment("1C uchun fakturalar.zip"))
