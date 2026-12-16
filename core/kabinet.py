"""my.soliq.uz — «ЮШларнинг корпоратив карталар орқали амалга оширилган тўлов чекларини рўйхатга олиш».

Dastur alohida Edge oynasini ochadi (o'z profili bilan). Foydalanuvchi u yerga ЭЦП bilan
o'zi kiradi — dastur kalit va parolni ko'rmaydi. Keyin dastur formani to'ldiradi:
fiskal belgi, fiskal modul (prefiks + raqam), chek raqami → «Қидириш» → sayt STIR, summa,
QQS, karta turini o'zi chiqaradi → dastur ularni bizdagi chek bilan solishtiradi → RRN yozadi.
«Юбориш»: bitta chekda foydalanuvchi o'zi bosadi; ko'p chekda — tasdiqdan keyin dastur bosadi
va «Ҳисобга олинган чеклар» ro'yxatidan tekshiradi.
"""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

FORM_URL = "https://my.soliq.uz/remotes-services/online-and-virtual-cashbox/corporate-cheques?interactiveId=762"
PREFIXES = ("UZ", "ZZ", "VG", "NA", "EZ", "EP", "LG", "YZ")


class KabinetError(Exception):
    pass


class NeedLogin(KabinetError):
    def __init__(self):
        super().__init__("my.soliq.uz ga kirilmagan. Ochilgan oynada «ЭРИ билан кириш» orqali kiring, keyin qayta bosing.")


@dataclass
class FillResult:
    tin: str
    card_sum: Decimal
    vat: Decimal
    total: Decimal
    card_type: str
    rrn_filled: bool
    mismatches: list[str]

    def as_dict(self):
        return {
            "tin": self.tin,
            "card_sum": float(self.card_sum),
            "vat": float(self.vat),
            "total": float(self.total),
            "card_type": self.card_type,
            "rrn_filled": self.rrn_filled,
            "mismatches": self.mismatches,
        }


def split_terminal(terminal: str) -> tuple[str, str]:
    t = terminal.strip().upper()
    m = re.fullmatch(r"([A-Z]{2})(\d+)", t)
    if not m:
        raise KabinetError(f"Fiskal modul raqami tushunarsiz: {terminal}")
    if m.group(1) not in PREFIXES:
        raise KabinetError(f"«{m.group(1)}» prefiksi my.soliq.uz ro'yxatida yo'q")
    return m.group(1), m.group(2)


