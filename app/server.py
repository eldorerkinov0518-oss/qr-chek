"""Server rejimi (Bayan ERP serveri): login, foydalanuvchilar, kompyuter agenti, zaxira nusxa."""

from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app import main as m

router = APIRouter()
_AGENT_SEEN = {"t": 0.0}
_LOGIN_FAILS: dict[str, list[float]] = {}


def agent_online() -> bool:
    return time.time() - _AGENT_SEEN["t"] < 60


def bootstrap_admin():
    """Birinchi ishga tushishda: foydalanuvchi yo'q bo'lsa, QRCHEK_ADMIN_PASSWORD bilan «admin» yaratiladi."""
    pw = os.environ.get("QRCHEK_ADMIN_PASSWORD", "")
    if not m.store.users() and len(pw) >= 8:
        m.store.save_user(
            {"username": os.environ.get("QRCHEK_ADMIN_USER", "admin"), "full_name": "Administrator", "password": pw, "role": "admin"}
        )


async def nightly_backup():
    """Har tun 02:00 da bazaning nusxasi /data/backups ga (oxirgi 30 tasi saqlanadi)."""
    folder = m.data_dir() / "backups"
    while True:
        now = datetime.now()
        nxt = now.replace(hour=2, minute=0, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        await asyncio.sleep((nxt - now).total_seconds())
        try:
            m.store.backup(folder / f"cheklar-{datetime.now():%Y%m%d}.db")
            for old in sorted(folder.glob("cheklar-*.db"))[:-30]:
                old.unlink(missing_ok=True)
        except Exception:
            pass


# ---------- login ----------


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/api/login")
def login(body: LoginIn, request: Request, response: Response):
    ip = request.client.host if request.client else ""
    fails = [t for t in _LOGIN_FAILS.get(ip, []) if time.time() - t < 600]
    if len(fails) >= 10:
        raise HTTPException(429, {"message": "Juda ko'p urinish. 10 daqiqadan keyin qayta urinib ko'ring."})
    user = m.store.check_login(body.username, body.password)
    if not user:
        _LOGIN_FAILS[ip] = [*fails, time.time()]
        raise HTTPException(401, {"message": "Login yoki parol noto'g'ri"})
    _LOGIN_FAILS.pop(ip, None)
    token = m.store.new_session(user["id"])
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(m.SESSION_COOKIE, token, max_age=30 * 86400, httponly=True, samesite="lax", secure=secure)
    return {"me": user}


LOCAL_HOSTS = ("127.0.0.1", "::1", "testclient")


def setup_allowed(request: Request) -> bool:
    """Birinchi administratorni interfeysdan yaratish — faqat ichki (Windows) serverda (QRCHEK_LOCAL_SETUP=1),
    hali foydalanuvchi yo'q paytda va faqat server kompyuterining o'zidan (tarmoqdan emas)."""
    host = request.client.host if request.client else ""
    return os.environ.get("QRCHEK_LOCAL_SETUP") == "1" and host in LOCAL_HOSTS and not m.store.users()


class SetupIn(BaseModel):
    username: str
    full_name: str = ""
    password: str


@router.post("/api/setup-admin")
def setup_admin(body: SetupIn, request: Request, response: Response):
    if not setup_allowed(request):
        raise HTTPException(403, {"message": "Administrator faqat server kompyuterining o'zida, birinchi ishga tushirishda yaratiladi"})
    try:
        uid = m.store.save_user({"username": body.username, "full_name": body.full_name, "password": body.password, "role": "admin"})
    except ValueError as e:
        raise HTTPException(400, {"message": str(e)}) from e
    token = m.store.new_session(uid)
    response.set_cookie(m.SESSION_COOKIE, token, max_age=30 * 86400, httponly=True, samesite="lax")
    return {"me": m.store.user(uid)}


@router.post("/api/logout")
def logout(request: Request, response: Response):
    m.store.end_session(request.cookies.get(m.SESSION_COOKIE, ""))
    response.delete_cookie(m.SESSION_COOKIE)
    return {"ok": True}


@router.get("/api/me")
def get_me(request: Request):
    user = m.store.session_user(request.cookies.get(m.SESSION_COOKIE, ""))
    if not user:
        raise HTTPException(
            401, {"message": "Tizimga kiring", "login": True, "no_admin": not m.store.users(), "setup": setup_allowed(request)}
        )
    return {"me": user, "mode": "server"}


# ---------- foydalanuvchilar (admin) ----------


@router.get("/api/users")
def users():
    m.require_admin()
    return {"users": m.store.users()}


@router.post("/api/users")
def create_user(body: dict):
    m.require_admin()
    try:
        uid = m.store.save_user(body)
    except ValueError as e:
        raise HTTPException(400, {"message": str(e)})
    return {"user": m.store.user(uid)}


@router.put("/api/users/{uid}")
def update_user(uid: int, body: dict):
    m.require_admin()
    cur = m.store.user(uid)
    if not cur:
        raise HTTPException(404, {"message": "Foydalanuvchi topilmadi"})
    if cur["role"] == "admin" and (body.get("role") != "admin" or not body.get("active", True)) and m.store.admins_count() <= 1:
        raise HTTPException(400, {"message": "Oxirgi administratorni o'chirib yoki rolini o'zgartirib bo'lmaydi"})
    try:
        m.store.save_user(body, uid)
    except ValueError as e:
        raise HTTPException(400, {"message": str(e)})
    return {"user": m.store.user(uid)}


@router.post("/api/agent-token")
def agent_token():
    """Yangi agent tokeni (eskisi bekor bo'ladi). Faqat bir marta ko'rsatiladi."""
    m.require_admin()
    return {"token": m.store.new_agent_token()}


# ---------- kompyuter agenti (Bearer token) ----------


def _agent(request: Request):
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not m.store.check_agent_token(token):
        raise HTTPException(401, {"message": "Agent tokeni noto'g'ri"})
    _AGENT_SEEN["t"] = time.time()


@router.get("/api/agent/ping")
def agent_ping(request: Request):
    _agent(request)
    return {"ok": True, "version": m.VERSION}


@router.get("/api/agent/next")
def agent_next(request: Request):
    _agent(request)
    from core.agent import payload_for

    while True:
        job = m.store.claim_job()
        if not job:
            return {"job": None}
        p = payload_for(m.store, job)
        if p:
            return {"job": {"id": job["id"], "kind": job["kind"], "payload": p}}
        m.store.finish_job(job["id"], False, "Chek topilmadi")


@router.post("/api/agent/done/{job_id}")
def agent_done(job_id: int, body: dict, request: Request):
    _agent(request)
    from core.agent import apply_result

    job = m.store.get_job(job_id)
    if not job:
        raise HTTPException(404, {"message": "Ish topilmadi"})
    apply_result(m.store, job, {"ok": bool(body.get("ok")), "message": str(body.get("message", ""))[:500], "status": body.get("status")})
    return {"ok": True}


@router.post("/api/agent/import")
def agent_import(body: dict, request: Request):
    """Kompyuterdagi cheklarni serverga ko'chirish (takrorlarsiz)."""
    _agent(request)
    return m.store.import_all(body, (None, "Kompyuterdan ko'chirildi"))
