import asyncio
from pathlib import Path

from core.fetcher import SoliqFetcher
from core.receipt import from_page

PAGE = (Path(__file__).parent / "fixtures" / "ofd_check.html").resolve().as_uri()


def test_extract_from_rendered_page_waits_for_data():
    async def go():
        f = SoliqFetcher(timeout_s=10)
        try:
            return await f.fetch_raw(PAGE)
        finally:
            await f.close()

    raw = asyncio.new_event_loop().run_until_complete(go())
    assert raw["ok"], raw
    rc = from_page({**raw, "url": "https://ofd.soliq.uz/check?t=LG000000000001&r=12345&c=20261212191946&s=100000000001"})
    assert rc.seller == 'ООО "TEST AZS"' and rc.items[0].mxik == "02710001007000000"
    assert rc.vat_total == 16981.13 or float(rc.vat_total) == 16981.13
