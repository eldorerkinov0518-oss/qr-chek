"""Avtomatik yangilanish (Windows dasturi): GitHub'dagi oxirgi versiyani tekshiradi, o'rnatuvchini yuklab,
ovozsiz (/VERYSILENT) ishga tushiradi. O'rnatuvchi dasturni yopadi, yangilaydi va qayta ochadi.

Xavfsizlik: faqat shu loyihaning GitHub Releases manzilidan (HTTPS), fayl hajmi va SHA-256 (GitHub bergan bo'lsa)
tekshiriladi. Docker'dagi server bu yo'l bilan yangilanmaydi (u deploy orqali yangilanadi).
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

REPO = "eldorerkinov0518-oss/qr-chek"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_PREFIX = f"https://github.com/{REPO}/releases/download/"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
CHECK_EVERY = 3 * 3600
MAX_SIZE = 600 * 1024 * 1024

STATE: dict = {"checked": 0.0, "latest": "", "url": "", "size": 0, "sha256": "", "error": "", "installing": False}


def vtuple(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", v or "")[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def can_install() -> bool:
    """Faqat o'rnatilgan Windows dasturi o'zini yangilay oladi."""
    return os.name == "nt" and bool(getattr(sys, "frozen", False))


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=30, follow_redirects=True, headers={"Accept": "application/vnd.github+json"})


async def check(force: bool = False, client_factory=_client) -> dict:
    """Oxirgi versiya haqida ma'lumot (3 soatda bir marta so'raladi)."""
    if not force and time.time() - STATE["checked"] < CHECK_EVERY:
        return STATE
    STATE["checked"] = time.time()
    try:
        async with client_factory() as cli:
            r = await cli.get(API)
        if r.status_code == 404:  # hali birorta versiya chiqarilmagan
            STATE.update(latest="", url="", error="")
            return STATE
        r.raise_for_status()
        rel = r.json()
        asset = next(
            (
                a
                for a in rel.get("assets", [])
                if a.get("name", "").startswith("QRchek-setup")
                and a.get("name", "").endswith(".exe")
                and a.get("browser_download_url", "").startswith(ASSET_PREFIX)
            ),
            None,
        )
        if not asset:
            STATE.update(latest="", url="", error="")
            return STATE
        digest = asset.get("digest") or ""
        STATE.update(
            latest=str(rel.get("tag_name", "")).lstrip("v"),
            url=asset["browser_download_url"],
            size=int(asset.get("size") or 0),
            sha256=digest[7:] if digest.startswith("sha256:") else "",
            error="",
        )
    except Exception as e:  # noqa: BLE001 — internet yo'q bo'lsa dastur ishlayveradi
        STATE["error"] = str(e)[:200]
    return STATE


def available(current: str) -> bool:
    return bool(STATE["latest"] and STATE["url"]) and vtuple(STATE["latest"]) > vtuple(current)


async def download(dest_dir: Path, client_factory=_client) -> Path:
    """O'rnatuvchini yuklab, tekshiradi. Xato bo'lsa ValueError."""
    url = STATE["url"]
    if not url.startswith(ASSET_PREFIX):
        raise ValueError("Yangilanish manzili noto'g'ri")
    dest_dir.mkdir(parents=True, exist_ok=True)
    for old in dest_dir.glob("QRchek-setup-*.exe"):
        old.unlink(missing_ok=True)
    path = dest_dir / f"QRchek-setup-{re.sub(r'[^0-9.]', '', STATE['latest'])}.exe"
    h = hashlib.sha256()
    size = 0
    async with client_factory() as cli, cli.stream("GET", url) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            async for chunk in r.aiter_bytes(1 << 20):
                size += len(chunk)
                if size > MAX_SIZE:
                    raise ValueError("Yangilanish fayli juda katta")
                h.update(chunk)
                f.write(chunk)
    with open(path, "rb") as f:
        head = f.read(2)
    ok = head == b"MZ" and (not STATE["size"] or size == STATE["size"]) and (not STATE["sha256"] or h.hexdigest() == STATE["sha256"])
    if not ok:
        path.unlink(missing_ok=True)
        raise ValueError("Yangilanish fayli to'liq yuklanmadi yoki buzilgan — qayta urinib ko'ring")
    return path


def run_installer(path: Path):
    """O'rnatuvchini alohida jarayon sifatida, oynasiz ishga tushiradi (u shu dasturni yopib, yangilaydi)."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    subprocess.Popen(  # noqa: S603
        [str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"], close_fds=True, creationflags=flags
    )
