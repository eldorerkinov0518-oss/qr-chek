"""Soliq chek ma'lumotini tartibli ko'rinishga keltirish.

Kirish: extract.js qaytargan lug'at (header, items, totals, url).
Chiqish: Receipt obyekti — sotuvchi, STIR, sana, mahsulotlar (QQS ajratilgan).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import parse_qs, urlencode, urlparse

CHECK_URL = "https://ofd.soliq.uz/check"
KOPEK = Decimal("0.01")


def num(text: str | None) -> Decimal:
    """'300,000.00' / '16981.13' / '6 %' / '1 995 000,00' -> Decimal."""
    if text is None:
        return Decimal(0)
    s = str(text).replace(" ", " ").replace("%", "").strip()
    if not s:
        return Decimal(0)
    s = s.replace(" ", "")
    if "," in s and "." in s:  # 300,000.00 -> minglik vergul
        s = s.replace(",", "")
    elif "," in s:  # 1995000,00 -> o'nlik vergul
        s = s.replace(",", ".")
    try:
        return Decimal(s)
    except Exception:
        return Decimal(0)


def r2(x: Decimal) -> Decimal:
    return x.quantize(KOPEK, rounding=ROUND_HALF_UP)


@dataclass
class QRData:
    """QR havoladagi 4 ta qiymat."""

    terminal: str  # t — fiskal modul / terminal (masalan LG000000000001)
    number: str  # r — chek raqami
    when: str  # c — sana-vaqt yyyyMMddHHmmss
    sign: str  # s — fiskal belgi

    @property
    def url(self) -> str:
        q = {"t": self.terminal, "r": self.number, "c": self.when, "s": self.sign}
        return f"{CHECK_URL}?{urlencode(q)}"

    @property
    def key(self) -> str:
        """Takrorni aniqlash kaliti."""
        return f"{self.terminal}:{self.number}:{self.sign}"


# USB skaner rus klaviaturasida «yozsa» havola kirillcha chiqadi: реезы://... -> https://...
_RU = 'йцукенгшщзхъфывапролджэячсмитьбю.ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,ё"№;:?Ё'
_EN = "qwertyuiop[]asdfghjkl;'zxcvbnm,./QWERTYUIOP{}ASDFGHJKL:\"ZXCVBNM<>?`@#$^&~"
_LAYOUT = str.maketrans(_RU, _EN)


def fix_layout(text: str) -> str:
    t = (text or "").strip()
    if re.search(r"[а-яё]", t, re.I) and not t.lower().startswith("http"):
        conv = t.translate(_LAYOUT)
        if conv.lower().startswith("http"):
            return conv
    return t


def parse_qr(text: str) -> QRData:
    """QR matni (havola) -> QRData. Xato bo'lsa ValueError."""
    text = fix_layout(text)
    u = urlparse(text)
    if "soliq.uz" not in (u.netloc or ""):
        raise ValueError("Bu soliq cheki QR kodi emas")
    q = {k: v[0].strip() for k, v in parse_qs(u.query).items() if v}
    missing = [k for k in ("t", "r", "c") if not q.get(k)]
    if missing:
        raise ValueError("QR havolada ma'lumot yetishmaydi: " + ", ".join(missing))
    return QRData(q["t"], q["r"], q["c"], q.get("s", ""))


def manual_qr(terminal: str, number: str, date: str, time: str, sign: str) -> QRData:
    """Qo'lda kiritilgan raqamlardan QRData.

    date: 'DD.MM.YYYY' yoki 'DD-MM-YYYY'; time: 'HH:MM' yoki 'HH:MM:SS'.
    Soniya noma'lum bo'lsa 00 qo'yiladi — soliq chekni terminal, raqam va
    fiskal belgi bo'yicha topadi (12.12.2026 dagi chekda tekshirilgan).
    """
    d = re.split(r"[.\-/]", date.strip())
    if len(d) != 3:
        raise ValueError("Sana DD.MM.YYYY ko'rinishida bo'lsin")
    t = (time.strip().split(":") + ["00", "00"])[:3]
    when = f"{int(d[2]):04d}{int(d[1]):02d}{int(d[0]):02d}{int(t[0]):02d}{int(t[1]):02d}{int(t[2]):02d}"
    if not terminal.strip() or not number.strip():
        raise ValueError("Terminal va chek raqami kerak")
    return QRData(terminal.strip().upper(), number.strip().lstrip("№"), when, sign.strip())


@dataclass
class Item:
    name: str
    qty: Decimal
    unit: str
    total: Decimal  # QQS bilan, chegirmadan keyin
    vat_rate: Decimal  # foiz, masalan 12
    vat: Decimal  # QQS summasi
    mxik: str
    mxik_name: str
    barcode: str = ""
    marking: str = ""
    discount: Decimal = Decimal(0)

    @property
    def net(self) -> Decimal:
        """QQSsiz summa (Стоимость поставки)."""
        return r2(self.total - self.vat)

    @property
    def price_net(self) -> Decimal:
        """Bir birlik narxi, QQSsiz."""
        return r2(self.net / self.qty) if self.qty else self.net

    @property
    def price_gross(self) -> Decimal:
        return r2(self.total / self.qty) if self.qty else self.total


