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
