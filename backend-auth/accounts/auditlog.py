"""
ALTB xavfsizlik audit logi.

Maqsad: hujum/aniqlash voqealarini strukturaviy (JSON) yozib borish,
LEKIN hech qachon maxfiy qiymatlarni (parol, tasdiqlash kodi, token,
API kalit, cookie, CSRF, secret) logga chiqarmaslik.

Barcha yozuvlar faqat ``security.audit`` logger'iga boradi. Django
sozlamalarida bu logger Render stdout'ga va ixtiyoriy ravishda
``AUDIT_LOG_FILE`` fayliga yo'naltirilgan.

Shaxsga oid qiymatlar (IP/email) default ravishda qisqa HMAC bilan
pseudonimlashtiriladi; ``AUDIT_HASH_PII=0`` bilan ochiq qoldirish mumkin
(faqat tergov maqsadida).
"""
import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger("security.audit")

_SENSITIVE_MARKERS = (
    "password", "passwd", "secret", "token", "code", "otp", "api_key",
    "apikey", "api-key", "authorization", "cookie", "csrf", "session",
    "credential", "passphrase", "private_key", "signing", "signature",
)
_PII_KEYS = ("ip", "client_ip", "proxy_ip", "email", "user_email", "remote_addr")
_MAX_LEN = 256
_REDACTED = "[REDACTED]"


def _env_on(name, default="0"):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes")


def _clean(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    text = "".join(ch if ch.isprintable() else " " for ch in str(value))
    return text[:_MAX_LEN]


def _hash_pii(value):
    text = str(value or "").strip()
    if not text:
        return ""
    if not _env_on("AUDIT_HASH_PII", "1"):
        return _clean(text)
    try:
        from django.conf import settings

        key = str(getattr(settings, "SECRET_KEY", "") or "altb-audit").encode("utf-8")
    except Exception:
        key = b"altb-audit"
    digest = hmac.new(key, text.encode("utf-8"), hashlib.sha256).hexdigest()[:16]
    return "h:" + digest


def redact(fields):
    """Maxfiy kalitlarni neytrallaydi, PII'ni pseudonimlashtiradi."""
    safe = {}
    for key, value in (fields or {}).items():
        name = str(key or "").lower()
        if any(marker in name for marker in _SENSITIVE_MARKERS):
            safe[key] = _REDACTED
        elif name in _PII_KEYS:
            safe[key] = _hash_pii(value)
        else:
            safe[key] = _clean(value)
    return safe


def log_event(event, request=None, **fields):
    """Xavfsizlik voqeasini yozadi. Hech qachon istisno tashlamaydi."""
    try:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": str(event)[:80],
        }
        if request is not None:
            # Faqat method/path/IP. Query string, header va body HECH QACHON.
            meta = getattr(request, "META", {}) or {}
            ip = meta.get("REMOTE_ADDR") or ""
            xff = meta.get("HTTP_X_FORWARDED_FOR") or ""
            record["ip"] = _hash_pii(ip)
            if xff:
                record["proxy_ip"] = _hash_pii(str(xff).split(",")[-1].strip())
            record["method"] = str(getattr(request, "method", ""))[:16]
            record["path"] = str(getattr(request, "path", ""))[:200]
        record.update(redact(fields))
        logger.info(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
        return record
    except Exception:
        return None
