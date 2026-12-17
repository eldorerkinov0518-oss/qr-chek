"""Didox hisob-fakturasi (.xls — aslida HTML jadval) ni o'qish: oddiy, farm (seriya, retsept, ustama) va aksizli.

Ustunlar sarlavha matni bo'yicha aniqlanadi (tartib fakturaga qarab o'zgaradi):
  oddiy  — № | Nomi | MXIK | O'lch. | Soni | Narx | Stoimost | QQS(stavka, summa) | Jami | Kelib chiqishi
  farm   — … MXIK | Otpusk | Seriya | O'lch. | Bazaviy narx | Ustama % | Soni | Narx | …
  aksiz  — … Narx | Aksiz(stavka, summa) | Stoimost (aksiz bilan) | QQS | …
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from bs4 import BeautifulSoup

from .receipt import fix_layout, num


@dataclass
class FItem:
    name: str
    mxik: str
    mxik_name: str
    unit: str
    qty: Decimal
    price: Decimal
    cost: Decimal  # Стоимость поставки (aksiz bilan, QQSsiz)
    vat_rate: Decimal
    vat: Decimal
    total: Decimal  # QQS bilan
    origin: str = ""
    series: str = ""  # farm
    dispensing: str = ""  # farm: «Без рецепта» / «По рецепту»
    base_price: Decimal = Decimal(0)  # farm
    markup: Decimal = Decimal(0)  # farm, %
    excise_rate: str = ""  # aksiz stavkasi (matn: «15000» yoki «10%»)
    excise: Decimal = Decimal(0)


@dataclass
class Faktura:
    number: str
    date: date
    contract_no: str
    contract_date: date | None
    seller: str
    seller_inn: str
    seller_vat_code: str
    seller_account: str
    seller_mfo: str
    seller_address: str
    buyer: str
    buyer_inn: str
    items: list[FItem] = field(default_factory=list)
    didox_id: str = ""
    roaming_id: str = ""

    @property
    def kind(self) -> str:
        if any(i.excise for i in self.items):
            return "aksiz"
        if any(i.series or i.dispensing for i in self.items):
            return "farm"
        return "oddiy"

    @property
    def cost(self) -> Decimal:
        return sum((i.cost for i in self.items), Decimal(0))

    @property
    def vat(self) -> Decimal:
        return sum((i.vat for i in self.items), Decimal(0))

    @property
    def excise(self) -> Decimal:
        return sum((i.excise for i in self.items), Decimal(0))

    @property
    def total(self) -> Decimal:
        return sum((i.total for i in self.items), Decimal(0))

    @property
    def key(self) -> str:
        """Takrorni aniqlash: Rouming ID bo'lsa — u, aks holda sotuvchi STIR + raqam + sana."""
        return self.roaming_id or f"{self.seller_inn}:{self.number}:{self.date:%Y%m%d}"


def _t(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el is not None else ""


def _date(s: str) -> date | None:
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", s or "")
    return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date() if m else None


# Sarlavha → maydon nomi (ichki sarlavha «Ставка/Сумма» ota sarlavhaga qo'shiladi)
_COLS = [
    (r"^№$", "n"),
    (r"^Наименование", "name"),
    (r"Идентификационный код", "mxik"),
    (r"Отпуск лекарств", "dispensing"),
    (r"^Серия", "series"),
    (r"^Единица", "unit"),
    (r"^Базовая цена", "base_price"),
    (r"^Наценка", "markup"),
    (r"^Количество", "qty"),
    (r"^Цена", "price"),
    (r"^Акциз.*/Ставка", "excise_rate"),
    (r"^Акциз.*/Сумма", "excise"),
    (r"^Стоимость поставки с учетом", "total"),
    (r"^Стоимость поставки$", "cost"),
    (r"^НДС/Ставка", "vat_rate"),
    (r"^НДС/Сумма", "vat"),
    (r"^Происхождение", "origin"),
]


def _columns(thead) -> list[str]:
    rows = thead.find_all("tr")
    top, sub = rows[0].find_all("th"), (rows[1].find_all("th") if len(rows) > 1 else [])
    names, si = [], 0
    for th in top:
        span = int(th.get("colspan", 1))
        title = _t(th)
        if span > 1:
            for _ in range(span):
                names.append(f"{title}/{_t(sub[si]) if si < len(sub) else ''}")
                si += 1
        else:
            names.append(title)
    keys = []
    for n in names:
        key = next((k for pat, k in _COLS if re.search(pat, n, re.I)), "")
        keys.append(key)
    return keys


def _party(table) -> dict:
    out = {}
    for tr in table.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) >= 2:
            out[_t(tds[0]).rstrip(":")] = _t(tds[1])
    return out