@dataclass
class Receipt:
    seller: str
    stir: str
    address: str
    terminal: str
    number: str
    dt: datetime
    kind: str  # Savdo cheki/Sotuv yoki Qaytarish
    kkm_name: str
    kkm_sn: str
    items: list[Item] = field(default_factory=list)
    cash: Decimal = Decimal(0)
    card: Decimal = Decimal(0)
    card_type: str = ""
    total: Decimal = Decimal(0)
    vat_total: Decimal = Decimal(0)
    url: str = ""
    sign: str = ""

    @property
    def key(self) -> str:
        return f"{self.terminal}:{self.number}:{self.sign}"

    @property
    def net_total(self) -> Decimal:
        return r2(self.total - self.vat_total)

    @property
    def is_refund(self) -> bool:
        return "qaytar" in self.kind.lower() or "возврат" in self.kind.lower()

    def check(self) -> list[str]:
        """Ichki moslik tekshiruvi: ogohlantirishlar ro'yxati."""
        warn = []
        s = sum((i.total for i in self.items), Decimal(0))
        if r2(s) != r2(self.total):
            warn.append(f"Mahsulotlar yig'indisi {r2(s)} jami to'lov {r2(self.total)} bilan teng emas")
        v = sum((i.vat for i in self.items), Decimal(0))
        if abs(r2(v) - r2(self.vat_total)) > Decimal("0.05"):
            warn.append(f"QQS yig'indisi {r2(v)} umumiy QQS {r2(self.vat_total)} bilan teng emas")
        for i in self.items:
            if i.unit.lower().startswith("тонн") and re.search(r"\d\s*л\b|литр", i.name.lower()):
                warn.append(f"«{i.name}»: soliqda o'lchov birligi «{i.unit}», miqdor esa litrda ko'rinadi")
            if i.vat_rate and i.total:
                expect = r2(i.total * i.vat_rate / (100 + i.vat_rate))
                if abs(expect - i.vat) > Decimal("0.05"):
                    warn.append(f"«{i.name}»: QQS {i.vat}, {i.vat_rate}% bo'yicha {expect} bo'lishi kerak edi")
        return warn


_DT = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})\s+(\d{2}):(\d{2})(?::(\d{2}))?$")


def _stir_from_address(line: str) -> tuple[str, str]:
    """'TEST KO'CHASI 1 0300000001' -> (manzil, '300000001').

    Soliq sahifasi STIR ni manzil oxiriga 10 xonali qilib qo'shadi (oldida 0).
    JSHSHIR 14 xonali bo'ladi.
    """
    m = re.search(r"\s(\d{9,14})\s*$", line)
    if not m:
        return line.strip(), ""
    code = m.group(1)
    if len(code) == 10 and code.startswith("0"):
        code = code[1:]
    return line[: m.start()].strip(), code


def from_page(data: dict) -> Receipt:
    """extract.js natijasidan Receipt."""
    if not data.get("ok"):
        reason = data.get("reason", "")
        if reason == "not-ready":
            raise ValueError("Chek soliqda hali shakllanmagan (48 soatgacha vaqt olishi mumkin)")
        raise ValueError("Chek sahifasidan ma'lumot o'qilmadi: " + reason)
    h = [x for x in data.get("header", []) if x]
    kind = h[0] if h else ""
    seller = h[1] if len(h) > 1 else ""
    address, stir = _stir_from_address(h[2] if len(h) > 2 else "")
    terminal = number = kkm_name = kkm_sn = ""
    dt = None
    for line in h[3:]:
        if line.lower().startswith("chek raqami"):
            number = line.split(":", 1)[1].strip()
        elif line.lower().startswith("onlayn nkm"):
            kkm_name = line.split(":", 1)[1].strip()
        elif line.upper().startswith("SN:"):
            kkm_sn = line.split(":", 1)[1].strip()
        elif _DT.match(line):
            g = _DT.match(line).groups()
            dt = datetime(int(g[2]), int(g[1]), int(g[0]), int(g[3]), int(g[4]), int(g[5] or 0))
        elif not terminal and re.fullmatch(r"[A-Z]{2}\d{6,}", line):
            terminal = line
    sign = ""
    if data.get("url"):
        try:
            qr = parse_qr(data["url"])
            sign = qr.sign
            terminal = terminal or qr.terminal
            number = number or qr.number
            if dt is None:
                dt = datetime.strptime(qr.when, "%Y%m%d%H%M%S")
        except ValueError:
            pass
    if dt is None:
        raise ValueError("Chek sanasi topilmadi")

    items = []
    for it in data.get("items", []):
        a = it.get("attrs", {})
        disc = a.get("Chegirma/Boshqa", "0/0").split("/")[0]
        items.append(
            Item(
                name=it.get("name", "").strip(),
                qty=num(it.get("qty")),
                unit=a.get("O'lchov birligi", "").strip(),
                total=num(it.get("amount")),
                vat_rate=num(a.get("QQS foizi")),
                vat=num(a.get("QQS qiymati")),
                mxik=a.get("MXIK kodi", "").strip(),
                mxik_name=a.get("MXIK nomi", "").strip(),
                barcode=a.get("Shtrix kodi", "").strip(),
                marking=a.get("Markirovka kodi", "").strip(),
                discount=num(disc),
            )
        )
    t = data.get("totals", {})
    return Receipt(
        seller=seller,
        stir=stir,
        address=address,
        terminal=terminal,
        number=number,
        dt=dt,
        kind=kind,
        kkm_name=kkm_name,
        kkm_sn=kkm_sn,
        items=items,
        cash=num(t.get("Naqd pul")),
        card=num(t.get("Bank kartalari")),
        card_type=t.get("Bank kartasi turi", ""),
        total=num(t.get("Jami to'lov")),
        vat_total=num(t.get("Umumiy QQS qiymati")),
        url=data.get("url", ""),
        sign=sign,
    )
