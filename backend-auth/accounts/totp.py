"""RFC 6238 TOTP — HMAC-SHA1, 30 s qadam, 6 xonali kod. Tashqi kutubxona yo'q.

Admin panelga ikkinchi faktor sifatida ulanadi. Sekret faqat server env'da
(ADMIN_TOTP_SECRET) saqlanadi; authenticator ilovasiga base32 ko'rinishida kiritiladi.
"""

import base64
import hashlib
import hmac
import os
import struct
import time

DIGITS = 6
PERIOD = 30


def new_secret():
    """Yangi 20 baytlik base32 sekret (faqat bir marta ko'rsatiladi)."""
    return base64.b32encode(os.urandom(20)).decode("ascii").rstrip("=")


def otpauth_uri(secret, label="ALTB Admin", issuer="ALTB"):
    """Authenticator ilovasiga qo'shish uchun URI."""
    from urllib.parse import quote
    return (
        "otpauth://totp/%s?secret=%s&issuer=%s&algorithm=SHA1&digits=6&period=30"
        % (quote(label), secret, quote(issuer))
    )


def _key(secret):
    s = "".join(ch for ch in str(secret).upper() if ch.isalnum())
    pad = "=" * ((8 - len(s) % 8) % 8)
    return base64.b32decode(s + pad)


def _code_for_counter(key, counter):
    mac = hmac.new(key, struct.pack(">Q", int(counter)), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** DIGITS)).zfill(DIGITS)


def code_at(secret, t=None):
    """Berilgan vaqt (UNIX sekund) uchun kod. Sinovlar uchun ham ishlatiladi."""
    stamp = time.time() if t is None else float(t)
    return _code_for_counter(_key(secret), int(stamp // PERIOD))


def used_step(code, secret, window=1, t=None):
    """Mos kod bo'lsa uning qadam counter'ini qaytaradi, aks holda None.

    Bir marta ishlatilishni kuzatish uchun ishlatiladi: kod ±1 qadam oynasida
    qayta kiritilsa ham ikkinchi urinish rad etiladi.
    """
    code = str(code or "").strip()
    if not code.isdigit() or len(code) != DIGITS:
        return None
    stamp = time.time() if t is None else float(t)
    step = int(stamp // PERIOD)
    key = _key(secret)
    for delta in range(-window, window + 1):
        if hmac.compare_digest(code, _code_for_counter(key, step + delta)):
            return step + delta
    return None


def verify(code, secret, window=1, t=None):
    """±window qadam ichida mos kod bo'lsa True. Doimiy vaqtli taqqoslash."""
    code = str(code or "").strip()
    if not code.isdigit() or len(code) != DIGITS:
        return False
    stamp = time.time() if t is None else float(t)
    step = int(stamp // PERIOD)
    key = _key(secret)
    for delta in range(-window, window + 1):
        if hmac.compare_digest(code, _code_for_counter(key, step + delta)):
            return True
    return False
