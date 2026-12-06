"""
Imzolangan sessiya tokeni — "bu email egasi kirgan" degan isbot.
Format:  base64url(JSON{e,iat,exp}) + "." + base64url(HMAC-SHA256)
Imzo JSON'ni ochishdan OLDIN tekshiriladi (taqqoslash doimiy vaqtda). Imzoga
domen prefiksi qo'shilgan, shuning uchun SECRET_KEY bilan boshqa maqsadda
yaratilgan HMAC bu token o'rnida o'tmaydi. Django'ga bog'liq emas.
"""
import base64, hashlib, hmac, json, time

PREFIX = b"altb-session-v1."
DEFAULT_TTL = 30 * 24 * 3600          # 30 kun


class TokenError(Exception):
    pass


def _b64e(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(body, secret):
    key = secret.encode("utf-8") if isinstance(secret, str) else secret
    return hmac.new(key, PREFIX + body.encode("ascii"), hashlib.sha256).digest()


def make_token(email, secret, ttl=DEFAULT_TTL, now=None):
    if not secret:
        raise ValueError("secret is required")
    now = int(time.time() if now is None else now)
    payload = {"e": email.strip().lower(), "iat": now, "exp": now + int(ttl)}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return body + "." + _b64e(_sign(body, secret))


def read_token(token, secret, now=None):
    """Email'ni qaytaradi yoki TokenError ko'taradi."""
    if not secret:
        raise TokenError("no secret configured")
    if not isinstance(token, str) or token.count(".") != 1:
        raise TokenError("malformed")
    body, sig = token.split(".")
    try:
        given = _b64d(sig)
        expected = _sign(body, secret)
    except Exception:
        raise TokenError("malformed")
    if not hmac.compare_digest(given, expected):
        raise TokenError("bad signature")
    try:
        payload = json.loads(_b64d(body))
        email, exp = payload["e"], int(payload["exp"])
    except Exception:
        raise TokenError("malformed")
    if (time.time() if now is None else now) >= exp:
        raise TokenError("expired")
    if not isinstance(email, str) or "@" not in email:
        raise TokenError("malformed")
    return email
