"""Chek rasmidan matn o'qish (OCR): QR o'qilmaganda fiskal chek raqamlari va bank chekidagi RRN.

OCR modeli dastur ichida keladi (rapidocr-onnxruntime), internet shart emas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

_engine = None


def ocr_lines(data: bytes) -> list[str]:
    global _engine
    import cv2
    import numpy as np

    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _engine = RapidOCR()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return []
    h, w = img.shape[:2]
    if max(h, w) < 1000:  # kichik rasmni kattalashtirish OCR ni yaxshilaydi
        img = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    res, _ = _engine(img)
    return [r[1].strip() for r in (res or []) if r[1].strip()]


@dataclass
class FiscalGuess:
    terminal: str = ""
    number: str = ""
    sign: str = ""
    alt_numbers: tuple = ()  # OCR «№» ni «N9» deb o'qishi mumkin — muqobil raqamlar
    date: str = ""  # DD.MM.YYYY
    time: str = ""  # HH:MM

    @property
    def complete(self) -> bool:
        return bool(self.terminal and self.number and self.date)


@dataclass
class SlipGuess:
    rrn: str = ""
    amount: Decimal | None = None
    dt: datetime | None = None


_TERM = re.compile(r"\b([A-Z]{2})\s?(\d{12})\b")
_DATE_FISCAL = re.compile(r"(\d{2})[-.](\d{2})[-.](\d{4})\D{0,3}(\d{2})[:.](\d{2})")


def _after(lines: list[str], i: int, pattern: re.Pattern, span: int = 2) -> re.Match | None:
    for j in range(i, min(len(lines), i + span + 1)):
        m = pattern.search(lines[j])
        if m:
            return m
    return None


def parse_fiscal(lines: list[str]) -> FiscalGuess:
    """Fiskal chek matnidan: terminal (LG…), chek raqami, fiskal belgi, sana-vaqt."""
    g = FiscalGuess()
    up = [x.upper().replace(" ", "") for x in lines]
    for i, s in enumerate(up):
        if not g.terminal:
            m = _TERM.search(s)
            if m:
                g.terminal = m.group(1) + m.group(2)
                # fiskal belgi odatda terminaldan keyingi 1–3 qatorda, 12 xonali
                for j in range(i + 1, min(len(up), i + 4)):
                    mm = re.fullmatch(r"(?:.*?:)?(\d{12})", up[j])
                    if mm:
                        g.sign = mm.group(1)
                        break
        if not g.number and "CHEKRAQAMI" in s:
            m = _after(up, i, re.compile(r"(N|№|NO|NE)?(\d{1,10})$"))
            if m:
                g.number = m.group(2)
                if m.group(1) and len(g.number) > 1 and g.number[0] in "90":
                    g.number, g.alt_numbers = g.number[1:], (g.number,)
        if not g.date and ("VAQTI" in s or "SANA" in s or _DATE_FISCAL.search(s)):
            m = _after(up, i, _DATE_FISCAL, 1)
            if m and 2000 < int(m.group(3)) < 2100:
                g.date = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
                g.time = f"{m.group(4)}:{m.group(5)}"
    return g


def parse_slip(lines: list[str]) -> SlipGuess:
    """Bank terminali (Uzcard/Humo) chekidan: RRN, summa, sana-vaqt."""
    s = SlipGuess()
    up = [x.upper().replace(" ", "") for x in lines]
    for i, x in enumerate(up):
        if not s.rrn and re.match(r"^R?RN:?", x):
            m = _after(up, i, re.compile(r"(?<!\d)(\d{12})(?!\d)"), 1)
            if m:
                s.rrn = m.group(1)
        if s.amount is None and "UZS" in x:
            m = re.search(r"(\d[\d,]*\.\d{2})UZS", x)
            if m:
                s.amount = Decimal(m.group(1).replace(",", ""))
        if s.dt is None:
            m = re.search(r"(20\d{2})-(\d{2})-(\d{2})\D?(\d{2})\D(\d{2})\D(\d{2})", x)
            if m:
                try:
                    s.dt = datetime(*map(int, m.groups()))
                except ValueError:
                    pass
    return s
