"""Soliqning rasmiy chek sahifasini brauzerda ochib, jadvalni o'qiydi.

Telefon QR ni skanerlaganda qanday sahifa ochilsa, dastur ham xuddi shuni ochadi
(ofd.soliq.uz/check?...), sahifa o'zi ma'lumotni yuklaydi, keyin extract.js
jadvaldagi matnni oladi. Soliqning ichki API'iga to'g'ridan-to'g'ri murojaat yo'q.

Windows'da tayyor Microsoft Edge ishlatiladi (alohida brauzer yuklash shart emas),
serverda Playwright Chromium.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from .receipt import QRData, Receipt, from_page

EXTRACT_JS = (Path(__file__).with_name("extract.js")).read_text(encoding="utf-8")


class FetchError(Exception):
    pass


class SoliqFetcher:
    def __init__(self, timeout_s: float = 30.0, concurrency: int = 2):
        self.timeout_s = timeout_s
        self._sem = asyncio.Semaphore(concurrency)
        self._pw = None
        self._browser = None
        self._lock = asyncio.Lock()

    async def _ensure(self):
        async with self._lock:
            if self._browser and self._browser.is_connected():
                return
            from playwright.async_api import async_playwright

            self._pw = self._pw or await async_playwright().start()
            channel = os.environ.get("QRCHEK_BROWSER")  # msedge | chrome | chromium
            tries = [channel] if channel else (["msedge", "chrome", None] if os.name == "nt" else [None])
            last = None
            for ch in tries:
                try:
                    kw = {"headless": True}
                    if ch and ch != "chromium":
                        kw["channel"] = ch
                    self._browser = await self._pw.chromium.launch(**kw)
                    return
                except Exception as e:  # keyingi brauzerni sinash
                    last = e
            raise FetchError(f"Brauzer ishga tushmadi: {last}")

    async def close(self):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()
        self._browser = self._pw = None

    async def fetch_raw(self, url: str) -> dict:
        await self._ensure()
        async with self._sem:
            ctx = await self._browser.new_context(locale="uz-UZ")
            try:
                page = await ctx.new_page()
                # Xarita va rasmlar kerak emas — tezroq yuklansin
                await page.route(
                    "**/*",
                    lambda r: (
                        r.abort() if r.request.resource_type in ("image", "font", "media") or "yandex" in r.request.url else r.continue_()
                    ),
                )
                await page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_s * 1000)
                loop = asyncio.get_running_loop()
                deadline = loop.time() + self.timeout_s
                data: dict = {}
                while loop.time() < deadline:
                    data = await page.evaluate(EXTRACT_JS)
                    if data.get("ok") or data.get("reason") == "not-ready":
                        return data
                    await asyncio.sleep(0.5)
                return data or {"ok": False, "reason": "timeout"}
            finally:
                await ctx.close()

    async def fetch(self, qr: QRData) -> tuple[Receipt, dict]:
        try:
            raw = await self.fetch_raw(qr.url)
        except FetchError:
            raise
        except Exception as e:
            raise FetchError(f"Soliq sahifasi ochilmadi: {e}") from e
        if not raw.get("ok"):
            reason = raw.get("reason", "")
            if reason == "not-ready":
                raise FetchError("Chek soliqda hali shakllanmagan — 48 soatgacha vaqt olishi mumkin. Keyinroq qayta urinib ko'ring.")
            if reason == "timeout":
                raise FetchError("Soliq sahifasi javob bermadi. Internetni tekshirib, qayta urinib ko'ring.")
            raise FetchError("Soliq sahifasida chek topilmadi. QR yoki kiritilgan raqamlarni tekshiring.")
        raw["url"] = qr.url
        rc = from_page(raw)
        if not rc.sign:
            rc.sign = qr.sign
        return rc, raw
