"""my.soliq.uz ishlari navbati va ularni bajaruvchi «agent».

Ish turlari (jobs.kind):
  fill    — formani to'ldirish (RRN bilan); «Юбориш» ni foydalanuvchi o'zi bosadi
  send    — to'ldirish, summa/QQS mosligini tekshirish, «Юбориш», holatni ro'yxatdan olish
  refresh — faqat holatni ro'yxatdan o'qish

Desktop (alohida): ishlar shu kompyuterdagi bazada navbatga qo'yiladi va shu yerda bajariladi.
Server: ishlar serverda navbatga qo'yiladi; ЭЦП kaliti turgan kompyuterdagi dastur (agent)
ularni API orqali olib, o'zida bajaradi va natijani serverga qaytaradi.
"""

from __future__ import annotations

import asyncio
import logging
import time
from decimal import Decimal

log = logging.getLogger("qrchek.agent")

# Kompyuter agentining holati (desktop sozlamalarida ko'rinadi)
AGENT: dict = {
    "agent": False,
    "connected": False,
    "server": "",
    "last_ok": 0.0,
    "last_error": "",
    "done": 0,
    "unsynced": 0,
    "synced_at": 0.0,
}
SYNC_EVERY = 20  # soniya: server ishlamagan vaqtda ichki bazaga kiritilganlarni serverga o'tkazish


async def sync_to_server(store, cli, url: str) -> int:
    """Ichki bazadagi serverga o'tmagan cheklar/fakturalarni yuboradi (server takrorlarni o'zi tashlab yuboradi)."""
    sent = 0
    for _ in range(20):  # bir martada ko'pi bilan 20 × 300 yozuv
        data = store.export_unsynced()
        if not (data["receipts"] or data["fakturas"]):
            break
        r = await cli.post(f"{url}/api/agent/import", json=data)
        r.raise_for_status()
        store.mark_synced(data)
        sent += len(data["receipts"]) + len(data["fakturas"])
    AGENT.update(unsynced=store.unsynced_count(), synced_at=time.time())
    return sent


def payload_for(store, job: dict) -> dict | None:
    """Agentga kerakli ma'lumot (chekning o'zi emas — faqat formaga kerakli raqamlar)."""
    row = store.get_row(job["receipt_id"])
    rc = store.receipt(row) if row else None
    if not rc:
        return None
    return {
        "terminal": rc.terminal,
        "number": rc.number,
        "sign": rc.sign,
        "rrn": row["rrn"],
        "total": str(rc.total),
        "vat": str(rc.vat_total),
        "seller": rc.seller,
    }


async def run_op(kabinet, kind: str, p: dict) -> dict:
    """Bitta ishni bajaradi. Natija: {ok, message, status?: {status, date}, fill?: {...}}."""
    from .kabinet import KabinetError

    try:
        await kabinet.open()
        st = await kabinet.read_status(p["sign"])
        if kind == "refresh":
            if not st:
                return {"ok": False, "message": "Hali ro'yxatda ko'rinmayapti"}
            msg = "Soliqda ro'yxatga olingan" if st["status"] == "registered" else "Soliqda o'chirilgan"
            return {"ok": st["status"] == "registered", "message": msg, "status": st}
        if st and st["status"] == "registered":
            return {"ok": True, "message": "Bu chek my.soliq.uz da allaqachon ro'yxatga olingan", "status": st}
        if kind == "send" and not p.get("rrn"):
            return {"ok": False, "message": "RRN yo'q — bank cheki rasmini yuklang yoki RRN ni yozing"}
        f = await kabinet.fill(p["terminal"], p["number"], p["sign"], p.get("rrn", ""), Decimal(p["total"]), Decimal(p["vat"]))
        if kind == "fill":
            msg = "Forma to'ldirildi. Ochilgan oynada tekshirib «Юбориш» ni bosing, keyin «Holatini tekshirish» ni bosing."
            if not f.rrn_filled:
                msg = "Forma to'ldirildi, lekin RRN yo'q — oynada RRN ni yozing yoki bank cheki rasmini yuklang. " + msg
            if f.mismatches:
                msg = "Diqqat: " + "; ".join(f.mismatches) + ". " + msg
            return {"ok": True, "message": msg, "fill": f.as_dict()}
        if f.mismatches:
            return {"ok": False, "message": "Yuborilmadi: " + "; ".join(f.mismatches)}
        _m, st = await kabinet.submit(p["sign"])
        return {"ok": True, "message": "Yuborildi — soliqda ro'yxatga olindi", "status": st}
    except KabinetError as e:
        return {"ok": False, "message": str(e)}
    except Exception as e:  # brauzer yopilgan va h.k. — ish xato bilan tugaydi, navbat to'xtamaydi
        log.exception("agent ishi")
        return {"ok": False, "message": f"Xato: {e}"}


