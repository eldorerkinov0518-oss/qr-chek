"""Chiqish fayllari: Didox ko'rinishidagi .xls (1C yuklovchisi uchun), Excel reestr, oylik hisobot."""

from __future__ import annotations

import html
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .receipt import Receipt, r2


@dataclass
class Company:
    """Xaridor (bizning korxona) rekvizitlari — sozlamalardan olinadi."""

    name: str = ""
    address: str = ""
    inn: str = ""
    vat_code: str = ""
    account: str = ""
    mfo: str = ""


# ---------- Didox .xls (HTML jadval) ----------


def _money(x: Decimal) -> str:
    """1995000 -> '1 995 000,00' (Didox ko'rinishi)."""
    s = f"{r2(x):,.2f}"  # 1,995,000.00
    return s.replace(",", " ").replace(".", ",")


def _qty(x: Decimal) -> str:
    """105 -> '105,000000'."""
    return f"{x:.6f}".replace(".", ",")


def _rate(r: Decimal) -> str:
    return f"{r.normalize():f}%"


def _party(title: str, name: str, address: str, inn: str, vat_code: str, account: str, mfo: str, span: int) -> str:
    e = html.escape
    rows = [
        (f"{title}:", e(name)),
        ("Адрес:", e(address)),
        (f"Идентификационный номер {'поставщика' if title == 'Поставщик' else 'покупателя'} (ИНН):", e(inn)),
        ("Регистрационный код плательщика НДС:", e(vat_code) + " &nbsp;"),
        ("Р/С:", e(account) + "&nbsp;"),
        ("МФО:", e(mfo) + "&nbsp;"),
        ("TG:", ""),
    ]
    out = ['<table border="1">']
    for label, val in rows:
        out.append(f'<tr>\n<td colspan="{span}">\n{label}\n</td>\n<td colspan="3" align="left">\n{val}\n</td>\n</tr>')
    out.append("</table>")
    return "\n".join(out)


