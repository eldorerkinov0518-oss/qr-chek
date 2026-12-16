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


SUCCESS_RE = re.compile(r"муваффақият|успешно|muvaffaqiyat", re.I)

# Sahifadagi jadvallar: sarlavhalar va qatorlar (birinchi «Фискал белги» ustunli jadval)
TABLE_JS = """
(() => {
  const t = [...document.querySelectorAll('table')].find(x => [...x.querySelectorAll('th')].some(h => /Фискал белги|Фискальный признак/i.test(h.textContent)));
  if (!t) return null;
  const head = [...t.querySelectorAll('thead th')].map(h => h.textContent.trim());
  const rows = [...t.querySelectorAll('tbody tr')].map(r => [...r.cells].map(c => c.textContent.trim()));
  return rows.filter(r => r.length === head.length).map(r => Object.fromEntries(head.map((h, i) => [h, r[i]])));
})()
"""


def _find_row(rows: list[dict], sign: str) -> dict | None:
    for r in rows:
        sign_col = next((v for k, v in r.items() if re.search("Фискал белги|Фискальный признак", k, re.I)), "")
        if sign_col.replace(" ", "") != sign:
            continue
        reg = next((v for k, v in r.items() if re.search("Рўйхатга олинган|Дата регистрации", k, re.I)), "")
        dele = next((v for k, v in r.items() if re.search("Ўчирилган|Дата удаления", k, re.I)), "")
        if dele:
            return {"status": "deleted", "date": dele}
        return {"status": "registered", "date": reg}
    return None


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

    async def submit(self, sign: str) -> tuple[str, dict | None]:
        """«Юбориш» ni bosadi. Natija: (saytning xabari, ro'yxatdagi holat).

        Sayt «Маълумотлар муваффақиятли сақланди!» desa — yuborilgan. Boshqa xabar — xato.
        """
        form = await self._form()
        await form.get_by_role("button", name="Юбориш").click()
        msg = ""
        for _ in range(24):  # xabar 2–3 soniya ko'rinib, yo'qoladi — tez-tez qaraymiz
            await asyncio.sleep(0.25)
            msg = await self._message()
            if msg:
                break
        if msg and not SUCCESS_RE.search(msg):
            raise KabinetError(f"my.soliq.uz: {msg}")
        status = await self.read_status(sign)
        if not msg and not status:
            raise KabinetError("my.soliq.uz javob bermadi — chek ro'yxatda ham ko'rinmayapti. Oynada tekshiring.")
        return msg, status or {"status": "registered", "date": ""}

    async def read_status(self, sign: str) -> dict | None:
        """Forma ostidagi ro'yxatdan chek holatini o'qiydi.

        Ustunlar (16.12.2026): … Фискал белги … Рўйхатга олинган сана, Ўчирилган сана, Ўчириш, Янгилаш.
        Natija: {"status": "registered"|"deleted", "date": "YYYY-MM-DD"} yoki None (topilmadi).
        """
        await self._form()
        p = self.page
        await p.goto(self.url, wait_until="domcontentloaded")
        await self._form()
        for attempt in range(2):
            for _ in range(20):
                rows = await p.evaluate(TABLE_JS)
                if rows is not None:
                    break
                await asyncio.sleep(0.5)
            hit = _find_row(rows or [], sign)
            if hit:
                return hit
            if attempt == 0:  # birinchi sahifada yo'q — qidiruv maydoni orqali
                try:
                    box = p.locator("input[placeholder='Қидириш']").last
                    await box.fill(sign)
                    btn = box.locator("xpath=following::button[1]")
                    if await btn.count():
                        await btn.first.click()
                    else:
                        await box.press("Enter")
                    await asyncio.sleep(2)
                except Exception:
                    break
        return None

    async def is_registered(self, sign: str) -> bool:
        st = await self.read_status(sign)
        return bool(st and st["status"] == "registered")

    async def _message(self) -> str:
        loc = self.page.locator(".ant-message-notice, .ant-notification-notice, .Toastify__toast, [role=alert]")
        try:
            if await loc.count():
                return (await loc.last.inner_text()).strip()[:300]
        except Exception:
            pass
        return ""
