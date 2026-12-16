import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIX = Path(__file__).parent / "fixtures"


class FakeFetcher:
    """Soliq sahifasi o'rniga: faqat 12345-chekni «topadi»."""

    def __init__(self):
        self.calls = []

    async def fetch(self, qr):
        from core.fetcher import FetchError
        from core.receipt import from_page

        self.calls.append(qr)
        if qr.number != "12345" or qr.terminal != "LG000000000001":
            raise FetchError("Soliq sahifasida chek topilmadi. QR yoki kiritilgan raqamlarni tekshiring.")
        raw = json.loads((FIX / "chek_benzin.json").read_text(encoding="utf-8"))
        raw["url"] = qr.url
        return from_page(raw), raw

    async def close(self):
        pass


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QRCHEK_DATA", str(tmp_path))
    monkeypatch.setenv("QRCHEK_NO_BOT", "1")
    from fastapi.testclient import TestClient

    from app.main import app

    app.state.fetcher = FakeFetcher()
    with TestClient(app) as c:
        yield c
