from decimal import Decimal
from pathlib import Path

import pytest

from core.faktura import ids_from_pdf_text, ids_from_qr, parse_didox_xls

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return parse_didox_xls((FIX / name).read_bytes())


def test_oddiy():
    f = load("faktura_oddiy.xls")
    assert f.kind == "oddiy" and f.number == "16" and str(f.date) == "2026-12-15"
    assert f.contract_no == "2" and str(f.contract_date) == "2026-03-16"
    assert f.seller == '"TEST ZAVOD" MCHJ' and f.seller_inn == "300000022" and f.buyer_inn == "300000099"
    it = f.items[0]
    assert it.mxik == "08480001003000000" and it.unit == "шт." and it.qty == 39
    assert (it.cost, it.vat_rate, it.vat, it.total) == (Decimal("7020000.00"), 12, Decimal("842400.00"), Decimal("7862400.00"))


def test_farm_series_and_markup():
    f = load("faktura_farm.xls")
    assert f.kind == "farm"
    it = f.items[0]
    assert it.name == "Мельдоний / Meldonium"  # «сер.…» nomdan olib tashlanadi
    assert it.series == "002260401-01" and it.dispensing == "Без рецепта"
    assert it.base_price == Decimal("903851.19") and it.markup == 15
    assert it.unit == "килограмм" and it.qty == 300 and it.total == Decimal("349248100.32")


def test_aksiz():
    f = load("faktura_aksiz.xls")
    assert f.kind == "aksiz"
    it = f.items[0]
    assert it.excise_rate == "15000" and it.excise == Decimal("15000000.00")
    assert it.cost == Decimal("32562580.36")  # aksiz bilan, QQSsiz
    assert it.vat == Decimal("3907509.64") and f.total == Decimal("36470090.00")


def test_qr_and_pdf_ids():
    rid, inn = ids_from_qr("https://my3.soliq.uz/roaming-viewer/ru/document?id=6b213bd4a8679b6f3b8df484&filetype=1&tinOrPinfl=300000022")
    assert (rid, inn) == ("6b213bd4a8679b6f3b8df484", "300000022")
    with pytest.raises(ValueError):
        ids_from_qr("https://ofd.soliq.uz/check?t=1")
    txt = "ID документа (Didox.uz): a365196ef88811f191ddfa163ea3fd69\nID документа (Rouming.uz): 6b213bd4a8679b6f3b8df484"
    assert ids_from_pdf_text(txt) == ("a365196ef88811f191ddfa163ea3fd69", "6b213bd4a8679b6f3b8df484")


def test_not_a_faktura():
    with pytest.raises(ValueError):
        parse_didox_xls(b"<html><body>salom</body></html>")


QR = "https://my3.soliq.uz/roaming-viewer/ru/document?id=6b213bd4a8679b6f3b8df484&filetype=1&tinOrPinfl=300000022"


def up(c, *names):
    files = [("files", (n, (FIX / n).read_bytes())) for n in names]
    return c.post("/api/fakturas", files=files).json()["results"]


def test_api_upload_list_kirim_and_qr_check(client):
    res = up(client, "faktura_oddiy.xls", "faktura_farm.xls", "faktura_aksiz.xls")
    assert all(r["ok"] for r in res)
    # takror
    again = up(client, "faktura_oddiy.xls")[0]
    assert again["duplicate"] and not again["ok"]

    data = client.get("/api/fakturas").json()
    assert data["summary"]["count"] == 3 and data["summary"]["excise"] == 15000000.0
    assert {f["kind"] for f in data["fakturas"]} == {"oddiy", "farm", "aksiz"}

    # PDF yo'q — QR bo'yicha topilmaydi, lekin shu sotuvchining fakturasi nomzod sifatida ko'rsatiladi
    r = client.post("/api/fakturas/check", json={"text": QR}).json()
    assert not r["found"] and len(r["candidates"]) == 1

    # PDF yuklangach — bog'lanadi
    p = up(client, "faktura_oddiy.pdf")[0]
    assert p["ok"] and p["row"]["roaming_id"] == "6b213bd4a8679b6f3b8df484"
    r = client.post("/api/scan", json={"text": QR}).json()["faktura_check"]
    assert r["found"] and not r["kirim"] and "kirim qilinmagan" in r["message"]

    fid = p["row"]["id"]
    assert client.post(f"/api/fakturas/{fid}/kirim", json={"done": True}).json()["kirim"]
    r = client.post("/api/fakturas/check", json={"text": QR}).json()
    assert r["kirim"] and "kirim qilingan" in r["message"]

    # 1C uchun — asl fayl o'zgarishsiz
    x = client.get(f"/export/faktura/{fid}")
    assert x.status_code == 200 and x.content == (FIX / "faktura_oddiy.xls").read_bytes()
    z = client.get("/export/fakturas", params={"ids": ",".join(str(f["id"]) for f in data["fakturas"])})
    assert z.status_code == 200 and z.content[:2] == b"PK"

    d = client.get(f"/api/fakturas/{fid}").json()
    assert d["data"]["items"][0]["mxik"] == "08480001003000000"


def test_pdf_first_then_xls_links(client):
    assert up(client, "faktura_oddiy.pdf")[0]["ok"]
    row = up(client, "faktura_oddiy.xls")[0]["row"]
    assert row["roaming_id"] == "6b213bd4a8679b6f3b8df484"


def test_buyer_inn_warning_and_bad_file(client):
    client.put("/api/settings", json={"company": {"name": "X", "inn": "300000099"}})
    assert up(client, "faktura_farm.xls")[0]["row"]["warnings"] == []
    client.put("/api/settings", json={"company": {"name": "X", "inn": "111111111"}})
    assert client.get("/api/fakturas").json()["fakturas"][0]["warnings"]
    bad = client.post("/api/fakturas", files=[("files", ("x.xls", b"<html></html>"))]).json()["results"][0]
    assert not bad["ok"]


def test_server_user_sees_only_own_fakturas(server):
    from tests.test_server import login

    _, m = server
    admin = login(m, "admin", "admin-parol-123")
    admin.post("/api/users", json={"username": "ali", "full_name": "Ali", "password": "ali-parol-1", "role": "user"})
    admin.post("/api/fakturas", files=[("files", ("a.xls", (FIX / "faktura_aksiz.xls").read_bytes()))])
    ali = login(m, "ali", "ali-parol-1")
    assert ali.get("/api/fakturas").json()["summary"]["count"] == 0
    fid = admin.get("/api/fakturas").json()["fakturas"][0]["id"]
    assert ali.get(f"/api/fakturas/{fid}").status_code == 404
    assert ali.get(f"/export/faktura/{fid}").status_code == 404


def test_migration_carries_fakturas(tmp_path):
    from core.fstore import FakturaStore
    from core.store import Store

    a = Store(tmp_path / "a.db")
    fa = FakturaStore(a)
    fid, _ = fa.add_xls((FIX / "faktura_farm.xls").read_bytes(), "farm.xls", (None, ""))
    fa.set_kirim(fid, True, "Ali")
    b = Store(tmp_path / "b.db")
    assert b.import_all(a.export_all(), (7, "Server"))["fakturas"] == 1
    assert b.import_all(a.export_all(), (7, "Server"))["fakturas"] == 0  # takror yo'q
    row = FakturaStore(b).list()[0]
    assert row["kirim"] and row["created_by"] == 7
    assert FakturaStore(b).xls(row["id"])[0] == (FIX / "faktura_farm.xls").read_bytes()
