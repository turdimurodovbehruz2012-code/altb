"""Phishing/IDN domen qoidalari uchun qo'shimcha testlar."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from stub_django import load_views

load_views()
from accounts import subdomains as S

# 1 oddiy domen ruxsat etiladi
assert S.check_custom_domain("my-site.uz", "altb.bbroot.com") == (True, "")
print("1 normal custom domain OK")

# 2 punycode / homograph domen bloklanadi
assert S.check_custom_domain("xn--paypal-gl0a.com", "altb.bbroot.com") == (False, "blocked")
assert S.check_custom_domain("xn--80ak6aa92e.com", "altb.bbroot.com") == (False, "blocked")
print("2 IDN/punycode homograph blocked OK")

# 3 brend nomi domainsiz ham bloklanadi
assert S.check_custom_domain("login-paypal.example.com", "altb.bbroot.com") == (False, "blocked")
print("3 brand substring blocked OK")

# 4 bizning suffix ichidagi domen rad etiladi
assert S.check_custom_domain("evil.altb.bbroot.com", "altb.bbroot.com") == (False, "invalid_domain")
print("4 own-suffix domain rejected OK")

# 5 tasodifiy nom har doim ruxsat etiladi
for _ in range(50):
    ok, code = S.check_name(S.random_name())
    assert ok and not code, (ok, code)
print("5 random names valid OK")

print("SUBDOMAIN HARDENING TESTS PASSED")
