"""Xavfsizlik audit logi: maxfiy qiymatlar hech qachon chiqmasligi shart."""
import json
import os
import sys
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, BACKEND)

from stub_django import load_views  # noqa: E402

load_views()  # accounts paketini haqiqiy papkaga ulaydi
from accounts import auditlog  # noqa: E402


# 1 - maxfiy kalitlar neytrallashadi, oddiy maydonlar saqlanadi
fields = {
    "password": "hunter2", "code": "123456", "access_token": "ya29.secret",
    "api_key": "rk-live-xyz", "totp": "111111", "cookie": "sid=abc",
    "X-Signature": "deadbeef", "reason": "bad", "attempts": 3,
    "email": "user@example.com", "ip": "203.0.113.9",
}
safe = auditlog.redact(fields)
for key in ("password", "code", "access_token", "api_key", "totp", "cookie", "X-Signature"):
    assert safe[key] == "[REDACTED]", key
assert safe["reason"] == "bad" and safe["attempts"] == 3
assert safe["email"].startswith("h:") and safe["ip"].startswith("h:")
blob = json.dumps(safe)
for secret in ("hunter2", "123456", "ya29.secret", "rk-live-xyz", "user@example.com", "203.0.113.9"):
    assert secret not in blob, "leaked: " + secret
print("1 maxfiy kalitlar va PII logdan chiqmaydi                     OK")


# 2 - log_event JSON yozadi, ichida parol/kod yo'q
with mock.patch.object(auditlog.logger, "info") as info:
    rec = auditlog.log_event("admin_login_failed", password="hunter2", totp="123456", reason="bad")
assert rec is not None
msg = info.call_args[0][0]
data = json.loads(msg)
assert data["event"] == "admin_login_failed"
assert data["password"] == "[REDACTED]" and data["totp"] == "[REDACTED]"
assert "ts" in data and data["reason"] == "bad"
assert "hunter2" not in msg and "123456" not in msg
print("2 log_event strukturali JSON, maxfiysiz                       OK")


# 3 - so'rov dan faqat method/path/IP olinadi, query/header yo'q
class Req:
    method = "POST"
    path = "/api/auth/verify-code/"
    META = {"REMOTE_ADDR": "198.51.100.7", "HTTP_X_FORWARDED_FOR": "198.51.100.7, 10.0.0.1"}


rec = auditlog.log_event("verify_code_failed", request=Req(), code="999999")
assert rec["path"] == "/api/auth/verify-code/" and rec["method"] == "POST"
assert rec["ip"].startswith("h:") and rec["proxy_ip"].startswith("h:")
assert rec["code"] == "[REDACTED]"
assert "198.51.100.7" not in json.dumps(rec)
print("3 so'rovdan faqat xavfsiz maydonlar olinadi                   OK")


# 4 - logger ishlamasa ham xizmat to'xtamaydi (fail-open, xavfsiz yo'nalish)
with mock.patch.object(auditlog.logger, "info", side_effect=RuntimeError("logger down")):
    assert auditlog.log_event("anything") is None
print("4 audit log xatosi ilovani to'xtatmaydi                       OK")


# 5 - barcha sezgir oqimlarga audit chaqiruvi kiritilgan
for rel, needle in (
    ("views.py", "auditlog.log_event"),
    ("admin_api.py", "auditlog.log_event"),
    ("tunnels_api.py", "auditlog.log_event"),
):
    text = open(os.path.join(BACKEND, "accounts", rel), encoding="utf-8").read()
    assert needle in text, rel
settings_text = open(os.path.join(BACKEND, "jprqbackend", "settings.py"), encoding="utf-8").read()
assert '"security.audit"' in settings_text and '"propagate": False' in settings_text
print("5 audit barcha sezgir nuqtalarda sozlangan                    OK")

print("ALL 5 AUDIT CHECKS PASSED")
