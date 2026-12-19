"""Cookie xavfsizligi istalgan HTTPS deploy'da ham yoqilishi shart.

settings.py ni turli muhit o'zgaruvchilari bilan qayta bajarib, natijani tekshiramiz.
"""
import os
import runpy
import sys
from unittest import mock

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS = os.path.join(BACKEND, "jprqbackend", "settings.py")


def load(**env):
    keys = ("DEBUG", "RENDER", "SESSION_COOKIE_SECURE", "SESSION_IDLE_SECONDS", "REDIS_URL")
    clean = {k: os.environ.pop(k, None) for k in keys}
    try:
        with mock.patch.dict(os.environ, env, clear=False):
            return runpy.run_path(SETTINGS)
    finally:
        for key, value in clean.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


passed = 0


def check(cond, label):
    global passed
    assert cond, label
    passed += 1
    print("  ok  " + label)


# Lokal HTTP (DEBUG=1): Secure o'chik bo'lishi kerak, aks holda login ishlamaydi.
dev = load(DEBUG="true")
check(dev["SESSION_COOKIE_SECURE"] is False, "lokal DEBUG=1 da SESSION_COOKIE_SECURE o'chik")
check(dev["CSRF_COOKIE_SECURE"] is False, "lokal DEBUG=1 da CSRF_COOKIE_SECURE o'chik")

# HTTPS muhit (DEBUG=0): cookie'lar faqat HTTPS orqali yuboriladi.
prod = load(DEBUG="false")
check(prod["SESSION_COOKIE_SECURE"] is True, "DEBUG=0 da SESSION_COOKIE_SECURE yoqilgan (faqat Render emas)")
check(prod["CSRF_COOKIE_SECURE"] is True, "DEBUG=0 da CSRF_COOKIE_SECURE yoqilgan")

# Majburiy env bilan lokal ham himoyalangan bo'lishi mumkin.
forced = load(DEBUG="true", SESSION_COOKIE_SECURE="true")
check(forced["SESSION_COOKIE_SECURE"] is True, "SESSION_COOKIE_SECURE=true bilan lokal ham himoyalangan")

# Idle timeout va HTTP-only/SameSite saqlanadi.
check(prod["SESSION_COOKIE_AGE"] == 1800, "sessiya 30 daqiqalik idle timeout")
check(prod["SESSION_SAVE_EVERY_REQUEST"] is True, "faol foydalanuvchi sessiyasi yangilanadi")
check(prod["SESSION_EXPIRE_AT_BROWSER_CLOSE"] is True, "sessiya brauzer yopilganda tugaydi")
check(prod["SESSION_COOKIE_HTTPONLY"] is True and prod["SESSION_COOKIE_SAMESITE"] == "Lax", "HttpOnly + SameSite=Lax saqlanadi")
check(prod["CSRF_COOKIE_SAMESITE"] == "Lax", "CSRF cookie SameSite=Lax")

print(f"\n{passed} ta session cookie tekshiruvi o'tdi")
