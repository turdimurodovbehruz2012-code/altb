"""python deploy/totp_setup.py — ADMIN_TOTP_SECRET uchun yangi sekret yaratadi.

Sekret faqat sizning terminalingizda chop etiladi. Uni Render > altb-backend >
Environment > ADMIN_TOTP_SECRET ga kiriting va authenticator ilovasiga URI'ni
skanerlang. Ikkinchi faktor faqat sekret env'da bo'lgandagina talab qilinadi.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend-auth"))

from accounts.totp import new_secret, otpauth_uri  # noqa: E402

secret = new_secret()
print("1) Render env ga kiriting:")
print("   ADMIN_TOTP_SECRET=" + secret)
print("2) Authenticator ilovasiga qo'shish uchun URI:")
print("   " + otpauth_uri(secret))
print("3) Admin login endi password + 6 xonali kod talab qiladi.")
print("Eslatma: sekretni saqlang — yo'qolsa login qilib bo'lmaydi (yangi sekret yaratish kerak).")
