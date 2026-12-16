"""Lokal WAF middleware testi (Cloudflare'siz himoya)."""
import os
import types

from stub_django import load_views

load_views()
os.environ.pop("TRUST_CLOUDFLARE", None)
os.environ.pop("TRUST_PROXY", None)
os.environ.pop("RENDER", None)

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


def req(path="/api/health/", ip="10.0.0.1", cf=None, xff=None, ua=None, query=None):
    meta = {"REMOTE_ADDR": ip}
    if cf:
        meta["HTTP_CF_CONNECTING_IP"] = cf
    if xff:
        meta["HTTP_X_FORWARDED_FOR"] = xff
    if ua:
        meta["HTTP_USER_AGENT"] = ua
    if query is not None:
        meta["QUERY_STRING"] = query
    return types.SimpleNamespace(path=path, META=meta, method="GET")


def only_key():
    return [k for k in CACHE.data if k.startswith("altb:api-guard:")][0]


CACHE = FakeCache()
M.cache = CACHE
mw = M.ApiGuardMiddleware(lambda r: Resp())

# 1 oddiy so'rov: headerlar qo'shiladi
r = mw(req("/api/license/mine/"))
assert r.status_code == 200
assert r.h["Cache-Control"] == "no-store" and r.h["X-Content-Type-Options"] == "nosniff"
assert r.h["Referrer-Policy"] == "no-referrer"
print("1 API security headers OK")

# 2 CF sarlavhasi soxtalashtiriladi -> hisob REMOTE_ADDR bo'yicha
CACHE.clear()
mw(req("/api/license/mine/", ip="10.0.0.1", cf="1.1.1.1"))
mw(req("/api/license/mine/", ip="10.0.0.1", cf="2.2.2.2"))
assert only_key().startswith("altb:api-guard:10.0.0.1:"), only_key()
assert CACHE.data[only_key()]["count"] == 2
print("2 spoofed CF-Connecting-IP ignored OK")

# 3 proxy ishonilmagan muhitda XFF ham e'tiborga olinmaydi
CACHE.clear()
mw(req("/api/license/mine/", ip="10.0.0.1", xff="8.8.8.8, 10.9.9.20"))
assert only_key().startswith("altb:api-guard:10.0.0.1:"), only_key()
print("3 untrusted XFF ignored OK")

# 4 proxy aniq yoqilganda XFF ning oxirgi qiymati ishonchli
CACHE.clear()
os.environ["TRUST_PROXY"] = "1"
mw(req("/api/license/mine/", ip="127.0.0.1", xff="8.8.8.8, 10.9.9.20"))
os.environ.pop("TRUST_PROXY", None)
assert only_key().startswith("altb:api-guard:10.9.9.20:"), only_key()
print("4 trusted XFF last value OK")

# 5 scanner yo'li generic 404 + noindex
CACHE.clear()
s = mw(req("/api/.env"))
assert s.status_code == 404 and s.h["X-Robots-Tag"] == "noindex, nofollow"
assert CACHE.data[only_key()]["score"] == 8
print("5 scanner path -> 404 + risk score OK")

# 6 risk score chegaradan o'tganda vaqtincha blok
for _ in range(7):
    mw(req("/api/wp-login.php"))
b = mw(req("/api/license/mine/"))
assert b.status_code == 429 and b.h["Retry-After"] == "600"
print("6 risk score block -> 429 OK")

# 7 oddiy flood limiti
CACHE.clear()
old = M.ApiGuardMiddleware.MAX_REQUESTS
M.ApiGuardMiddleware.MAX_REQUESTS = 2
mw(req("/api/license/mine/"))
mw(req("/api/license/mine/"))
f = mw(req("/api/license/mine/"))
assert f.status_code == 429
M.ApiGuardMiddleware.MAX_REQUESTS = old
print("7 flood limit -> 429 OK")

# 8 zararli scanner UA darhol rad etiladi
CACHE.clear()
m = mw(req("/api/license/mine/", ua="sqlmap/1.8"))
assert m.status_code == 429 and m.h["Retry-After"] == "600"
print("8 malicious UA -> 429 OK")

# 9 oddiy bot UA risk balli yig'adi (darhol blok emas)
CACHE.clear()
for _ in range(4):
    mw(req("/api/license/mine/", ua="python-requests/2.31"))
score = CACHE.data[only_key()]["score"]
assert score == 16, score
print("9 bot UA risk scoring OK")

# 10 SQLi/XSS pattern -> 404 + noindex (query string ham tekshiriladi)
CACHE.clear()
a = mw(req("/api/license/mine/", query="q=1%27%20OR%201%3D1"))
assert a.status_code == 404 and a.h["X-Robots-Tag"] == "noindex, nofollow"
assert CACHE.data[only_key()]["score"] == 12
print("10 attack pattern in query -> 404 + risk score OK")

print("LOCAL GUARD TESTS PASSED")
