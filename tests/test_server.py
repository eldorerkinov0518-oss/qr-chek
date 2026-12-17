from fastapi.testclient import TestClient

URL = "https://ofd.soliq.uz/check?t=LG000000000001&r=12345&c=20261212191946&s=100000000001"


def login(m, username, password):
    c = TestClient(m.app)
    r = c.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_login_required_and_bootstrap_admin(server):
    c, m = server
    assert c.get("/api/receipts").status_code == 401
    assert c.get("/api/me").status_code == 401
    assert c.post("/api/login", json={"username": "admin", "password": "notogri"}).status_code == 401
    admin = login(m, "admin", "admin-parol-123")
    assert admin.get("/api/me").json()["me"]["role"] == "admin"
    assert admin.get("/api/receipts").status_code == 200


def test_users_see_own_receipts_unless_allowed(server):
    c, m = server
    admin = login(m, "admin", "admin-parol-123")
    for u in ({"username": "ali", "password": "ali-parol-1"}, {"username": "vali", "password": "vali-parol-1"},
              {"username": "buxgalter", "password": "bux-parol-1", "can_view_all": True, "can_send_soliq": True}):  # fmt: skip
        assert admin.post("/api/users", json=u).status_code == 200
    ali, vali, bux = login(m, "ali", "ali-parol-1"), login(m, "vali", "vali-parol-1"), login(m, "buxgalter", "bux-parol-1")
    rid = ali.post("/api/scan", json={"text": URL}).json()["row"]["id"]
    assert ali.get("/api/receipts").json()["summary"]["count"] == 1
    assert vali.get("/api/receipts").json()["summary"]["count"] == 0
    assert vali.get(f"/api/receipts/{rid}").status_code == 404
    rows = bux.get("/api/receipts").json()["receipts"]
    assert rows[0]["created_by_name"] == "ali"  # kim kiritgani ko'rinadi
    assert admin.get(f"/api/receipts/{rid}").status_code == 200
    # ali my.soliq.uz ga yubora olmaydi, sozlamani o'zgartira olmaydi
    assert ali.post(f"/api/kabinet/fill/{rid}").status_code == 403
    assert ali.put("/api/settings", json={"fuel_liter": False}).status_code == 403


def test_soliq_job_goes_through_computer_agent(server):
    c, m = server
    admin = login(m, "admin", "admin-parol-123")
    rid = admin.post("/api/scan", json={"text": URL}).json()["row"]["id"]
    admin.post(f"/api/receipts/{rid}/rrn", json={"rrn": "000000000777"})
    items = admin.post("/api/kabinet/send", json={"ids": [rid], "confirm": True}).json()["items"]
    job_id = items[0]["job"]
    assert admin.get("/api/kabinet/state").json()["agent_online"] is False
    token = admin.post("/api/agent-token").json()["token"]
    agent = TestClient(m.app, headers={"Authorization": f"Bearer {token}"})
    assert TestClient(m.app, headers={"Authorization": "Bearer xato"}).get("/api/agent/next").status_code == 401
    job = agent.get("/api/agent/next").json()["job"]
    assert job["id"] == job_id and job["kind"] == "send"
    assert job["payload"]["sign"] == "100000000001" and job["payload"]["rrn"] == "000000000777"
    assert agent.get("/api/agent/next").json()["job"] is None  # bitta ish ikki marta berilmaydi
    agent.post(
        f"/api/agent/done/{job_id}", json={"ok": True, "message": "Yuborildi", "status": {"status": "registered", "date": "2026-12-17"}}
    )
    assert admin.get(f"/api/jobs?ids={job_id}").json()["jobs"][0]["status"] == "done"
    row = admin.get(f"/api/receipts/{rid}").json()
    assert row["soliq_status"] == "registered" and row["soliq_date"] == "2026-12-17"
    assert admin.get("/api/kabinet/state").json()["agent_online"] is True


