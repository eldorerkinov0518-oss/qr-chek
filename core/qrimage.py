"""Rasm/skrinshotdan QR kodni o'qish (bir rasmda bir nechta chek bo'lishi ham mumkin)."""

from __future__ import annotations

import cv2
import numpy as np
import zxingcpp


def _variants(img: np.ndarray):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = g.shape[:2]
    # Juda katta rasmni kichraytirish, kichigini kattalashtirish
    scales = [1.0]
    if max(h, w) > 2400:
        scales = [2000 / max(h, w), 1.0]
    elif max(h, w) < 1200:
        scales = [1.0, 2.0, 3.0]
    for s in scales:
        x = g if s == 1.0 else cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        yield x
        yield cv2.threshold(x, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        yield cv2.adaptiveThreshold(x, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 51, 10)
        yield cv2.GaussianBlur(x, (3, 3), 0)


def decode_image_bytes(data: bytes) -> list[str]:
    """Rasm baytlaridan topilgan barcha QR matnlarini qaytaradi (takrorsiz)."""
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Rasm o'qilmadi (JPG, PNG yoki WEBP yuboring)")
    found: list[str] = []
    for v in _variants(img):
        for r in zxingcpp.read_barcodes(v, formats=zxingcpp.BarcodeFormat.QRCode, try_rotate=True, try_downscale=True):
            if r.text and r.text not in found:
                found.append(r.text)
        if found:
            break
    return found
