"""
Mijoz IP manzilini ishonchli aniqlash.

Bu deploy'da Cloudflare ISHLATILMAYDI. Shuning uchun mijoz yuborgan
``CF-Connecting-IP`` sarlavhasiga hech qachon ishonmaymiz (uni soxtalashtirib
rate-limit'dan qochish mumkin). Faqat ``TRUST_CLOUDFLARE=1`` bilan aniq
yoqilgandagina o'qiladi.

Render o'z proxy'si orqali ``X-Forwarded-For`` ga haqiqiy IP'ni oxiriga
qo'shadi -> oxirgi qiymat ishonchli. To'g'ridan-to'g'ri ulanishda
``REMOTE_ADDR`` ishlatiladi.
"""
import ipaddress
import os


def _valid(value):
    text = str(value or "").strip()
    if not text:
        return None
    try:
        ipaddress.ip_address(text)
        return text
    except ValueError:
        return None


def client_ip(request):
    meta = getattr(request, "META", None) or {}
    if os.environ.get("TRUST_CLOUDFLARE", "0").lower() in ("1", "true", "yes"):
        cf = _valid(meta.get("HTTP_CF_CONNECTING_IP"))
        if cf:
            return cf
    forwarded = meta.get("HTTP_X_FORWARDED_FOR") or ""
    parts = [_valid(p) for p in forwarded.split(",")]
    parts = [p for p in parts if p]
    if parts:
        # Last value is appended by our own proxy; earlier ones can be forged.
        return parts[-1]
    return _valid(meta.get("REMOTE_ADDR")) or None
