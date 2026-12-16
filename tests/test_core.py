import json
from decimal import Decimal
from pathlib import Path

import pytest

from core.exports import Company, didox_xls, reestr_workbook
from core.receipt import from_page, manual_qr, num, parse_qr

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return from_page(json.loads((FIX / name).read_text(encoding="utf-8")))


def test_num_formats():
    assert num("300,000.00") == Decimal("300000.00")
    assert num("16981.13") == Decimal("16981.13")
    assert num("6 %") == Decimal(6)
    assert num("1 995 000,00") == Decimal("1995000.00")
    assert num("") == 0


def test_parse_qr_and_manual_give_same_receipt_key():
    q = parse_qr("https://ofd.soliq.uz/check?t=LG000000000001&r=12345&c=20261212191946&s=100000000001")
    m = manual_qr("lg000000000001", "№12345", "12.12.2026", "19:19", "100000000001")
    assert q.key == m.key
    assert m.when == "20261212191900"


def test_parse_qr_rejects_other_links():
    with pytest.raises(ValueError):
        parse_qr("https://example.com/?t=1&r=2&c=3")


def test_receipt_fields_and_vat_split():
    rc = load("chek_benzin.json")
    assert rc.seller == 'ООО "TEST AZS"'
    assert rc.stir == "300000001"
    assert rc.number == "12345" and rc.terminal == "LG000000000001"
    assert rc.dt.strftime("%d.%m.%Y %H:%M:%S") == "12.12.2026 19:19:46"
    it = rc.items[0]
    assert it.vat == Decimal("16981.13") and it.vat_rate == 6
    assert it.net == Decimal("283018.87")
    assert it.price_net == Decimal("16037.79")
    assert rc.total == Decimal("300000.00") and rc.card == Decimal("300000.00")


def test_unit_mismatch_is_warned():
    rc = load("chek_benzin.json")
    w = rc.check()
    assert any("тонна" in x for x in w)
    assert not any("yig'indisi" in x for x in w)


def test_didox_file_has_loader_columns():
    rc = load("chek_benzin.json")
    h = didox_xls(rc, Company(name="TEST MCHJ", inn="123456789"))
    assert "№ 12345 от 12.12.2026" in h
    assert "02710001007000000\n-\nAI-95 markali benzin" in h
    assert "17,647000" in h and "283 018,87" in h and "16 981,13" in h and "300 000,00" in h
    assert ">6%<" in h
    assert "300000001" in h


def test_reestr_and_monthly_sheets():
    rc = load("chek_benzin.json")
    wb = reestr_workbook([rc])
    assert wb.sheetnames == ["Reestr", "Oylik - sotuvchi", "Oylik - mahsulot"]
    ws = wb["Reestr"]
    assert ws.cell(2, 12).value == 283018.87 and ws.cell(2, 14).value == 16981.13
    assert wb["Oylik - sotuvchi"].cell(2, 1).value == "2026-12"


def test_ocr_parsers_on_receipt_text():
    from core.ocr import parse_fiscal, parse_slip

    g = parse_fiscal(json.loads((FIX / "ocr_fiskal.json").read_text(encoding="utf-8")))
    assert (g.terminal, g.number, g.sign, g.date, g.time) == ("LG000000000001", "12345", "100000000001", "12.12.2026", "19:19")
    assert g.alt_numbers == ("912345",)  # «№» OCR da «N9» bo'lib qolishi mumkin
    s = parse_slip(json.loads((FIX / "ocr_bank.json").read_text(encoding="utf-8")))
    assert s.rrn == "000000000777" and s.amount == 300000 and s.dt.minute == 19


def test_scanner_in_russian_layout():
    from core.receipt import parse_qr

    url = "https://ofd.soliq.uz/check?t=LG000000000001&r=12345&c=20261212191946&s=100000000001"
    en = "qwertyuiopasdfghjklzxcvbnmQWERTYUIOPASDFGHJKLZXCVBNM:/.?&"
    ruk = "йцукенгшщзфывапролдячсмитьЙЦУКЕНГШЩЗФЫВАПРОЛДЯЧСМИТЬЖ.ю,?"
    ru = url.translate(str.maketrans(en, ruk))
    assert ru.startswith("реезыЖ..")
    assert parse_qr(ru).key == parse_qr(url).key
