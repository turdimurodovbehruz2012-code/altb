"""
Mijoz IP manzilini ishonchli aniqlash.

Bu deploy'da Cloudflare ISHLATILMAYDI. Shuning uchun mijoz yuborgan
``CF-Connecting-IP`` sarlavhasiga hech qachon ishonmaymiz (uni soxtalashtirib
rate-limit'dan qochish mumkin). Faqat ``TRUST_CLOUDFLARE=1`` bilan aniq
yoqilgandagina o'qiladi.

``X-Forwarded-For`` faqat orqamizda o'z proxy'miz bo'lgandagina ishonchli.
Render buni avtomatik qo'yadi (``RENDER`` env mavjud). Boshqa muhitda
``TRUST_PROXY=1`` bilan aniq yoqish kerak — aks holda ``REMOTE_ADDR`` ishlatiladi.
Proxy zanjirining OXIRGI qiymati ishonchli (oldingilarni mijoz soxtalashtirgan bo'lishi mumkin).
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


def _enabled(name, default="0"):
    return os.environ.get(name, default).lower() in ("1", "true", "yes")


def _trust_proxy():
    return _enabled("TRUST_PROXY", "1" if os.environ.get("RENDER") else "0")


def client_ip(request):
    meta = getattr(request, "META", None) or {}
    if _enabled("TRUST_CLOUDFLARE"):
        cf = _valid(meta.get("HTTP_CF_CONNECTING_IP"))
        if cf:
            return cf
    if _trust_proxy():
        parts = [_valid(p) for p in (meta.get("HTTP_X_FORWARDED_FOR") or "").split(",")]
        parts = [p for p in parts if p]
        if parts:
            return parts[-1]
    return _valid(meta.get("REMOTE_ADDR")) or None
