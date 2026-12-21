import sys, threading
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from stub_django import load_views, settings
load_views()
from accounts import admin_api as A
settings.ADMIN_API_KEY = "right-key"
A._ADMIN_RL.clear()
A._ADMIN_RL_LOCK = threading.Lock()

# stub cache MagicMock bo'lgani uchun uning add() doimo muvaffaqiyatli bo'lib,
# hisoblagich ishlamaydi -> haqiqiy cache xatosini simulyatsiya qilamiz.
def boom(*a, **k):
    raise RuntimeError("cache down")
A.cache.get = boom
A.cache.add = boom
A.cache.incr = boom
A.cache.set = boom

def req(ip="1.2.3.4", key="right-key"):
    return type("R", (), {"headers": {"X-Admin-Key": key}, "META": {"REMOTE_ADDR": ip}})()

for i in range(120):
    assert A._denied(req()) is None, i
r = A._denied(req())
assert r is not None and r.status_code == 429 and r.headers["Retry-After"] == "60"
print("admin API local-fallback IP rate limit after 120 requests OK")

A._ADMIN_RL.clear()
assert A._denied(req(ip="5.6.7.8")) is None
print("different IP has its own bucket OK")
print("ADMIN API RATE LIMIT TESTS PASSED")
