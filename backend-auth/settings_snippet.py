# jprq — settings.py'ga qo'shiladigan email sozlamalari
# -------------------------------------------------------
# Bu qism Gmail orqali HAQIQIY email yuborish uchun kerak.

# 1-USUL: Gmail SMTP (tez sinash uchun, lekin kunlik limit bor — ~500 email/kun)
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = "sening.email@gmail.com"          # o'zingning Gmail manzilingni yoz
EMAIL_HOST_PASSWORD = "xxxx xxxx xxxx xxxx"          # oddiy Gmail parol EMAS — pastga qara
DEFAULT_FROM_EMAIL = "ALTB <sening.email@gmail.com>"

# --------------------------------------------------------
# MUHIM: Gmail oddiy parol bilan ishlamaydi.
# "App Password" (ilova paroli) yaratishing kerak:
#
#   1. https://myaccount.google.com/security ga kir
#   2. "2-Step Verification"ni yoq (agar yoqilmagan bo'lsa)
#   3. "App passwords" bo'limiga kir
#   4. Yangi app password yarat (nomi: "jprq")
#   5. Google senga 16 xonali kod beradi (masalan: "abcd efgh ijkl mnop")
#   6. Shu kodni EMAIL_HOST_PASSWORD ga qo'y (probellar bilan yoki bo'lsa ham bo'ladi)
#
# Bu parolni HECH QACHON kodga to'g'ridan-to'g'ri yozma — .env faylida saqla:
#
#   EMAIL_HOST_USER=sening.email@gmail.com
#   EMAIL_HOST_PASSWORD=abcd efgh ijkl mnop
#
# va settings.py'da:
#
#   import os
#   EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER")
#   EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD")
# --------------------------------------------------------

# 2-USUL (tavsiya etiladi — production uchun): SendGrid / Resend / Mailgun
# Bular Gmail'dan ko'proq email yuborish imkonini beradi va "jprq2" kabi
# o'z domeningdan (masalan no-reply@altb.dev) yuborish imkonini beradi.
#
# Masalan Resend bilan (bepul tarifi bor, sozlash oson):
#
#   EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
#   EMAIL_HOST = "smtp.resend.com"
#   EMAIL_PORT = 587
#   EMAIL_USE_TLS = True
#   EMAIL_HOST_USER = "resend"
#   EMAIL_HOST_PASSWORD = os.environ.get("RESEND_API_KEY")
#   DEFAULT_FROM_EMAIL = "ALTB <no-reply@altb.dev>"   # o'z domeningni tasdiqlashing kerak
