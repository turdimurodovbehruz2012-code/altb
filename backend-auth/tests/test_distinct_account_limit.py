"""Bitta IP'dan ko'p turli account sinash (email bomb / stuffing) himoyasi."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from stub_django import load_views  # noqa: E402

views = load_views()
import django.core.cache as dc  # noqa: E402


class FakeCache:
    def __init__(self):
        self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value, timeout=None):
        self.data[key] = value


class BrokenCache:
    def get(self, key, default=None):
        raise RuntimeError("cache down")

    def set(self, key, value, timeout=None):
        raise RuntimeError("cache down")


BUCKET = "sendcode-emails:1.2.3.4"
dc.cache = FakeCache()

# 1 - 10 tagacha turli email o'tadi, 11-chi rad etiladi
for i in range(10):
    assert views._distinct_account_hit(BUCKET, f"u{i}@x.co", 10, 600) is False
assert views._distinct_account_hit(BUCKET, "u10@x.co", 10, 600) is True
print("1 10 turli account chegarasi, 11-chi blok                     OK")

# 2 - bir xil email qayta-qayta yuborilsa hisoblanmaydi
dc.cache = FakeCache()
for _ in range(20):
    assert views._distinct_account_hit(BUCKET, "same@x.co", 10, 600) is False
assert views._distinct_account_hit(BUCKET, "other@x.co", 10, 600) is False
print("2 takroriy email hisobga kirmaydi                             OK")

# 3 - bo'sh qiymat hisobga kirmaydi
dc.cache = FakeCache()
for _ in range(30):
    assert views._distinct_account_hit(BUCKET, "", 10, 600) is False
print("3 bo'sh qiymat hisobga kirmaydi                               OK")

# 4 - cache ishlamasa xizmat to'xtamaydi (boshqa limitlar ishda)
dc.cache = BrokenCache()
assert views._distinct_account_hit(BUCKET, "a@x.co", 10, 600) is False
print("4 cache xatosi fail-open (xizmat to'xtamaydi)                 OK")

# 5 - send_code va verify_code da ishlatilgan
src = open(os.path.join(os.path.dirname(HERE), "accounts", "views.py"), encoding="utf-8").read()
assert src.count("_distinct_account_hit(f\"sendcode-emails:") == 1
assert src.count("_distinct_account_hit(f\"verify-emails:") == 1
print("5 ikki sezgir endpointga ulangan                             OK")

print("ALL 5 DISTINCT ACCOUNT CHECKS PASSED")
