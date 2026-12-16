# QR chek o'quvchi

Xarid cheklarining QR kodidan soliqdagi ma'lumotni oladi (mahsulotlar, QQS), Excel reestr va 1C uchun
Didox ko'rinishidagi fayl yasaydi, korporativ karta cheklarini my.soliq.uz ga kiritadi.

## O'rnatish (Windows)
`QRchek-setup-*.exe` ni ishga tushiring. Microsoft Edge kompyuterda bo'lishi kerak (Windows'da odatda bor).

## Ishlatish
- **USB 2D skaner**: dasturni oching, chekni skanerlang.
- **Rasm**: «Rasm yuklash», sudrab tashlash yoki Ctrl+V. Fiskal chek va bank (Uzcard/Humo) cheki rasmlari.
- **Telegram**: Sozlamalar → bot tokeni. Botga QR havolasi yoki chek rasmini yuboring.
- **my.soliq.uz**: chekni tanlang → «Formani to'ldirish». Birinchi marta ochilgan oynada ЭЦП bilan kiring.

## Dasturchi uchun
```
pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest -q
python desktop.py          # http://127.0.0.1:8765
```
Batafsil: PROJECT_CONTEXT.md
