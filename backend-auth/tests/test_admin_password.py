"""Admin paroli: oddiy matn va Django hash mosligi."""
import os
import sys
import types
from unittest import mock

from stub_django import load_views

load_views()
os.environ.pop("TRUST_CLOUDFLARE", None)
os.environ.pop("TRUST_PROXY", None)
os.environ.pop("RENDER", None)

from accounts import admin_api as A

# 1 oddiy parol: to'g'ri / noto'g'ri
assert A.password_matches("salom12@", "salom12@") is True
assert A.password_matches("boshqa", "salom12@") is False
assert A.password_matches("x", "") is False
print("1 plain password compare OK")

# 2 hash ko'rinishida Django check_password chaqiriladi
hashers = types.ModuleType("django.contrib.auth.hashers")
hashers.check_password = lambda raw, encoded: raw == "to'g'ri" and encoded.startswith("pbkdf2_")
with mock.patch.dict(sys.modules, {"django.contrib.auth.hashers": hashers}):
    assert A.password_matches("to'g'ri", "pbkdf2_sha256$600000$abc$xyz") is True
    assert A.password_matches("noto'g'ri", "pbkdf2_sha256$600000$abc$xyz") is False
print("2 hashed password via check_password OK")

# 3 kutubxona yo'q bo'lsa fail-closed (hech kim kira olmaydi)
with mock.patch.dict(sys.modules, {"django.contrib.auth.hashers": None}):
    assert A.password_matches("to'g'ri", "pbkdf2_sha256$600000$abc$xyz") is False
print("3 missing hasher -> fail-closed OK")

# 4 hammasi bo'sh bo'lsa ham rad etiladi
assert A.password_matches("", None) is False
print("4 empty expected -> denied OK")

print("ADMIN PASSWORD TESTS PASSED")