def test_import_from_computer_without_duplicates(server, tmp_path):
    c, m = server
    from core.receipt import parse_qr
    from core.store import Store
    from tests.conftest import FakeFetcher

    local = Store(tmp_path / "local" / "cheklar.db")
    import asyncio

    qr = parse_qr(URL)
    rc, raw = asyncio.run(FakeFetcher().fetch(qr))
    rid = local.save_ok(qr, rc, raw)
    local.set_rrn(rid, "000000000777")
    local.mark_soliq_sent(rid, "registered", "2026-12-16")
    admin = login(m, "admin", "admin-parol-123")
    token = admin.post("/api/agent-token").json()["token"]
    agent = TestClient(m.app, headers={"Authorization": f"Bearer {token}"})
    assert agent.post("/api/agent/import", json=local.export_all()).json() == {"added": 1, "updated": 0, "fakturas": 0}
    assert agent.post("/api/agent/import", json=local.export_all()).json() == {"added": 0, "updated": 0, "fakturas": 0}
    row = admin.get("/api/receipts").json()["receipts"][0]
    assert row["rrn"] == "000000000777" and row["soliq_status"] == "registered"
    assert admin.post("/api/scan", json={"text": URL}).status_code == 409


def test_offline_local_db_syncs_when_server_returns(server, tmp_path):
    """Server ishlamaganda ichki bazaga kiritilganlar server tiklanganda o'zi o'tadi; keyingi o'zgarish ham."""
    import asyncio

    import httpx

    from core.agent import AGENT, sync_to_server
    from core.fstore import FakturaStore
    from core.receipt import parse_qr
    from core.store import Store
    from tests.conftest import FIX, FakeFetcher

    c, m = server
    local = Store(tmp_path / "local" / "cheklar.db")
    qr = parse_qr(URL)
    rc, raw = asyncio.run(FakeFetcher().fetch(qr))
    rid = local.save_ok(qr, rc, raw, (None, "Telegram: Ali"))
    FakturaStore(local).add_xls((FIX / "faktura_oddiy.xls").read_bytes(), "f.xls", (None, ""))
    assert local.unsynced_count() == 2

    admin = login(m, "admin", "admin-parol-123")
    token = admin.post("/api/agent-token").json()["token"]

    async def run():
        tr = httpx.ASGITransport(app=m.app)
        async with httpx.AsyncClient(transport=tr, base_url="http://srv", headers={"Authorization": f"Bearer {token}"}) as cli:
            return await sync_to_server(local, cli, "http://srv")

    assert asyncio.run(run()) == 2
    assert local.unsynced_count() == 0 and AGENT["unsynced"] == 0
    row = admin.get("/api/receipts").json()["receipts"][0]
    assert row["created_by_name"] == "Telegram: Ali" and not row["rrn"]
    assert admin.get("/api/fakturas").json()["summary"]["count"] == 1

    # oflayn paytida RRN qo'shildi — keyingi sinxronda serverga ham o'tadi
    local.set_rrn(rid, "000000000777")
    assert local.unsynced_count() == 1
    assert asyncio.run(run()) == 1
    assert admin.get("/api/receipts").json()["receipts"][0]["rrn"] == "000000000777"
    assert asyncio.run(run()) == 0


def test_local_soliq_queue_runs_while_server_is_down(tmp_path, monkeypatch):
    """Server sozlangan, lekin javob bermayapti — ichki bazadagi my.soliq.uz navbati baribir bajariladi."""
    import asyncio

    import httpx

    from core import agent
    from core.receipt import parse_qr
    from core.store import Store
    from tests.conftest import FakeFetcher

    local = Store(tmp_path / "cheklar.db")
    local.save_settings({"server_url": "http://srv.test", "server_agent_token": "agt_x"})
    qr = parse_qr(URL)
    rc, raw = asyncio.run(FakeFetcher().fetch(qr))
    rid = local.save_ok(qr, rc, raw)
    local.set_rrn(rid, "000000000777")
    jid = local.enqueue(rid, "refresh", None)

    async def fake_op(kabinet, kind, payload):
        return {"ok": True, "message": "Soliqda ro'yxatga olingan", "status": {"status": "registered", "date": "2026-12-17"}}

    async def down(self, *a, **k):
        raise httpx.ConnectError("server yo'q")

    monkeypatch.setattr(agent, "run_op", fake_op)
    monkeypatch.setattr(httpx.AsyncClient, "get", down)

    class K:
        lock = asyncio.Lock()

    async def run():
        t = asyncio.create_task(agent.agent_loop(local, K()))
        await asyncio.sleep(0.5)
        t.cancel()

    asyncio.run(run())
    assert local.get_job(jid)["status"] == "done"
    assert local.get_row(rid)["soliq_status"] == "registered"
    assert agent.AGENT["connected"] is False and "javob bermayapti" in agent.AGENT["last_error"]


