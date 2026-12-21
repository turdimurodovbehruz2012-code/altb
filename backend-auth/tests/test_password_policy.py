"""Parol siyosati: Django validatorlari yoqilgan bo'lishi shart."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
settings = open(os.path.join(ROOT, "backend-auth", "jprqbackend", "settings.py"), encoding="utf-8").read()

assert "AUTH_PASSWORD_VALIDATORS" in settings
for name in [
    "UserAttributeSimilarityValidator",
    "MinimumLengthValidator",
    "CommonPasswordValidator",
    "NumericPasswordValidator",
]:
    assert name in settings, "missing password validator: " + name

print("AUTH_PASSWORD_VALIDATORS: 4 ta validator yoqilgan OK")
print("PASSWORD POLICY TESTS PASSED")
