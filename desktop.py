"""Windows dasturi: ichki serverni ishga tushirib, Edge «ilova» oynasida ochadi.

  QRchek.exe              — oynani ochadi (server ishlamayotgan bo'lsa, ishga tushiradi);
                            umumiy serverga ulangan bo'lsa — server saytini ochadi, server javob
                            bermasa — ichki bazani (keyin ma'lumotlar serverga o'zi o'tadi)
  QRchek.exe --local      — har doim shu kompyuterdagi dasturni (sozlamalar, serverga ulash) ochadi
  QRchek.exe --background — faqat server va Telegram bot (Windows bilan birga ishga tushganda)
  QRchek.exe --server     — ICHKI SERVER: ofis tarmog'idagi umumiy baza (login-parol, xodimlar, huquqlar).
                            Xodimlar brauzerda http://<server nomi>:8765 manzilidan kiradi. Ma'lumotlar alohida
                            papkada («QR chek server»). --background bilan birga — oynasiz.

Oyna yopilsa ham server orqa fonda ishlayveradi — Telegram botdan cheklar kelib turadi.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

PORT = int(os.environ.get("QRCHEK_PORT", "8765"))
# Ichki server: --server bilan yoki o'rnatuvchi qo'ygan belgi fayli (server.mode) orqali — shunda server
# kompyuteridagi har qanday yorliq ham serverni ochadi, oddiy rejimga tushirib yubormaydi.
_MARK = Path(sys.executable).parent / "server.mode" if getattr(sys, "frozen", False) else None
SERVER_MODE = "--server" in sys.argv or bool(_MARK and _MARK.exists() and "--desktop" not in sys.argv)
if SERVER_MODE:  # app.main import qilinishidan oldin
    os.environ["QRCHEK_MODE"] = "server"
    os.environ["QRCHEK_LOCAL_SETUP"] = "1"  # birinchi administrator shu kompyuterning o'zida yaratiladi
    os.environ.setdefault("QRCHEK_DATA", str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "QR chek server"))
DATA = Path(os.environ.get("QRCHEK_DATA") or (Path(os.environ.get("LOCALAPPDATA", Path.home())) / "QR chek"))
DATA.mkdir(parents=True, exist_ok=True)
LOG = DATA / "qrchek.log"

# Oynali (console=False) exe da stdout/stderr yo'q — uvicorn va logging xato bermasligi uchun faylga yo'naltiramiz
if sys.stdout is None or sys.stderr is None:
    _f = open(LOG, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    sys.stdout = sys.stdout or _f
    sys.stderr = sys.stderr or _f
LOCAL = f"http://127.0.0.1:{PORT}"


def health() -> dict:
    try:
        with urllib.request.urlopen(LOCAL + "/health", timeout=1.5) as r:
            return json.load(r)
    except Exception:
        return {}


def running() -> bool:
    return health().get("ok") is True


def edge_path() -> str | None:
    for p in (
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        shutil.which("msedge") or "",
    ):
        if p and Path(p).exists():
            return p
    return None


def server_alive(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "/health", timeout=5) as r:
            return json.load(r).get("ok") is True
    except Exception:
        return False


def target_url() -> str:
    """Server ulangan va ishlayotgan bo'lsa — server sayti (umumiy baza).
    Server javob bermasa — shu kompyuterdagi ichki baza (#offline); server tiklanganda ma'lumotlar o'zi o'tadi."""
    try:
        with urllib.request.urlopen(LOCAL + "/api/settings", timeout=3) as r:
            url = (json.load(r).get("server_url") or "").rstrip("/")
    except Exception:
        url = ""
    if url.startswith(("https://", "http://")):
        return url + "/" if server_alive(url) else LOCAL + "/#offline"
    return LOCAL + "/"


def open_window(url: str | None = None):
    url = url or target_url()
    edge = edge_path()
    if edge:
        subprocess.Popen([edge, f"--app={url}", "--window-size=1400,900"], close_fds=True)
    else:
        webbrowser.open(url)


def serve():
    if getattr(sys, "frozen", False):  # PyInstaller: modullar yonidagi papkada
        sys.path.insert(0, str(Path(sys.executable).parent))
    import uvicorn

    from app.main import app

    # 0.0.0.0 — telefon ulanishi uchun; tarmoqdan kirish sozlamada yoqilmaguncha yopiq (403)
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning", access_log=False, log_config=None)


def main():
    background = "--background" in sys.argv
    local_only = "--local" in sys.argv or SERVER_MODE  # ichki server oynasi — har doim shu kompyuterdagi sayt
    h = health()
    if h.get("ok") and h.get("mode", "desktop") != ("server" if SERVER_MODE else "desktop"):
        # Shu portda dasturning boshqa rejimi ishlayapti (oddiy ↔ ichki server) — uni to'xtatib, keraklisini ishga tushiramiz
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/IM", "QRchek.exe", "/FI", f"PID ne {os.getpid()}"], capture_output=True, check=False)
            time.sleep(2)
    if running():
        if not background:
            open_window(LOCAL + "/" if local_only else None)
        return
    if not background:

        def opener():
            for _ in range(60):
                if running():
                    open_window(LOCAL + "/" if local_only else None)
                    return
                time.sleep(0.5)

        threading.Thread(target=opener, daemon=True).start()
    serve()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback

        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")
        raise
