# QR chek o'quvchi — PROJECT_CONTEXT

Yagona haqiqat manbai. Har qarordan keyin yangilanadi.

## Maqsad
BAYAN MEDICAL uchun xarid cheklarini (fiskal cheklar, QR kodli) avtomatik qayta ishlash:
1. Chekni kiritish: USB 2D skaner, kamera, rasm/skrinshot (QR yoki OCR), qo'lda, Telegram bot.
2. Ma'lumotni soliqdan olish: ofd.soliq.uz/check rasmiy sahifasi brauzerda ochiladi va jadval o'qiladi
   (sotuvchi, STIR, mahsulotlar, MXIK, miqdor, QQS foizi va summasi).
3. Natija: Excel reestr, oylik hisobot (sotuvchi/MXIK kesimida), 1C uchun Didox ko'rinishidagi .xls
   (1C «Загрузка поступления товаров из Excel файла Didox.uz» qayta ishlovi o'qiydi).
4. my.soliq.uz «ЮШларнинг корпоратив карталар орқали ... тўлов чекларини рўйхатга олиш» formasini
   avtomatik to'ldirish va yuborish (asosan QQSli cheklar).

## Qabul qilingan qarorlar
- 2026-12-16: Hamma turdagi xarid cheklari (faqat yoqilg'i emas).
- 2026-12-16: Soliqning ichki API'iga to'g'ridan-to'g'ri (saytdagi imzo kaliti bilan) murojaat QILINMAYDI —
  rasmiy chek sahifasi brauzerda ochilib o'qiladi (Windows'da Edge, serverda Chromium).
- 2026-12-16: 1C fayli Didox hisob-faktura .xls (HTML jadval) formatida, BAYAN MEDICAL'dagi namunalarga mos.
  Shartnoma yo'q: «к договору № б/н». Fayl nomi: «Счет-фактура без акта_ <chek №> от <sana> .xls».
- 2026-12-16: Benzin: soliqda o'lchov birligi «тонна», miqdor litrda → sozlama bo'yicha «литр» (har mahsulotda qo'lda ham o'zgartiriladi).
- 2026-12-16: Asosiy shakl — Windows dasturi (setup.exe). Telefon: Telegram bot (asosiy) va Wi-Fi orqali (PIN bilan, sozlamada yoqiladi).
  Bayan ERP serveriga hozircha qo'yilmaydi.
- 2026-12-16: my.soliq.uz: ЭЦП bilan kirishni foydalanuvchi o'zi qiladi (dastur kalit/parolni ko'rmaydi).
  1 chek — dastur to'ldiradi, «Юбориш» ni foydalanuvchi bosadi. Ko'p chek — ro'yxatni belgilab tasdiqlagach dastur yuboradi,
  oldin summa/QQS ni saytdagi bilan solishtiradi, keyin «Ҳисобга олинган чеклар» dan tekshiradi.
