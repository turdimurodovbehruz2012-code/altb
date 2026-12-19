"""REDIS_URL bo'lsa rate-limit distribyutlangan, bo'lmasa eski lokal holat."""
import importlib
import os
import sys

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

os.environ.pop("RENDER", None)
os.environ.pop("REDIS_URL", None)

s = importlib.import_module("jprqbackend.settings")

# 1 - default: lokal cache, mavjud deployment'lar buzilmaydi
backend = s.CACHES["default"]["BACKEND"]
assert backend.endswith("LocMemCache"), backend
print("1 REDIS_URL yo'q -> LocMemCache (backward-compatible)          OK")

# 2 - audit logger stdout'ga, faqat JSON xabar bilan
log = s.LOGGING
assert log["loggers"]["security.audit"]["propagate"] is False
assert "audit_console" in log["loggers"]["security.audit"]["handlers"]
assert log["handlers"]["audit_console"]["stream"] == "ext://sys.stdout"
assert log["formatters"]["altb_audit"]["format"] == "%(message)s"
assert s.DATA_UPLOAD_MAX_MEMORY_SIZE == 262144
assert s.FILE_UPLOAD_MAX_MEMORY_SIZE == s.DATA_UPLOAD_MAX_MEMORY_SIZE
print("2 audit logger stdout'ga, upload limit 256 KB                  OK")

# 3 - REDIS_URL berilsa: distribyutlangan Redis cache ishlaydi
os.environ["REDIS_URL"] = "rediss://user:pass@redis.example:6380/0"
s = importlib.reload(s)
backend = s.CACHES["default"]["BACKEND"]
assert backend.endswith("RedisCache"), backend
assert s.CACHES["default"]["LOCATION"].startswith("rediss://")
assert s.CACHES["default"]["KEY_PREFIX"] == "altb"
assert s.CACHES["default"]["OPTIONS"]["socket_timeout"] == 2
assert s.CACHES["default"]["OPTIONS"]["socket_connect_timeout"] == 2
print("3 REDIS_URL bor -> RedisCache (umumiy rate-limit holati)      OK")

# 4 - redis paketi requirements'da bor (Render o'rnatadi)
req = open(os.path.join(BACKEND, "requirements.txt"), encoding="utf-8").read()
assert any(line.strip().lower().startswith("redis") for line in req.splitlines())
print("4 redis dependenciyasi e'lon qilingan                         OK")

os.environ.pop("REDIS_URL", None)
importlib.reload(s)
print("ALL 4 DISTRIBUTED CACHE CHECKS PASSED")