def test_internal_server_first_admin_only_locally(tmp_path, monkeypatch):
    """Ichki (Windows) server: birinchi administrator faqat server kompyuterining o'zidan va faqat bir marta yaratiladi."""
    import importlib

    monkeypatch.setenv("QRCHEK_DATA", str(tmp_path))
    monkeypatch.setenv("QRCHEK_NO_BOT", "1")
    monkeypatch.setenv("QRCHEK_MODE", "server")
    monkeypatch.delenv("QRCHEK_ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("QRCHEK_LOCAL_SETUP", "1")
    import app.main
    import app.server

    importlib.reload(app.server)
    m = importlib.reload(app.main)
    body = {"username": "eldor", "full_name": "Eldor", "password": "juda-maxfiy-1"}
    try:
        with TestClient(m.app) as c:
            assert c.get("/health").json()["mode"] == "server"
            assert c.get("/api/me").json()["setup"] is True
            # tarmoqdagi boshqa kompyuterdan — yo'q
            remote = TestClient(m.app, client=("192.168.1.50", 5000))
            assert remote.get("/api/me").json()["setup"] is False
            assert remote.post("/api/setup-admin", json=body).status_code == 403
            assert c.post("/api/setup-admin", json={**body, "password": "qisqa"}).status_code == 400
            assert c.post("/api/setup-admin", json=body).json()["me"]["role"] == "admin"
            assert c.get("/api/receipts").status_code == 200  # sessiya ochildi
            assert c.post("/api/setup-admin", json=body).status_code == 403  # ikkinchi marta emas
            assert c.get("/api/settings").json()["lan_urls"]
        # belgi (QRCHEK_LOCAL_SETUP) bo'lmasa — umuman yo'q (internetdagi serverda)
        monkeypatch.delenv("QRCHEK_LOCAL_SETUP")
        monkeypatch.setenv("QRCHEK_DATA", str(tmp_path / "b"))
        with TestClient(m.app) as c:
            assert c.get("/api/me").json()["setup"] is False
            assert c.post("/api/setup-admin", json=body).status_code == 403
    finally:
        monkeypatch.setenv("QRCHEK_MODE", "desktop")
        importlib.reload(app.main)


def test_server_url_scheme_guess():
    from app.desktop_api import _clean_url

    assert _clean_url("bmfs:8765") == "http://bmfs:8765"
    assert _clean_url("192.168.1.10:8765/") == "http://192.168.1.10:8765"
    assert _clean_url("chek.95-182-118-199.sslip.io") == "https://chek.95-182-118-199.sslip.io"
    assert _clean_url("http://srv:8765") == "http://srv:8765"


def test_desktop_connects_to_server_without_token(client, monkeypatch, tmp_path):
    """Oddiy xodimning dasturi: faqat server manzili bilan ulanadi (agent tokenisiz) — my.soliq.uz agenti bo'lmaydi."""
    import httpx

    calls = []

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, headers=None):
            calls.append(url)
            req = httpx.Request("GET", url)
            if url.endswith("/health"):
                mode = "server" if "chek" in url else "desktop"
                return httpx.Response(200, json={"ok": True, "mode": mode}, request=req)
            return httpx.Response(401, json={}, request=req)

    monkeypatch.setattr("app.desktop_api.httpx.AsyncClient", FakeClient)
    r = client.post("/api/server/connect", json={"url": "chek.95-182-118-199.sslip.io"})
    assert r.status_code == 200 and r.json() == {"ok": True, "server_url": "https://chek.95-182-118-199.sslip.io", "agent": False}
    st = client.get("/api/settings").json()
    assert st["server_url"] == "https://chek.95-182-118-199.sslip.io" and not st["server_agent_token_set"]
    # noto'g'ri token — rad etiladi
    assert client.post("/api/server/connect", json={"url": "https://chek.x.io", "token": "agt_bad"}).status_code == 400
    # QR chek serveri bo'lmagan manzil (masalan oddiy dastur) — rad etiladi
    assert client.post("/api/server/connect", json={"url": "http://192.168.152.0:8765"}).status_code == 400