- 2026-12-16: RRN — bank terminali chekining rasmidan OCR (summa va vaqt ±20 daqiqa bo'yicha fiskal chekka biriktiriladi), bo'lmasa qo'lda.
- 2026-12-16: Android ilova hozircha yo'q — Telegram bot bilan 1–2 hafta sinaladi.
- 2026-12-16: Didox ko'rinishidagi 1C fayli haqiqiy 1C da sinaldi — yaxshi yuklandi (foydalanuvchi tasdiqladi).
- 2026-12-16: my.soliq.uz ga 2 ta chek dastur orqali yuborildi va saytda ro'yxatga olindi. Holat forma ostidagi ro'yxatdan
  (Рўйхатга олинган сана / Ўчирилган сана) olinadi; «Маълумотлар муваффақиятли сақланди!» — muvaffaqiyat.
- 2026-12-16: Interfeys o'zbek (oʻ, gʻ, ʼ imlosi) va rus tilida; Inter shrifti dastur ichida.
- 2026-12-17: C varianti — umumiy baza Bayan ERP serverida: `chek.<SITE_HOST>` (hozir chek.95-182-118-199.sslip.io).
  Server rejimi (QRCHEK_MODE=server): login/parol, rollar (admin, xodim); admin har xodimga «hamma cheklarni ko'radi»
  va «my.soliq.uz ga yuboradi» huquqini beradi; aks holda xodim faqat o'zi kiritganini ko'radi. Telegram bot serverda,
  xodim Telegram ID orqali o'z foydalanuvchisiga bog'lanadi (chek kim nomidan kiritilgani saqlanadi).
- 2026-12-17: my.soliq.uz — serverda navbat (jobs); ЭЦП turgan kompyuterdagi Windows dasturi «agent» bo'lib
  ishlarni oladi (agent tokeni bilan), o'zida bajaradi va natijani qaytaradi. Desktop ham shu navbat modelida ishlaydi.
- 2026-12-17: Serverga joylash Bayan ERP deploy'i orqali (MXIK sayti kabi) — bayan-erp ga PR, Eldor tasdiqlaydi.
  Server bazasi SQLite (/data, bitta jarayon), har tun 02:00 zaxira (30 ta). Birinchi admin: QRCHEK_ADMIN_PASSWORD.
- 2026-12-17: Hisob-fakturalar — B yo'l (Didox .xls/PDF yuklash) birinchi, keyin A (Didox API) asosiy yo'l bo'ladi.
  Qog'ozdagi faktura QR kodi faqat tekshirish uchun: bazada bor-yo'qligi va «kirim qilindi/qilinmadi» (my3.soliq.uz
  kapchasi chetlab o'tilmaydi). Turlari: oddiy, farm (seriya, retsept, bazaviy narx, ustama), aksizli (stavka, summa).
  1C uchun Didox'ning asl .xls fayli o'zgarishsiz beriladi. .xls da Rouming ID yo'q — QR bilan bog'lash uchun PDF ham yuklanadi.
- 2026-12-17: Zaxira rejim — server ishlamasa Windows dasturi o'z ichki bazasini ochadi (#offline). Ichki bazadagi
  yozuvlar synced/ver belgisi bilan kuzatiladi (SQLite trigger), server tiklanganda agent ularni /api/agent/import
  orqali o'zi o'tkazadi (takrorsiz; keyingi o'zgarish — masalan RRN — ham o'tadi).
- 2026-12-17: ICHKI SERVER — Bayan ERP serveriga bog'lanish keyinga qoldirildi. Umumiy baza ofisdagi Windows serverda:
  o'rnatuvchida «Ichki server sifatida o'rnatish» belgisi → `server.mode` fayli, dastur server rejimida (login-parol,
  huquqlar) 8765-portda ishlaydi, ma'lumot `%LOCALAPPDATA%\QR chek server`. Birinchi administrator server kompyuterining
  o'zida interfeysdan yaratiladi (QRCHEK_LOCAL_SETUP=1, faqat 127.0.0.1 dan, faqat foydalanuvchi yo'q paytda).
  Xodimlar brauzerda `http://<server nomi>:8765`. Cheklov: server kompyuterda foydalanuvchi Windows'ga kirgan bo'lishi kerak
  (xizmat/servis sifatida emas, avtomatik ishga tushish — Startup yorlig'i orqali).
- 2026-12-17: AVTOMATIK YANGILANISH — har `main` ga yuborishda CI GitHub Release chiqaradi (versiya: app/main.py dagi
  birinchi ikki raqam + yig'ish raqami, masalan 1.3.57; oxirgi 5 ta Release saqlanadi). O'rnatilgan Windows dasturi
  /releases/latest ni tekshiradi, tepada «Yangilash» tugmasi chiqadi (bir bosish): o'rnatuvchi yuklanadi (faqat shu repo
  manzili, hajm va SHA-256 tekshiriladi), /VERYSILENT bilan ishga tushadi va dastur qayta ochiladi. To'liq ovozsiz
  (tugmasiz) yangilanish ataylab qilinmadi — ish paytida dastur o'zi yopilib qolmasligi uchun. Release faqat CI dagi
  uch tekshiruv (oddiy rejim, ichki server, ovozsiz o'rnatish) o'tgandan keyin chiqadi.

## Texnologiya
Python 3.12, FastAPI + SQLite (kichik bir kishilik vosita — Django/PostgreSQL shart emas), Playwright (Edge),
zxing-cpp + OpenCV (QR), rapidocr-onnxruntime (OCR, internetsiz), openpyxl, vanilla JS interfeys (jsQR — kamera).
Windows: PyInstaller + Inno Setup, GitHub Actions'da yig'iladi.

## Tuzilma
- core/receipt.py — QR havola, chek modeli, QQS hisoblari, skaner rus klaviaturasi tuzatish
- core/extract.js — soliq chek sahifasidan jadvalni o'qish (sahifa tuzilishi 16.12.2026)
- core/fetcher.py — sahifani brauzerda ochish
- core/qrimage.py, core/ocr.py — rasmdan QR va matn
- core/exports.py — Didox .xls, Excel reestr, oylik varaqlar
- core/store.py — SQLite: receipts, slips (bank cheklari), settings
- core/kabinet.py — my.soliq.uz formasi
- core/tgbot.py — Telegram bot (long polling)
- app/main.py — API; app/static — interfeys
- desktop.py — Windows ishga tushiruvchi (Edge --app oynasi, --background, --local)
- core/agent.py — my.soliq.uz ishlari (fill/send/refresh) va agent sikli
- app/server.py — server: login, foydalanuvchilar, agent API, zaxira; app/desktop_api.py — serverga ulash, ko'chirish
- core/faktura.py — Didox faktura .xls o'qish (3 tur), QR/PDF dan ID; core/fstore.py — fakturalar jadvali
- app/faktura_api.py — fakturalar API; app/static/faktura.js — «Hisob-fakturalar» sahifasi
- core/updater.py — avtomatik yangilanish (GitHub Releases)
- deploy/Dockerfile — server obrazi (Playwright Chromium bilan)

## Buzilmaydigan qoidalar
- GitHub'ga faqat test ma'lumot (tests/fixtures dagi raqamlar o'zgartirilgan). Haqiqiy cheklar, rekvizitlar, tokenlar — yo'q.
- Bot tokeni faqat dastur sozlamasida (SQLite, foydalanuvchi kompyuterida). API uni hech qachon qaytarmaydi.
- Tarmoqdan kirish sukut bo'yicha yopiq; yoqilsa PIN majburiy.
- my.soliq.uz da «Юбориш» faqat foydalanuvchi tasdiqlagan ro'yxat uchun, summa/QQS mos kelganda.

## Hozirgi holat (2026-12-16)
- Yadro, API, interfeys, bot, my.soliq.uz avtomatlashtirish yozildi; 20 ta test o'tadi (soliq va my.soliq.uz — nusxa sahifalarda).
- Haqiqiy saytlarda tekshirilgan: ofd.soliq.uz chek sahifasi o'qildi; my.soliq.uz da «Қидириш» qo'lda sinaldi (Юбориш bosilmagan).
- Kutilmoqda: 1C da Didox faylni yuklab sinash (б/н shartnoma, литр); Windows setup.exe yig'ish; haqiqiy «Юбориш» natijasini ko'rish.

## Keyingi qadamlar (17.12.2026 rejasi)
1. Hisob-faktura QR orqali kirim (maket: dizayn kanvasidagi 3 ekran). Namunalar kerak: QR ko'rinadigan Didox faktura,
   farm faktura, aksizli faktura. Aksiz ustuni 1C yuklovchisida bor («Акциз»).
2. Android ilova — bot bilan ishlash tajribasidan keyin qaror qilinadi (ehtiyojlarini aniqlash).
3. Keyinroq: Telegram Mini App (bot ichida QR skaner), ERP server versiyasi.
