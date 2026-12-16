"""Lokal WAF middleware testi (Cloudflare'siz himoya)."""
import os
import types

from stub_django import load_views

load_views()
os.environ.pop("TRUST_CLOUDFLARE", None)

import accounts.middleware as M


class FakeCache:
    def __init__(self):
        self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value, timeout=None):
        self.data[key] = value

    def clear(self):
        self.data.clear()


class Resp:
    def __init__(self, status=200):
        self.status_code = status
        self.h = {}

    def has_header(self, name):
        return name in self.h

    def __setitem__(self, k, v):
        self.h[k] = v


def req(path="/api/health/", ip="10.0.0.1", cf=None, xff=None):
    meta = {"REMOTE_ADDR": ip}
    if cf:
        meta["HTTP_CF_CONNECTING_IP"] = cf
    if xff:
        meta["HTTP_X_FORWARDED_FOR"] = xff
    return types.SimpleNamespace(path=path, META=meta, method="GET")


CACHE = FakeCache()
M.cache = CACHE
mw = M.ApiGuardMiddleware(lambda r: Resp())

# 1 oddiy so'rov: headerlar qo'shiladi
r = mw(req("/api/license/mine/"))
assert r.status_code == 200
assert r.h["Cache-Control"] == "no-store" and r.h["X-Content-Type-Options"] == "nosniff"
assert r.h["Referrer-Policy"] == "no-referrer"
print("1 API security headers OK")

# 2CF sarlavhasi soxtalashtiriladi -> hisob REMOTE_ADDR bo'yicha
CACHE.clear()
mw(req("/api/license/mine/", ip="10.0.0.1", cf="1.1.1.1"))
mw(req("/api/license/mine/", ip="10.0.0.1", cf="2.2.2.2"))
key = [k for k in CACHE.data if k.startswith("altb:api-guard:")][0]
assert key.startswith("altb:api-guard:10.0.0.1:"), key
assert CACHE.data[key]["count"] == 2
print("2 spoofed CF-Connecting-IP ignored OK")

# 3 XFF oxirgi IP hisoblanadi
CACHE.clear()
mw(req("/api/license/mine/", ip="127.0.0.1", xff="8.8.8.8, 10.9.9.20"))
key = [k for k in CACHE.data if k.startswith("altb:api-guard:")][0]
assert key.startswith("altb:api-guard:10.9.9.20:"), key
print("3 trusted XFF last value OK")

# 4 scanner yo'li generic 404 + noindex
CACHE.clear()
s = mw(req("/api/.env"))
assert s.status_code == 404 and s.h["X-Robots-Tag"] == "noindex, nofollow"
key = [k for k in CACHE.data if k.startswith("altb:api-guard:")][0]
assert CACHE.data[key]["score"] == 8
print("4 scanner path -> 404 + risk score OK")

# 5 risk score chegaradan o'tganda vaqtincha blok
for _ in range(7):
    mw(req("/api/wp-login.php"))
b = mw(req("/api/license/mine/"))
assert b.status_code == 429 and b.h["Retry-After"] == "600"
print("5 risk score block -> 429 OK")

# 6 oddiy flood limiti
CACHE.clear()
old = M.ApiGuardMiddleware.MAX_REQUESTS
M.ApiGuardMiddleware.MAX_REQUESTS = 2
mw(req("/api/license/mine/"))
mw(req("/api/license/mine/"))
f = mw(req("/api/license/mine/"))
assert f.status_code == 429
M.ApiGuardMiddleware.MAX_REQUESTS = old
print("6 flood limit -> 429 OK")

print("LOCAL GUARD TESTS PASSED")
