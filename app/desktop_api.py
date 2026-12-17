"""Desktop rejimi: kompyuterni serverga ulash (agent) va cheklarni serverga ko'chirish."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import main as m

router = APIRouter()


class ConnectIn(BaseModel):
    url: str
    token: str = ""


def _clean_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if not url.startswith(("https://", "http://")):
        host = url.split("/")[0]
        name = host.split(":")[0]
        # ichki tarmoqdagi server (kompyuter nomi, IP yoki port bilan) — http; internetdagi sayt — https
        internal = ":" in host or "." not in name or name.replace(".", "").isdigit()
        url = ("http://" if internal else "https://") + url
    return url


@router.post("/api/server/connect")
async def connect(body: ConnectIn):
    """Kompyuterni umumiy serverga ulaydi. Shundan keyin dastur oynasi server saytini ochadi (har kim o'z logini bilan).
    Agent tokeni ixtiyoriy — faqat my.soliq.uz ishlarini bajaradigan kompyuterda (ЭЦП turgan) kiritiladi."""
    url = _clean_url(body.url)
    token = body.token.strip()
    try:
        async with httpx.AsyncClient(timeout=15) as cli:
            h = await cli.get(f"{url}/health")
            if h.status_code != 200 or h.json().get("mode") != "server":
                raise HTTPException(400, {"message": "Bu manzilda QR chek serveri topilmadi"})
            if token:
                r = await cli.get(f"{url}/api/agent/ping", headers={"Authorization": f"Bearer {token}"})
                if r.status_code == 401:
                    raise HTTPException(400, {"message": "Agent tokeni noto'g'ri"})
                if r.status_code != 200:
                    raise HTTPException(502, {"message": f"Server javobi: {r.status_code}"})
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(502, {"message": f"Serverga ulanib bo'lmadi: {e}"}) from e
    m.store.save_settings({"server_url": url, "server_agent_token": token})
    return {"ok": True, "server_url": url, "agent": bool(token)}


@router.post("/api/server/disconnect")
def disconnect():
    m.store.save_settings({"server_url": "", "server_agent_token": ""})
    return {"ok": True}


@router.post("/api/server/migrate")
async def migrate():
    """Shu kompyuterdagi barcha cheklar va bank cheklarini serverga yuboradi (takrorlar qo'shilmaydi)."""
    st = m.store.settings()
    url, token = st.get("server_url"), st.get("server_agent_token")
    if not (url and token):
        raise HTTPException(400, {"message": "Avval serverga ulaning"})
    data = m.store.export_all()
    try:
        async with httpx.AsyncClient(timeout=120) as cli:
            r = await cli.post(f"{url}/api/agent/import", json=data, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as e:
        raise HTTPException(502, {"message": f"Serverga ulanib bo'lmadi: {e}"})
    if r.status_code != 200:
        raise HTTPException(502, {"message": f"Server javobi: {r.status_code}"})
    res = r.json()
    return {"ok": True, "total": len(data["receipts"]), **res}
