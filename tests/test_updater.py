import asyncio
import hashlib

import httpx
import pytest

from core import updater

EXE = b"MZ" + b"\x00" * 5000
GOOD = updater.ASSET_PREFIX + "v1.3.60/QRchek-setup-1.3.60.exe"


def release(url=GOOD, tag="v1.3.60", sha=None, size=None):
    return {
        "tag_name": tag,
        "assets": [
            {"name": "notes.txt", "browser_download_url": updater.ASSET_PREFIX + "v1.3.60/notes.txt"},
            {
                "name": "QRchek-setup-1.3.60.exe",
                "browser_download_url": url,
                "size": len(EXE) if size is None else size,
                "digest": "sha256:" + (sha or hashlib.sha256(EXE).hexdigest()),
            },
        ],
    }


def factory(rel, body=EXE, status=200):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.github.com":
            return httpx.Response(status, json=rel)
        return httpx.Response(200, content=body)

    return lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def reset():
    updater.STATE.update(checked=0.0, latest="", url="", size=0, sha256="", error="", installing=False)


def test_version_compare():
    assert updater.vtuple("v1.3.60") == (1, 3, 60) and updater.vtuple("1.3") == (1, 3, 0)
    assert updater.vtuple("1.3.100") > updater.vtuple("1.3.99") > updater.vtuple("1.2.500")


def test_check_and_download(tmp_path):
    f = factory(release())
    asyncio.run(updater.check(force=True, client_factory=f))
    assert updater.STATE["latest"] == "1.3.60"
    assert updater.available("1.3.59") and not updater.available("1.3.60") and not updater.available("1.4.0")
    path = asyncio.run(updater.download(tmp_path, client_factory=f))
    assert path.name == "QRchek-setup-1.3.60.exe" and path.read_bytes() == EXE


def test_foreign_url_is_ignored():
    asyncio.run(updater.check(force=True, client_factory=factory(release(url="https://evil.example/QRchek-setup-9.9.9.exe"))))
    assert not updater.available("1.0.0")


def test_no_release_yet_and_no_internet():
    asyncio.run(updater.check(force=True, client_factory=factory({"message": "Not Found"}, status=404)))
    assert not updater.available("1.0.0") and updater.STATE["error"] == ""

    def boom():
        raise httpx.ConnectError("internet yo'q")

    asyncio.run(updater.check(force=True, client_factory=boom))
    assert not updater.available("1.0.0") and updater.STATE["error"]


@pytest.mark.parametrize("body,kw", [(EXE[:-10], {}), (b"PK" + EXE[2:], {}), (EXE, {"sha": "0" * 64})])
def test_broken_download_is_rejected(tmp_path, body, kw):
    f = factory(release(**kw), body=body)
    asyncio.run(updater.check(force=True, client_factory=f))
    with pytest.raises(ValueError):
        asyncio.run(updater.download(tmp_path, client_factory=f))
    assert not list(tmp_path.glob("*.exe"))


def test_api_hidden_unless_installed_windows_app(client, monkeypatch):
    assert client.get("/api/update").json() == {"current": client.get("/health").json()["version"], "available": False}
    assert client.post("/api/update/install").status_code == 400

    async def fake_check(force=False, client_factory=None):
        updater.STATE.update(latest="99.0.0", url=GOOD)
        return updater.STATE

    started = []
    monkeypatch.setattr(updater, "can_install", lambda: True)
    monkeypatch.setattr(updater, "check", fake_check)

    async def fake_download(dest, client_factory=None):
        return dest / "x.exe"

    monkeypatch.setattr(updater, "download", fake_download)
    monkeypatch.setattr(updater, "run_installer", lambda p: started.append(p))
    u = client.get("/api/update").json()
    assert u["available"] and u["latest"] == "99.0.0"
    assert client.post("/api/update/install").json()["ok"]
    for _ in range(20):
        if started:
            break
        client.get("/health")
    assert started and started[0].name == "x.exe"
