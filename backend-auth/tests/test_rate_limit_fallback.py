"""Cache ishlamaganda rate limit fail-open bo'lmasligi kerak."""
import sys
import types
from stub_django import load_views

load_views()

import accounts.views as V


class BrokenCache:
    def get(self, key, default=None):
        raise RuntimeError("cache down")

    def set(self, key, value, timeout=None):
        raise RuntimeError("cache down")

    def incr(self, key):
        raise RuntimeError("cache down")


# Haqiqiy views._ratelimit_hit ishlatiladi, faqat cache moduli buziladi.
fake_mod = types.ModuleType("django.core.cache")
fake_mod.cache = BrokenCache()
sys.modules["django.core.cache"] = fake_mod
try:
    V._LOCAL_RL.clear()
    bucket = "test-fallback-" + str(id(V))
    results = [V._ratelimit_hit(bucket, 3, 60) for _ in range(4)]
    assert results == [False, False, False, True], results
    print("1 broken cache: first 3 requests pass, 4th is blocked       OK")

    other = [V._ratelimit_hit(bucket + "-other", 1, 60) for _ in range(2)]
    assert other == [False, True], other
    print("2 fallback buckets stay isolated                            OK")

    assert V._local_ratelimit_hit(bucket + "-expired", 1, -1) is False
    assert V._local_ratelimit_hit(bucket + "-expired", 1, -1) is False
    print("3 expired window resets the local counter                   OK")
finally:
    V._LOCAL_RL.clear()
    sys.modules.pop("django.core.cache", None)