def apply_result(store, job: dict, res: dict):
    st = res.get("status")
    if st and st.get("status") in ("registered", "deleted"):
        store.mark_soliq_sent(job["receipt_id"], st["status"], st.get("date", ""))
    store.finish_job(job["id"], bool(res.get("ok")), res.get("message", ""))


async def agent_loop(store, kabinet):
    """Desktop: server ulangan bo'lsa — server navbatidan, aks holda o'z navbatidan ishlaydi."""
    import httpx

    while True:
        try:
            # Ichki bazadagi navbat har doim shu yerda bajariladi (server ishlamay, ichki bazada ishlanganda ham)
            job = store.claim_job()
            if job:
                p = payload_for(store, job)
                if not p:
                    store.finish_job(job["id"], False, "Chek topilmadi")
                    continue
                async with kabinet.lock:
                    res = await run_op(kabinet, job["kind"], p)
                apply_result(store, job, res)
                continue
            st = store.settings()
            url = (st.get("server_url") or "").rstrip("/")
            token = st.get("server_agent_token") or ""
            if url and token:
                AGENT.update(server=url, agent=True)
                async with httpx.AsyncClient(timeout=30, headers={"Authorization": f"Bearer {token}"}) as cli:
                    r = await cli.get(f"{url}/api/agent/next")
                    if r.status_code == 401:
                        AGENT.update(connected=False, last_error="Agent tokeni noto'g'ri yoki bekor qilingan")
                        await asyncio.sleep(30)
                        continue
                    r.raise_for_status()
                    AGENT.update(connected=True, last_ok=time.time(), last_error="")
                    if time.time() - AGENT["synced_at"] > SYNC_EVERY:
                        n = await sync_to_server(store, cli, url)
                        if n:
                            log.info("serverga o'tkazildi: %s ta", n)
                    job = r.json().get("job")
                    if job:
                        async with kabinet.lock:
                            res = await run_op(kabinet, job["kind"], job["payload"])
                        await cli.post(f"{url}/api/agent/done/{job['id']}", json=res)
                        AGENT["done"] += 1
                        continue  # navbatda yana bo'lishi mumkin
            elif url:
                # Agent tokenisiz ulangan kompyuter (oddiy xodim): faqat server ishlayotganini kuzatamiz
                AGENT.update(server=url, agent=False)
                if time.time() - AGENT["last_ok"] > 15:
                    async with httpx.AsyncClient(timeout=10) as cli:
                        r = await cli.get(f"{url}/health")
                        r.raise_for_status()
                    AGENT.update(connected=True, last_ok=time.time(), last_error="", unsynced=store.unsynced_count())
            else:
                AGENT.update(connected=False, server="")
        except asyncio.CancelledError:
            raise
        except (httpx.TransportError, httpx.HTTPStatusError):
            AGENT.update(connected=False, last_error="Server javob bermayapti — ichki bazada ishlanmoqda")
            try:
                AGENT["unsynced"] = store.unsynced_count()
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(5)
            continue
        except Exception as e:
            AGENT.update(connected=False, last_error=str(e)[:200])
            try:
                AGENT["unsynced"] = store.unsynced_count()
            except Exception:  # noqa: BLE001
                pass
        await asyncio.sleep(2)
