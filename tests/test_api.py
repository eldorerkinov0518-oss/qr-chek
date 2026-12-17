import json
from pathlib import Path

URL = "https://ofd.soliq.uz/check?t=LG000000000001&r=12345&c=20261212191946&s=100000000001"
FIX = Path(__file__).parent / "fixtures"


def test_scan_duplicate_and_detail(client):
    r = client.post("/api/scan", json={"text": URL}).json()
    assert r["ok"] and r["row"]["seller"] == 'ООО "TEST AZS"'
    assert r["row"]["items"][0]["unit"] == "литр"  # benzin: тонна -> литр (sozlama)
    d = client.post("/api/scan", json={"text": URL})
    assert d.status_code == 409 and "avval" in d.json()["message"]
    lst = client.get("/api/receipts?month=2026-12").json()
    assert lst["summary"]["count"] == 1 and lst["summary"]["vat"] == 16981.13


def test_manual_with_zero_seconds_is_same_receipt(client):
    r = client.post(
        "/api/manual", json={"terminal": "LG000000000001", "number": "12345", "date": "12.12.2026", "time": "19:19", "sign": "100000000001"}
    ).json()
    assert r["ok"]
    assert client.post("/api/scan", json={"text": URL}).status_code == 409


def test_scan_rejects_foreign_link(client):
    r = client.post("/api/scan", json={"text": "https://example.com/x"})
    assert r.status_code == 400


def test_rrn_validation(client):
    rid = client.post("/api/scan", json={"text": URL}).json()["row"]["id"]
    assert client.post(f"/api/receipts/{rid}/rrn", json={"rrn": "123"}).status_code == 400
    assert client.post(f"/api/receipts/{rid}/rrn", json={"rrn": "000000000777"}).json()["rrn"] == "000000000777"


def test_images_ocr_fiscal_then_bank_slip_rrn(client, monkeypatch):
    """QR o'qilmagan rasm: OCR raqamlardan chek olinadi; bank chekidan RRN o'zi biriktiriladi."""
    import core.ocr
    import core.qrimage

    lines = {
        b"FISKAL": json.loads((FIX / "ocr_fiskal.json").read_text(encoding="utf-8")),
        b"BANK": json.loads((FIX / "ocr_bank.json").read_text(encoding="utf-8")),
    }
    monkeypatch.setattr(core.qrimage, "decode_image_bytes", lambda data: [])
    monkeypatch.setattr(core.ocr, "ocr_lines", lambda data: lines[data])
    res = client.post("/api/image", files=[("files", ("bank.png", b"BANK", "image/png"))]).json()["results"]
    assert any(x.get("slip") for x in res)  # fiskal chek hali yo'q — bank cheki kutib turadi
    res = client.post("/api/image", files=[("files", ("fiskal.png", b"FISKAL", "image/png"))]).json()["results"]
    assert any(x.get("ok") and x.get("ocr") for x in res), res
    row = client.get("/api/receipts").json()["receipts"][0]
    assert row["rrn"] == "000000000777"


def test_exports(client):
    client.post("/api/scan", json={"text": URL})
    x = client.get("/export/reestr.xlsx?month=2026-12")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    one = client.get("/export/1c?month=2026-12")
    assert "12345" in one.headers["content-disposition"] and "литр" in one.content.decode()
    rep = client.get("/api/report?month=2026-12").json()
    assert rep["sellers"][0]["vat"] == 16981.13


def test_settings_hide_token(client):
    client.put("/api/settings", json={"tg_token": "123:abc"})
    st = client.get("/api/settings").json()
    assert st["tg_token"] == "" and st["tg_token_set"]
    client.put("/api/settings", json={"tg_token": ""})  # bo'sh — eskisi qoladi
    assert client.get("/api/settings").json()["tg_token_set"]


def test_lan_access_needs_toggle_and_pin(client):
    from fastapi.testclient import TestClient

    from app.main import app

    phone = TestClient(app, client=("192.168.1.50", 5000))
    assert phone.get("/api/receipts").status_code == 403
    client.put("/api/settings", json={"lan_enabled": True, "lan_pin": "4827"})
    assert phone.get("/api/receipts").status_code == 401
    assert phone.get("/api/receipts", auth=("telefon", "4827")).status_code == 200
    assert phone.get("/api/receipts", auth=("telefon", "0000")).status_code == 401


def test_approving_telegram_user_notifies_them(client, monkeypatch):
    import app.main as m

    sent = []

    async def fake_notify(ids, text):
        sent.append((ids, text))

    monkeypatch.setattr(m.bot, "notify", fake_notify)
    monkeypatch.delenv("QRCHEK_NO_BOT")
    client.put("/api/settings", json={"tg_allowed": ["111"]})
    client.put("/api/settings", json={"tg_allowed": ["111", "222"]})
    client.put("/api/settings", json={"tg_allowed": ["111", "222"]})  # o'zgarmadi — xabar yo'q
    client.get("/health")
    assert [ids for ids, _ in sent] == [["111"], ["222"]]
    assert "ruxsat berildi" in sent[0][1]
