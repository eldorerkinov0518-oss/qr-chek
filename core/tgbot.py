"""Telegram bot: telefonda QR havolasi yoki chek rasmi botga yuboriladi, dastur o'zi olib ketadi.

Dastur botni «long polling» bilan tinglaydi — kompyuterga tashqaridan ulanish kerak emas,
faqat internet. Botga faqat ruxsat berilgan Telegram foydalanuvchilari yoza oladi.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable

import httpx

log = logging.getLogger("qrchek.bot")
URL_RE = re.compile(r"https?://\S*soliq\.uz/(?:check\?|roaming-viewer/)\S+", re.I)
DOC_RE = re.compile(r"\.(xls|pdf)$", re.I)  # Didox hisob-fakturasi fayllari
MAX_DOC = 5 * 1024 * 1024

HELP = (
    "Salom! Men chek qabul qiluvchi botman.\n\n"
    "• Telefon kamerasi bilan chekdagi QR ni o'qing → chiqqan havolani shu yerga yuboring (Ulashish → Telegram).\n"
    "• Yoki chekning rasmini yuboring — QR bo'lmasa ham raqamlarini o'qiyman.\n"
    "• Bank terminali chekining (Uzcard/Humo) rasmini ham yuboring — RRN ni olaman.\n\n"
    "• Didox hisob-fakturasining .xls faylini yuboring — kirimga qo'shaman (PDF ham bo'ladi).\n"
    "• Qog'ozdagi faktura QR havolasini yuborsangiz — kirim qilingan-qilinmaganini aytaman.\n\n"
    "Bir nechta rasmni birdaniga yuborsangiz bo'ladi."
)


def uz_fix(s: str) -> str:
    """O'zbek imlosi: oʻ, gʻ (U+02BB) va tutuq belgisi ʼ (U+02BC) — oddiy apostrof o'rniga."""
    s = re.sub(r"([oOgG])['‘’`]", "\\1ʻ", s)
    return re.sub(r"([A-Za-z])['’`]([A-Za-z])", "\\1ʼ\\2", s)


class Bot:
    def __init__(
        self,
        get_settings: Callable[[], dict],
        save_settings: Callable[[dict], None],
        on_text: Callable[..., Awaitable[list[str]]],
        on_image: Callable[..., Awaitable[list[str]]],
        resolve_user: Callable[[str], dict | None] | None = None,
    ):
        self.resolve_user = resolve_user  # server: Telegram ID → dastur foydalanuvchisi
        self.get_settings = get_settings
        self.save_settings = save_settings
        self.on_text = on_text
        self.on_image = on_image
        self.task: asyncio.Task | None = None
        self.status = "o'chiq"
        self.bot_name = ""

    def start(self):
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = asyncio.create_task(self._run())

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except BaseException:
                pass
        self.task = None
        self.status = "o'chiq"

    async def _run(self):
        token = (self.get_settings().get("tg_token") or "").strip()
        if not token:
            self.status = "o'chiq"
            return
        api = f"https://api.telegram.org/bot{token}"
        offset = 0
        async with httpx.AsyncClient(timeout=60) as cli:
            try:
                me = (await cli.get(f"{api}/getMe")).json()
                if not me.get("ok"):
                    self.status = "token noto'g'ri"
                    return
                self.bot_name = "@" + me["result"].get("username", "")
                self.status = "ishlayapti"  # token to'g'ri — birinchi so'rov javobini (50 soniyagacha) kutmasdan
            except Exception:
                self.status = "internet yo'q"
            while True:
                try:
                    r = await cli.get(f"{api}/getUpdates", params={"timeout": 50, "offset": offset})
                    data = r.json()
                    if not data.get("ok"):
                        self.status = "xato: " + str(data.get("description", ""))[:80]
                        await asyncio.sleep(10)
                        continue
                    self.status = "ishlayapti"
                    for upd in data["result"]:
                        offset = upd["update_id"] + 1
                        msg = upd.get("message") or upd.get("edited_message")
                        if msg:
                            try:
                                await self._handle(cli, api, token, msg)
                            except Exception as e:  # bitta xabar xatosi botni to'xtatmasin
                                log.exception("xabar xatosi")
                                await self._send(cli, api, msg["chat"]["id"], f"⚠️ Xato: {e}")
                except asyncio.CancelledError:
                    raise
                except Exception:
                    self.status = "internet yo'q, qayta ulanmoqda"
                    await asyncio.sleep(5)

    async def notify(self, chat_ids, text: str):
        """Ruxsat berilgan xodimga xabar (shaxsiy chatda chat_id = Telegram ID). Xato bo'lsa jim o'tadi."""
        token = (self.get_settings().get("tg_token") or "").strip()
        if not token:
            return
        api = f"https://api.telegram.org/bot{token}"
        async with httpx.AsyncClient(timeout=20) as cli:
            for cid in chat_ids:
                try:
                    await self._send(cli, api, cid, text)
                except Exception:  # noqa: BLE001
                    log.warning("xabar yuborilmadi: %s", cid)

    async def _send(self, cli, api, chat_id, text):
        await cli.post(f"{api}/sendMessage", json={"chat_id": chat_id, "text": uz_fix(text)[:4000], "disable_web_page_preview": True})

    async def _handle(self, cli, api, token, msg):
        chat = msg["chat"]["id"]
        user = msg.get("from", {})
        uid = str(user.get("id", ""))
        st = self.get_settings()
        allowed = {str(x).strip() for x in st.get("tg_allowed", [])}
        app_user = self.resolve_user(uid) if self.resolve_user else None
        name = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x) or user.get("username", "")
        sender = {"id": uid, "name": name, "user": app_user}
        if app_user:
            allowed.add(uid)
        if uid not in allowed:
            # birinchi foydalanuvchi — dastur egasi (sozlamada "egani kutish" yoqilgan bo'lsa)
            if st.get("tg_claim_owner") and not allowed and not self.resolve_user:
                allowed.add(uid)
                self.save_settings({"tg_allowed": sorted(allowed), "tg_claim_owner": False})
                await self._send(cli, api, chat, "✅ Siz bot egasi sifatida qo'shildingiz.\n\n" + HELP)
                return
            req = st.get("tg_requests", [])
            if uid not in [r.get("id") for r in req]:
                req.append({"id": uid, "name": name, "username": user.get("username", "")})
                self.save_settings({"tg_requests": req[-50:]})
            await self._send(
                cli,
                api,
                chat,
                "Sizga hali ruxsat berilmagan. Administrator sizni dasturda tasdiqlashi kerak"
                f" (Sozlamalar → Foydalanuvchilar yoki Telegram bot).\nSizning Telegram ID: {uid}",
            )
            return
        text = msg.get("text") or msg.get("caption") or ""
        if text.startswith("/start") or text.startswith("/help"):
            await self._send(cli, api, chat, HELP)
            return
        replies: list[str] = []
        for url in URL_RE.findall(text):
            replies += await self.on_text(url, sender)
        file_id = None
        fname = ""
        if msg.get("photo"):
            file_id = msg["photo"][-1]["file_id"]  # eng katta o'lcham
            fname = "rasm.jpg"
        elif msg.get("document", {}).get("mime_type", "").startswith("image/") or (
            DOC_RE.search(msg.get("document", {}).get("file_name", "")) and msg["document"].get("file_size", 0) <= MAX_DOC
        ):
            file_id = msg["document"]["file_id"]
            fname = msg["document"].get("file_name", "rasm")
        if file_id:
            info = (await cli.get(f"{api}/getFile", params={"file_id": file_id})).json()
            path = info["result"]["file_path"]
            data = (await cli.get(f"https://api.telegram.org/file/bot{token}/{path}")).content
            replies += await self.on_image(data, fname, sender)
        if not replies and text and not file_id:
            replies = ["Chek havolasi yoki rasm topilmadi. QR havolasini, chek rasmini yoki faktura faylini yuboring."]
        if replies:
            await self._send(cli, api, chat, "\n".join(replies))