def didox_xls(rc: Receipt, buyer: Company) -> str:
    """Chekni Didox hisob-fakturasi .xls ko'rinishida qaytaradi (1C «Загрузка поступления
    товаров из Excel файла Didox.uz» qayta ishlovi uchun)."""
    e = html.escape
    date = rc.dt.strftime("%d.%m.%Y")
    head = (
        '<html xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:x="urn:schemas-microsoft-com:office:excel" xmlns="http://www.w3.org/TR/REC-html40">'
        '<meta http-equiv="content-type" content="application/vnd.ms-excel; charset=UTF-8"><head>'
        "<!--[if gte mso 9]><xml><x:ExcelWorkbook><x:ExcelWorksheets><x:ExcelWorksheet>"
        "<x:Name>Worksheet</x:Name><x:WorksheetOptions><x:DisplayGridlines/></x:WorksheetOptions>"
        "</x:ExcelWorksheet></x:ExcelWorksheets></x:ExcelWorkbook></xml><![endif]--></head><body><table>"
    )
    title = (
        '<table>\n<tr><th colspan="11" rowspan="3" align="center"><div class="be__title">\n'
        f"Счет-фактура<br>№ {e(rc.number)} от {date}<br>к договору № б/н от {date}</div></th></tr>\n</table>\n"
        '<tr><td colspan="11">&nbsp;</td></tr>\n'
    )
    parties = (
        '<table>\n<tr>\n<td colspan="5">\n'
        + _party("Поставщик", rc.seller, rc.address, rc.stir, "", "", "", 2)
        + '\n</td>\n<td colspan="6">\n'
        + _party("Покупатель", buyer.name, buyer.address, buyer.inn, buyer.vat_code, buyer.account, buyer.mfo, 3)
        + "\n</td>\n</tr>\n</table>\n"
        '<tr><td colspan="11">&nbsp;</td></tr>\n'
    )
    thead = (
        '<table class="be__products-table" border="1">\n<thead>\n<tr>\n'
        '<th rowspan="2">№</th>\n<th rowspan="2">Наименование товаров (услуг)</th>\n'
        '<th rowspan="2" class="be__w-30">Идентификационный код и название по Единому электронному '
        "национальному каталогу товаров (услуг)</th>\n"
        '<th rowspan="2">Единица измерения</th>\n<th rowspan="2">Количество</th>\n'
        '<th rowspan="2">Цена</th>\n<th rowspan="2">Стоимость<br>поставки</th>\n'
        '<th colspan="2">НДС</th>\n<th rowspan="2">Стоимость поставки<br>с учетом НДС</th>\n'
        '<th rowspan="2">Происхождение товара</th>\n</tr>\n<tr>\n<th>Ставка</th>\n<th>Сумма</th>\n</tr>\n'
        "<tr>\n<td></td>\n" + "".join(f'<td class="be__tac">{n}</td>\n' for n in range(1, 11)) + "</tr>\n</thead>\n<tbody>\n"
    )
    rows = []
    net_sum = vat_sum = gross_sum = Decimal(0)
    for n, it in enumerate(rc.items, 1):
        net_sum += it.net
        vat_sum += it.vat
        gross_sum += it.total
        if it.vat:
            vat_cells = f'<td class="be__tac">{_rate(it.vat_rate)}</td>\n<td class="be__tar_no_wrap">{_money(it.vat)}</td>\n'
        else:
            vat_cells = '<td class="be__tac"> Без</td>\n<td class="be__tac"> НДС</td>\n'
        rows.append(
            "<tr>\n"
            f'<td class="be__tac">{n}</td>\n'
            f'<td class="be__word_wrap">{e(it.name)}</td>\n'
            f'<td class="be__word_wrap">\n{e(it.mxik)}\n-\n{e(it.mxik_name)}\n</td>\n'
            f"<td>\n{e(it.unit)}\n</td>\n"
            f'<td class="be__tac_no_wrap">\n{_qty(it.qty)}\n</td>\n'
            f'<td class="be__tar_no_wrap">\n{_money(it.price_net)}\n</td>\n'
            f'<td class="be__tar_no_wrap">{_money(it.net)}</td>\n' + vat_cells + f'<td class="be__tar_no_wrap">{_money(it.total)}</td>\n'
            "<td>Купля-продажа</td>\n</tr>\n"
        )
    total_row = (
        '<tr>\n<td class="be__tar bold" colspan="2">Итого</td>\n<td></td>\n<td></td>\n<td></td>\n<td></td>\n'
        f'<td class="be__tar bold">{_money(net_sum)}</td>\n'
        f'<td colspan="2">{_money(vat_sum) if vat_sum else ""}</td>\n'
        f'<td class="be__tar bold">{_money(gross_sum)}</td>\n<td class="be__tar"></td>\n</tr>\n'
    )
    vat_note = f". в т. ч. НДС: {r2(vat_sum):.2f}" if vat_sum else ". Без НДС"
    tail = (
        "</tbody>\n</table>\n"
        '<tr><td colspan="11">&nbsp;</td></tr>\n'
        f'<div class="be__doc_totalsum">\nВсего к оплате: {_money(gross_sum)} сум\n{vat_note}\n.\n</div>\n'
        "</table></body></html>"
    )
    return head + title + parties + thead + "".join(rows) + total_row + tail


def didox_filename(rc: Receipt) -> str:
    return f"Счет-фактура без акта_ {rc.number} от {rc.dt.strftime('%d.%m.%Y')} .xls"


