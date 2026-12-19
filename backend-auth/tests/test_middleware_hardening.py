"""API body hajmi limiti va WAF bloklarining audit logga yozilishi."""
import json
import os
import sys
import types
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from stub_django import load_views  # noqa: E402

load_views()
os.environ.pop("TRUST_CLOUDFLARE", None)
os.environ.pop("TRUST_PROXY", None)
os.environ.pop("RENDER", None)

import accounts.middleware as M  # noqa: E402
from accounts import auditlog  # noqa: E402


class FakeCache:
    def __init__(self):
        self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value, timeout=None):
        self.data[key] = value


class Resp:
    def __init__(self, status=200):
        self.status_code = status
        self.h = {}

    def has_header(self, name):
        return name in self.h

    def __setitem__(self, k, v):
        self.h[k] = v


def req(path="/api/auth/send-code/", length=None, ua=None, ctype="application/json"):
    meta = {"REMOTE_ADDR": "10.0.0.1"}
    if length is not None:
        meta["CONTENT_LENGTH"] = str(length)
    if ctype:
        meta["CONTENT_TYPE"] = ctype
    if ua:
        meta["HTTP_USER_AGENT"] = ua
    return types.SimpleNamespace(path=path, META=meta, method="POST")


M.cache = FakeCache()
mw = M.ApiGuardMiddleware(lambda r: Resp(200))
MAX_BODY = M.ApiGuardMiddleware.MAX_BODY_BYTES

# 1 - katta body 413 bilan rad etiladi va auditga yoziladi
with mock.patch.object(auditlog.logger, "info") as info:
    resp = mw(req(length=MAX_BODY + 1))
assert resp.status_code == 413
data = json.loads(info.call_args[0][0])
assert data["event"] == "api_body_rejected" and data["size"] > data["limit"]
assert data["ip"].startswith("h:")
print("1 katta body 413 + audit (IP pseudonim)                       OK")

# 2 - oddiy body o'tadi
with mock.patch.object(auditlog.logger, "info"):
    assert mw(req(length=256)).status_code == 200
print("2 normal hajmli so'rov o'tadi                                  OK")

# 3 - malicious UA bloklanadi va auditga yoziladi
with mock.patch.object(auditlog.logger, "info") as info:
    resp = mw(req(ua="sqlmap/1.7"))
assert resp.status_code == 429
assert json.loads(info.call_args[0][0])["event"] == "api_guard_blocked"
print("3 scanner UA bloki auditlanadi                                OK")

# 4 - hujum patterni 404 + noindex va audit
with mock.patch.object(auditlog.logger, "info") as info:
    resp = mw(req(path="/api/x?a=union%20select%201"))
assert resp.status_code == 404 and resp.h.get("X-Robots-Tag") == "noindex, nofollow"
assert json.loads(info.call_args[0][0])["event"] == "api_guard_probe"
print("4 hujum patterni 404 + audit                                  OK")

# 5 - noto'g'ri content-type 415 bilan rad etiladi (form-CSRF himoyasi)
with mock.patch.object(auditlog.logger, "info") as info:
    resp = mw(req(ctype="application/x-www-form-urlencoded", length=40))
assert resp.status_code == 415
assert json.loads(info.call_args[0][0])["event"] == "api_content_type_rejected"
print("5 JSON bo'lmagan content-type 415 + audit                     OK")

# 6 - barcha javoblar uchun asosiy security headerlar
baseline = M.BaselineSecurityHeadersMiddleware(lambda r: Resp(200))
resp = baseline(req(path="/admin/"))
for name in M.BaselineSecurityHeadersMiddleware.HEADERS:
    assert resp.h.get(name), name
print("6 barcha javoblarga baseline security headerlar               OK")

print("ALL 6 MIDDLEWARE HARDENING CHECKS PASSED")
