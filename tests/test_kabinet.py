import asyncio
from decimal import Decimal
from pathlib import Path

import pytest

from core.kabinet import Kabinet, KabinetError, split_terminal

MOCK = (Path(__file__).parent / "fixtures" / "kabinet_mock.html").resolve().as_uri()


def test_split_terminal():
    assert split_terminal("lg000000000001") == ("LG", "000000000001")
    with pytest.raises(KabinetError):
        split_terminal("QQ123")


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_fill_search_rrn_submit_verify(tmp_path):
    async def go():
        k = Kabinet(tmp_path / "prof", url=MOCK, headless=True)
        try:
            assert await k.open() == "ready"
            await k.page.evaluate("localStorage.clear()")
            assert await k.read_status("100000000001") is None
            r = await k.fill("LG000000000001", "12345", "100000000001", "000000000777", Decimal("300000"), Decimal("16981.13"))
            assert r.tin == "300000001" and r.vat == Decimal("16981.13") and r.mismatches == [] and r.rrn_filled
            assert await k.page.locator("input[name=rrnCode]").input_value() == "000000000777"
            msg, st = await k.submit("100000000001")
            assert "муваффақиятли" in msg  # muvaffaqiyat xabari xato deb ko'rsatilmasin
            assert st == {"status": "registered", "date": "2026-12-16"}
            assert await k.is_registered("100000000001")
            r2 = await k.fill("LG000000000001", "12345", "100000000001", "", Decimal("300001"), Decimal("16981.13"))
            assert r2.mismatches and not r2.rrn_filled
            with pytest.raises(KabinetError):
                await k.fill("LG000000000001", "99999", "100000000001", "", Decimal(1), Decimal(0))
        finally:
            await k.close()

    run(go())


def test_agent_ops_on_mock_page(tmp_path):
    from core.agent import run_op

    async def go():
        k = Kabinet(tmp_path / "prof", url=MOCK, headless=True)
        try:
            await k.open()
            await k.page.evaluate("localStorage.clear()")
            p = {"terminal": "LG000000000001", "number": "12345", "sign": "100000000001", "rrn": "", "total": "300000", "vat": "16981.13"}
            r = await run_op(k, "send", p)
            assert not r["ok"] and "RRN" in r["message"]  # RRN siz avtomatik yuborilmaydi
            r = await run_op(k, "fill", p)
            assert r["ok"] and "RRN yo'q" in r["message"]
            r = await run_op(k, "send", {**p, "rrn": "000000000777"})
            assert r["ok"] and r["status"]["status"] == "registered", r
            r = await run_op(k, "refresh", p)
            assert r["ok"] and r["status"]["date"] == "2026-12-16"
        finally:
            await k.close()

    run(go())
