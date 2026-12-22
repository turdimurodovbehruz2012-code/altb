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
import re
import threading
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
# Kalit nomi noodatiy bo'lsa ham, aniq ko'rinishdagi maxfiy qiymat logga chiqmasin.
_SECRET_VALUE_RE = re.compile(
    r"(?:ya29\.|gh[pousr]_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{16,}|rk-live-|"
    r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",
    re.IGNORECASE,
)

# Hash zanjiri: har yozuv oldingi yozuvning MAC'ini saqlaydi.
# Shu sababli faylni o'chirish/tahrirlash/yoki orasiga yozuv qo'shish aniqlanadi.
_CHAIN = {"seq": 0, "prev": ""}
_CHAIN_LOCK = threading.Lock()
_DROPPED = {"count": 0}


def _chain_key():
    """Zanjir kaliti: AUDIT_CHAIN_SECRET yoki Django SECRET_KEY."""
    explicit = os.environ.get("AUDIT_CHAIN_SECRET", "").strip()
    if explicit:
        return explicit.encode("utf-8")
    try:
        from django.conf import settings

        return str(getattr(settings, "SECRET_KEY", "") or "altb-audit").encode("utf-8")
    except Exception:
        return b"altb-audit"


def _canonical(record):
    return json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _chain_record(record):
    with _CHAIN_LOCK:
        seq = _CHAIN["seq"] + 1
        prev = _CHAIN["prev"]
        record["seq"] = seq
        record["prev"] = prev
        mac = hmac.new(_chain_key(), _canonical(record).encode("utf-8"), hashlib.sha256).hexdigest()
        record["chain"] = mac
        _CHAIN["seq"] = seq
        _CHAIN["prev"] = mac
    return record


def audit_stats():
    """Zanjir holati va yozilmay qolgan voqealar soni (maxfiy qiymatsiz)."""
    return {"seq": _CHAIN["seq"], "dropped": _DROPPED["count"]}


def verify_chain(lines, expected_count=None):
    """Audit log satrlarini tekshiradi -> (ok, count, xato_matni).

    ``expected_count`` berilsa, logning oxiri qisqartirilgani (yo'qotilgan yozuv)
    ham aniqlanadi.
    """
    prev = ""
    expected_seq = 1
    count = 0
    for line in lines:
        text = str(line).strip()
        if not text:
            continue
        try:
            record = json.loads(text)
        except Exception as exc:
            return False, count, f"invalid JSON at record {expected_seq}: {exc}"
        if not isinstance(record, dict):
            return False, count, f"non-object JSON at record {expected_seq}"
        chain = record.pop("chain", None)
        if record.get("seq") != expected_seq or record.get("prev") != prev or not chain:
            return False, count, f"broken link at record {expected_seq}"
        expected = hmac.new(_chain_key(), _canonical(record).encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(str(chain), expected):
            return False, count, f"bad MAC at record {expected_seq}"
        prev = str(chain)
        expected_seq += 1
        count += 1
    if expected_count is not None and count != expected_count:
        return False, count, f"missing records: expected {expected_count}, found {count}"
    return True, count, ""


def _looks_secret(value):
    if not isinstance(value, (str, bytes)):
        return False
    text = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
    return bool(_SECRET_VALUE_RE.search(text[:4096]))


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
        if any(marker in name for marker in _SENSITIVE_MARKERS) or _looks_secret(value):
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
        _chain_record(record)
        logger.info(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
        return record
    except Exception:
        _DROPPED["count"] += 1
        return None