def _num(s: str) -> Decimal:
    s = (s or "").replace(" ", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(",", "")
    s = s.replace(",", ".")
    try:
        return Decimal(s)
    except Exception:
        return Decimal(0)


class Kabinet:
    def __init__(self, profile_dir: Path, url: str = FORM_URL, headless: bool = False):
        self.profile_dir = profile_dir
        self.url = url
        self.headless = headless
        self._pw = None
        self._ctx = None
        self.page = None
        self.lock = asyncio.Lock()

    @property
    def is_open(self) -> bool:
        return bool(self.page and not self.page.is_closed())

    async def open(self) -> str:
        """Oynani ochadi (yoki oldinga chiqaradi). Natija: 'ready' yoki 'login'."""
        if not self.is_open:
            from playwright.async_api import async_playwright

            self._pw = self._pw or await async_playwright().start()
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            channel = os.environ.get("QRCHEK_KABINET_BROWSER") or ("msedge" if os.name == "nt" else None)
            kw = {"headless": self.headless, "viewport": None, "args": ["--start-maximized"]}
            if channel:
                kw["channel"] = channel
            try:
                self._ctx = await self._pw.chromium.launch_persistent_context(str(self.profile_dir), **kw)
            except Exception as e:
                raise KabinetError(f"Brauzer oynasi ochilmadi: {e}") from e
            self.page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
            await self.page.goto(self.url, wait_until="domcontentloaded")
        else:
            await self.page.bring_to_front()
        return await self.state()

    async def state(self) -> str:
        if not self.is_open:
            return "closed"
        return "login" if "/login" in self.page.url else "ready"

    async def close(self):
        if self._ctx:
            await self._ctx.close()
        if self._pw:
            await self._pw.stop()
        self._ctx = self._pw = self.page = None

    async def _form(self):
        if not self.is_open:
            await self.open()
        p = self.page
        if self.url.split("?")[0] not in p.url:
            await p.goto(self.url, wait_until="domcontentloaded")
        if "/login" in p.url:
            raise NeedLogin()
        form = p.locator("form").filter(has=p.locator("input[name=paymentNo]"))
        try:
            await form.wait_for(timeout=20000)
        except Exception:
            if "/login" in p.url:
                raise NeedLogin()
            raise KabinetError("my.soliq.uz sahifasida forma topilmadi (sayt o'zgargan bo'lishi mumkin)")
        return form

    async def fill(self, terminal: str, number: str, sign: str, rrn: str, expect_total: Decimal, expect_vat: Decimal) -> FillResult:
        """Formani to'ldirib «Қидириш» ni bosadi, natijani tekshiradi, RRN ni yozadi. «Юбориш» ni bosmaydi."""
        prefix, digits = split_terminal(terminal)
        if not sign:
            raise KabinetError("Fiskal belgi yo'q — chekni QR orqali kiriting")
        await self._form()
        p = self.page
        await p.goto(self.url, wait_until="domcontentloaded")  # har chek uchun toza forma
        form = await self._form()
        inputs = form.locator("input:not([type=search])")
        tin = form.locator("input[name=tin]")
        await inputs.nth(0).fill(sign)
        await form.locator(".ant-select-selector").first.click()
        opt = p.locator(".ant-select-dropdown .ant-select-item-option").filter(has_text=re.compile(rf"^\s*{prefix}\s*$"))
        await opt.first.click()
        await inputs.nth(1).fill(digits)
        await form.locator("input[name=paymentNo]").fill(str(number))
        await form.get_by_role("button", name="Қидириш").click()
        # Natijani kutish: STIR maydoni to'lishi yoki xato xabari
        for _ in range(40):
            await asyncio.sleep(0.4)
            if (await tin.input_value()).strip():
                break
            msg = await self._message()
            if msg:
                raise KabinetError(f"my.soliq.uz: {msg}")
        else:
            raise KabinetError("my.soliq.uz chekni topmadi (javob kelmadi)")
        vals = {
            n: (await form.locator(f"input[name={n}]").input_value()).strip()
            for n in ("tin", "deliverySum", "vatTotal", "cardTotal", "type")
        }
        res = FillResult(
            tin=vals["tin"],
            card_sum=_num(vals["deliverySum"]),
            vat=_num(vals["vatTotal"]),
            total=_num(vals["cardTotal"]),
            card_type=vals["type"],
            rrn_filled=False,
            mismatches=[],
        )
        if abs(res.total - expect_total) > Decimal("0.01"):
            res.mismatches.append(f"Jami summa: saytda {res.total}, chekda {expect_total}")
        if abs(res.vat - expect_vat) > Decimal("0.01"):
            res.mismatches.append(f"QQS: saytda {res.vat}, chekda {expect_vat}")
        if rrn:
            await form.locator("input[name=rrnCode]").fill(rrn)
            res.rrn_filled = True
        return res

    async def submit_and_verify(self, sign: str) -> bool:
        """«Юбориш» ni bosadi va chek ro'yxatda paydo bo'lganini tekshiradi."""
        form = await self._form()
        await form.get_by_role("button", name="Юбориш").click()
        await asyncio.sleep(1.5)
        msg = await self._message()
        ok = await self.is_registered(sign)
        if not ok and msg:
            raise KabinetError(f"my.soliq.uz: {msg}")
        return ok

    async def is_registered(self, sign: str) -> bool:
        """«Ҳисобга олинган чеклар» jadvalida shu fiskal belgi bormi."""
        await self._form()
        p = self.page
        box = p.locator("input[placeholder='Қидириш']").last
        for _ in range(3):
            try:
                await box.fill(sign)
                await box.press("Enter")
                await asyncio.sleep(1.2)
                txt = await p.locator("table").last.inner_text(timeout=5000)
                if sign in txt.replace(" ", ""):
                    return True
            except Exception:
                pass
            await asyncio.sleep(0.8)
        return False

    async def _message(self) -> str:
        loc = self.page.locator(".ant-message-notice, .ant-notification-notice, .Toastify__toast, [role=alert]")
        try:
            if await loc.count():
                return (await loc.last.inner_text()).strip()[:300]
        except Exception:
            pass
        return ""
