"""Email tasdiqlash kodlari kriptografik tasodifiy bo'lishi shart."""
import os
import re
import secrets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(ROOT, "accounts", "models.py"), encoding="utf-8").read()

# Real generate_code() tanasidagi return ifodasini olib, haqiqatan ishga tushiramiz.
m = re.search(r"def generate_code\(\):.*?return (.+)", src, re.S)
assert m, "generate_code not found"
expr = m.group(1).strip().splitlines()[0]
assert "random." not in expr, "predictable PRNG still used: " + expr
assert "secrets." in expr, "cryptographic randomness missing: " + expr
values = [eval(expr, {"secrets": secrets}) for _ in range(500)]
assert all(re.fullmatch(r"[1-9]\d{5}", v) for v in values), values[:5]
assert len(set(values)) > 480, "codes are not spread over the space"
print("1 verification codes use secrets and stay 6 digits          OK")

assert "return str(random.randint(100000, 999999))" not in src
print("2 Mersenne Twister code generation is gone                  OK")