def write_didox(rc: Receipt, buyer: Company, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / didox_filename(rc)
    p.write_text(didox_xls(rc, buyer), encoding="utf-8")
    return p


# ---------- Excel reestr va oylik hisobot ----------

THIN = Side(style="thin", color="B7C3D0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="1F4E79")
HEAD_FONT = Font(bold=True, color="FFFFFF")
MONEY = "#,##0.00"
QTY = "#,##0.000"


def _sheet_header(ws, cols: list[tuple[str, int]]):
    for c, (title, width) in enumerate(cols, 1):
        cell = ws.cell(row=1, column=c, value=title)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
        ws.column_dimensions[get_column_letter(c)].width = width
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "A2"


def _f(x: Decimal) -> float:
    return float(r2(x))


def reestr_workbook(receipts: list[Receipt]) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Reestr"
    cols = [
        ("Sana", 11),
        ("Vaqt", 8),
        ("Chek №", 9),
        ("Sotuvchi", 28),
        ("STIR", 11),
        ("Mahsulot", 34),
        ("MXIK", 19),
        ("MXIK nomi", 28),
        ("O'lch. bir.", 9),
        ("Soni", 10),
        ("Narx (QQSsiz)", 13),
        ("Summa (QQSsiz)", 14),
        ("QQS %", 7),
        ("QQS summa", 12),
        ("Jami (QQS bilan)", 15),
        ("To'lov", 10),
        ("Karta turi", 11),
        ("Terminal", 16),
        ("Havola", 40),
    ]
    _sheet_header(ws, cols)
    r = 2
    for rc in sorted(receipts, key=lambda x: x.dt):
        sign = -1 if rc.is_refund else 1
        pay = "Karta" if rc.card and not rc.cash else ("Naqd" if rc.cash and not rc.card else "Aralash")
        for it in rc.items:
            vals = [
                rc.dt.date(),
                rc.dt.strftime("%H:%M"),
                rc.number,
                rc.seller,
                rc.stir,
                it.name,
                it.mxik,
                it.mxik_name,
                it.unit,
                float(it.qty) * sign,
                _f(it.price_net),
                _f(it.net) * sign,
                float(it.vat_rate),
                _f(it.vat) * sign,
                _f(it.total) * sign,
                pay,
                rc.card_type,
                rc.terminal,
                rc.url,
            ]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=r, column=c, value=v)
                cell.border = BORDER
            ws.cell(row=r, column=1).number_format = "DD.MM.YYYY"
            ws.cell(row=r, column=10).number_format = QTY
            for c in (11, 12, 14, 15):
                ws.cell(row=r, column=c).number_format = MONEY
            if rc.url:
                ws.cell(row=r, column=19).hyperlink = rc.url
            r += 1
    if r > 2:
        ws.cell(row=r, column=1, value="JAMI").font = Font(bold=True)
        for c in (12, 14, 15):
            col = get_column_letter(c)
            cell = ws.cell(row=r, column=c, value=f"=SUBTOTAL(9,{col}2:{col}{r - 1})")
            cell.number_format = MONEY
            cell.font = Font(bold=True)
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{r - 1}"
    _monthly_sheets(wb, receipts)
    return wb


def _monthly_sheets(wb: Workbook, receipts: list[Receipt]):
    by_seller: dict[tuple, list] = defaultdict(lambda: [0, Decimal(0), Decimal(0), Decimal(0)])
    by_item: dict[tuple, list] = defaultdict(lambda: [Decimal(0), Decimal(0), Decimal(0), Decimal(0)])
    for rc in receipts:
        m = rc.dt.strftime("%Y-%m")
        sign = -1 if rc.is_refund else 1
        s = by_seller[(m, rc.seller, rc.stir)]
        s[0] += 1
        s[1] += rc.net_total * sign
        s[2] += rc.vat_total * sign
        s[3] += rc.total * sign
        for it in rc.items:
            k = by_item[(m, it.mxik, it.mxik_name or it.name, it.unit)]
            k[0] += it.qty * sign
            k[1] += it.net * sign
            k[2] += it.vat * sign
            k[3] += it.total * sign

    ws = wb.create_sheet("Oylik - sotuvchi")
    _sheet_header(ws, [("Oy", 9), ("Sotuvchi", 32), ("STIR", 11), ("Cheklar soni", 9), ("Summa (QQSsiz)", 15), ("QQS", 13), ("Jami", 15)])
    for r, (k, v) in enumerate(sorted(by_seller.items()), 2):
        for c, val in enumerate([k[0], k[1], k[2], v[0], _f(v[1]), _f(v[2]), _f(v[3])], 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border = BORDER
            if c >= 5:
                cell.number_format = MONEY

    ws = wb.create_sheet("Oylik - mahsulot")
    _sheet_header(
        ws,
        [
            ("Oy", 9),
            ("MXIK", 19),
            ("Mahsulot (MXIK nomi)", 36),
            ("O'lch. bir.", 9),
            ("Soni", 11),
            ("Summa (QQSsiz)", 15),
            ("QQS", 13),
            ("Jami", 15),
        ],
    )
    for r, (k, v) in enumerate(sorted(by_item.items()), 2):
        for c, val in enumerate([k[0], k[1], k[2], k[3], float(v[0]), _f(v[1]), _f(v[2]), _f(v[3])], 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border = BORDER
            if c == 5:
                cell.number_format = QTY
            elif c >= 6:
                cell.number_format = MONEY