def parse_didox_xls(content: str | bytes) -> Faktura:
    """Didox'dan yuklangan «Счет-фактура … .xls» (HTML) faylini o'qiydi. Xato bo'lsa ValueError."""
    if isinstance(content, bytes):
        content = content.decode("utf-8", errors="replace")
    soup = BeautifulSoup(content, "html.parser")
    title = _t(soup.select_one(".be__title"))
    m = re.search(r"№\s*(\S+)\s+от\s+(\d{2}\.\d{2}\.\d{4})", title)
    if not m:
        raise ValueError("Bu Didox hisob-fakturasi fayli emas (sarlavha topilmadi)")
    number, fdate = m.group(1), _date(m.group(2))
    cm = re.search(r"договору\s*№\s*(\S*)\s+от\s+(\d{2}\.\d{2}\.\d{4})", title)
    parties = [_party(t) for t in soup.find_all("table") if t.find(string=re.compile("Поставщик|Покупатель"))
               and not t.find("table")]  # fmt: skip
    sel = next((p for p in parties if "Поставщик" in p), {})
    buy = next((p for p in parties if "Покупатель" in p), {})

    def inn(p):
        return next((v for k, v in p.items() if k.startswith("Идентификационный номер")), "")

    pt = soup.select_one("table.be__products-table")
    if pt is None or pt.thead is None:
        raise ValueError("Fakturada mahsulotlar jadvali topilmadi")
    keys = _columns(pt.thead)
    items = []
    for tr in pt.tbody.find_all("tr", recursive=False):
        tds = tr.find_all("td", recursive=False)
        if len(tds) != len(keys) or not _t(tds[0]).isdigit():
            continue  # «Итого» qatori va bo'sh qatorlar
        v = {k: _t(td) for k, td in zip(keys, tds, strict=False) if k}
        mx = re.match(r"(\d{17})\s*-?\s*(.*)", v.get("mxik", ""))
        items.append(
            FItem(
                name=re.sub(r"\s*сер\.\s*\S+$", "", v.get("name", "")).strip(),
                mxik=mx.group(1) if mx else v.get("mxik", ""),
                mxik_name=mx.group(2).strip() if mx else "",
                unit=v.get("unit", ""),
                qty=num(v.get("qty")),
                price=num(v.get("price")),
                cost=num(v.get("cost")),
                vat_rate=num(v.get("vat_rate")) if re.search(r"\d", v.get("vat_rate", "")) else Decimal(0),
                vat=num(v.get("vat")) if re.search(r"\d", v.get("vat", "")) else Decimal(0),
                total=num(v.get("total")),
                origin=v.get("origin", ""),
                series=v.get("series", ""),
                dispensing=v.get("dispensing", ""),
                base_price=num(v.get("base_price")),
                markup=num(v.get("markup")),
                excise_rate=v.get("excise_rate", ""),
                excise=num(v.get("excise")),
            )
        )
    if not items:
        raise ValueError("Fakturada mahsulot qatorlari topilmadi")
    return Faktura(
        number=number,
        date=fdate,
        contract_no=cm.group(1) if cm else "",
        contract_date=_date(cm.group(2)) if cm else None,
        seller=sel.get("Поставщик", ""),
        seller_inn=inn(sel),
        seller_vat_code=re.sub(r"\s*\(.*", "", sel.get("Регистрационный код плательщика НДС", "")),
        seller_account=sel.get("Р/С", ""),
        seller_mfo=sel.get("МФО", ""),
        seller_address=sel.get("Адрес", ""),
        buyer=buy.get("Покупатель", ""),
        buyer_inn=inn(buy),
        items=items,
    )


def ids_from_pdf_text(text: str) -> tuple[str, str]:
    """PDF matnidan Didox va Rouming hujjat ID lari."""
    d = re.search(r"ID документа \(Didox\.uz\):\s*([0-9a-f]{32})", text)
    r = re.search(r"ID документа \(Rouming\.uz\):\s*([0-9a-f]{24})", text)
    return (d.group(1) if d else "", r.group(1) if r else "")


def ids_from_qr(url: str) -> tuple[str, str]:
    """Faktura QR havolasi (my3.soliq.uz/roaming-viewer/...?id=…&tinOrPinfl=…) → (Rouming ID, sotuvchi STIR)."""
    url = fix_layout(url or "")  # skaner rus klaviaturasida yozgan bo'lsa
    m = re.search(r"roaming-viewer.*[?&]id=([0-9a-f]{24}).*?tinOrPinfl=(\d{9,14})", url)
    if not m:
        raise ValueError("Bu hisob-faktura QR kodi emas")
    return m.group(1), m.group(2)
