"""TOTP modestining RFC 6238 mosligi va qo'shimcha tekshiruvlari."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from accounts import totp

# RFC 6238 Appendix B test vektorlari (HMAC-SHA1, 8 xonali -> biz 6 xonali olamiz)
VEC = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
]
SECRET = "12345678901234567890"  # RFC dagi ASCII secret (base32 emas) -> _key uni o'qiy olmaydi

# RFC secret ASCII bo'lgani uchun base32 ko'rinishiga o'tkazamiz.
B32 = __import__("base64").b32encode(SECRET.encode("ascii")).decode("ascii")
for t, full in VEC:
    assert totp.code_at(B32, t) == full[-6:], (t, totp.code_at(B32, t), full[-6:])
print("1 RFC 6238 test vektorlari (6 xonali) mos                  OK")

code = totp.code_at(B32)
assert totp.verify(code, B32)
assert totp.verify(code, B32, t=__import__("time").time() + 25)   # keyinri qadam oynasida
assert not totp.verify(code, B32, window=0, t=__import__("time").time() + 40)
print("2 ±1 qadam oynasi ishlaydi                                  OK")

for bad in ("", "12345", "1234567", "abcdef", None, "0000000"):
    assert not totp.verify(bad, B32), bad
print("3 noto'g'ri formatli kodlar rad etiladi                     OK")

assert not totp.verify("000000", B32, t=1000000000) or totp.code_at(B32, 1000000000) == "000000"
assert not totp.verify(totp.code_at(B32, 1000), "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
print("4 noto'g'ri kod / noto'g'ri sekret rad etiladi              OK")

s = totp.new_secret()
assert len(s) == 32 and s.isalnum() and s.upper() == s
assert totp.verify(totp.code_at(s), s)
assert "secret=" + s in totp.otpauth_uri(s)
print("5 yangi sekret va otpauth URI yaratiladi                    OK")

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
panel = open(os.path.join(root, "admin_panel", "index.html"), encoding="utf-8").read()
assert 'id="totpInput"' in panel and "totp:" in panel
api = open(os.path.join(root, "accounts", "admin_api.py"), encoding="utf-8").read()
assert "ADMIN_TOTP_SECRET" in api and "totp_verify" in api
print("6 admin panel va login API TOTP ni q olaydi                  OK")
