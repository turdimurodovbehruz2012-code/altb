"""
Mijoz IP manzilini ishonchli aniqlash.

Render (va uning oldidagi Cloudflare) orqasida ``X-Forwarded-For`` ning
BIRINCHI qiymatini mijoz o'zi yuborishi mumkin — uni ishonch bilan ishlatib
bo'lmaydi. Shuning uchun:

1. ``CF-Connecting-IP`` — Cloudflare o'zi yozadi (eng ishonchli).
2. ``X-Forwarded-For`` — zanjirning OXIRGI qiymati (proxy qo'shgan).
3. ``REMOTE_ADDR`` — bevosita ulanish.

Rate limit va abuse hisoblari shu funksiyadan foydalanadi.
"""


def client_ip(request):
    meta = getattr(request, "META", None) or {}
    cf = (meta.get("HTTP_CF_CONNECTING_IP") or "").strip()
    if cf:
        return cf
    forwarded = meta.get("HTTP_X_FORWARDED_FOR") or ""
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    if parts:
        return parts[-1]
    return (meta.get("REMOTE_ADDR") or "").strip() or None
