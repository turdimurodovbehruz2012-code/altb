"""
ALTB backend sozlamalari.

Lokal ishga tushirish:
    python manage.py migrate
    python manage.py runserver

Production (Render): faylning eng oxiridagi ALTB-PRODUCTION-BLOCK ishlaydi va
qiymatlarni muhit o'zgaruvchilaridan oladi. Hech narsa qo'lda o'zgartirish shart emas.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# .env faylini (agar bo'lsa) o'qiymiz — lokal qulaylik uchun
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except Exception:
    pass


# ------------------------------------------------------------------ asosiy
SECRET_KEY = os.environ.get(
    "SECRET_KEY", "dev-only-insecure-key-change-me-in-production"
)
DEBUG = os.environ.get("DEBUG", "true").lower() == "true"

ALLOWED_HOSTS = [h for h in os.environ.get("ALLOWED_HOSTS", "*").split(",") if h]
if DEBUG:
    ALLOWED_HOSTS = ["*"]


# ------------------------------------------------------------------ ilovalar
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "accounts",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "accounts.middleware.BaselineSecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.ApiGuardMiddleware",
    "accounts.middleware.ApiNoStoreMiddleware",
]

# WhiteNoise faqat mahalliy muhitda ham statik fayllarni bersin
try:
    import whitenoise  # noqa: F401
except ImportError:
    MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]

ROOT_URLCONF = "jprqbackend.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "jprqbackend.wsgi.application"
ASGI_APPLICATION = "jprqbackend.asgi.application"


# ------------------------------------------------------------------ baza
# Lokal: sqlite (db.sqlite3). Prod (Render): quyidagi ALTB-PRODUCTION-BLOCK
# DATABASE_URL (Postgres/Neon) ga almashtiradi.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# ------------------------------------------------------------------ parollar
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ------------------------------------------------------------------ i18n
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# ------------------------------------------------------------------ statik
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------ xavfsizlik (asosiy)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
# Secure flag faqat Render blokida emas, istalgan HTTPS deploy'da yoqilishi kerak.
# "auto": DEBUG=1 lokal HTTP'da o'chik, aks holda yoqilgan. Env bilan majburan boshqarish mumkin.
_SECURE_COOKIES = os.environ.get("SESSION_COOKIE_SECURE", "auto").strip().lower()
if _SECURE_COOKIES == "auto":
    _SECURE_COOKIES = "false" if DEBUG else "true"
_SESSION_SECURE = _SECURE_COOKIES in ("1", "true", "yes")
SESSION_COOKIE_SECURE = _SESSION_SECURE
CSRF_COOKIE_SECURE = _SESSION_SECURE
# 30 daqiqalik idle timeout: faol foydalanuvchi har so'rovda muddatni yangilaydi.
SESSION_COOKIE_AGE = int(os.environ.get("SESSION_IDLE_SECONDS", "1800"))
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024  # 2 MB (API JSON uchun yetarli)
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000
SILENCED_SYSTEM_CHECKS = ["security.W004"]  # HSTS prod blokda env bilan boshqariladi

# --- cache (login/claim rate-limit ishlashi uchun)
# REDIS_URL berilsa: barcha instansiyalar bitta rate-limit holatini ishlatadi
# (distribyutlangan himoya). Berilmasa: eski xatti-harakat saqlanadi (lokal).
# Katta payload bilan memory exhaustion himoyasi (middleware bilan bir xil qiymat).
DATA_UPLOAD_MAX_MEMORY_SIZE = int(os.environ.get("ALTB_API_MAX_BODY", "262144"))
FILE_UPLOAD_MAX_MEMORY_SIZE = DATA_UPLOAD_MAX_MEMORY_SIZE

REDIS_URL = os.environ.get("REDIS_URL", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {"socket_connect_timeout": 2, "socket_timeout": 2},
            "KEY_PREFIX": "altb",
            "TIMEOUT": 300,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "altb-local",
        }
    }


# --- xavfsizlik audit logi (JSON, maxfiy qiymatlarsiz) ---
# Render stdout'ga yoziladi; AUDIT_LOG_FILE berilsa qo'shimcha faylga ham.
AUDIT_LOG_FILE = os.environ.get("AUDIT_LOG_FILE", "").strip()
_AUDIT_HANDLERS = {
    "audit_console": {
        "class": "logging.StreamHandler",
        "stream": "ext://sys.stdout",
        "formatter": "altb_audit",
    }
}
if AUDIT_LOG_FILE:
    _AUDIT_HANDLERS["audit_file"] = {
        "class": "logging.FileHandler",
        "filename": AUDIT_LOG_FILE,
        "formatter": "altb_audit",
        "encoding": "utf-8",
    }
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"altb_audit": {"format": "%(message)s"}},
    "handlers": _AUDIT_HANDLERS,
    "loggers": {
        "security.audit": {
            "handlers": list(_AUDIT_HANDLERS.keys()),
            "level": "INFO",
            "propagate": False,
        }
    },
}


# ------------------------------------------------------------------ ALTB
ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
ADMIN_SESSION_MAX_AGE = int(os.environ.get("ADMIN_SESSION_MAX_AGE", "43200"))   # 12 soat
# Ixtiyoriy TOTP 2FA: base32 sekret. Bo'sh bolsa 2FA ochik (backward-compatible).
ADMIN_TOTP_SECRET = os.environ.get("ADMIN_TOTP_SECRET", "").strip()
RELAY_API_KEY = os.environ.get("RELAY_API_KEY")
RELAY_REQUIRE_SIGNATURE = os.environ.get("RELAY_REQUIRE_SIGNATURE", "false").lower() == "true"
# Optional: when set, requests must include matching X-Altb-Origin (Cloudflare Transform Rule).
# Protects against direct origin bypass. Leave empty until the secret is active on both sides.
ORIGIN_SECRET = os.environ.get("ORIGIN_SECRET", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID")
ALTB_PUBLIC_DOMAIN = os.environ.get("ALTB_PUBLIC_DOMAIN", "altb.bbroot.com")
# Foydalanuvchi tanlashi mumkin bo'lgan suffixlar (vergul bilan). Birinchisi sukut bo'yicha.
ALTB_PUBLIC_DOMAINS = os.environ.get("ALTB_PUBLIC_DOMAINS", "")


# ------------------------------------------------------------------ email
# EMAIL_HOST_USER berilmasa — kodlar konsolga chiqadi (lokal qulaylik).
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD")
DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL", EMAIL_HOST_USER or "ALTB <no-reply@altb.dev>"
)
if EMAIL_HOST_USER:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.gmail.com")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    # Ba'zi provayderlar 465-portda SSL talab qiladi; TLS va SSL birga bo'lmaydi.
    _email_ssl = os.environ.get("EMAIL_USE_SSL", "false").lower() == "true"
    EMAIL_USE_SSL = _email_ssl
    EMAIL_USE_TLS = (not _email_ssl) and os.environ.get("EMAIL_USE_TLS", "true").lower() == "true"
    # SMTP osilib qolsa, so'rov Render timeout'igacha kutmasin.
    EMAIL_TIMEOUT = int(os.environ.get("EMAIL_TIMEOUT", "15"))
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Render Free SMTP portlarini (25/465/587) bloklaydi. Shu sabab HTTPS API
# provayderlari qo'llab-quvvatlanadi: EMAIL_PROVIDER=brevo|resend|sendgrid.
# EMAIL_PROVIDER bo'sh bo'lsa, mavjud API kalitiga qarab avtomatik tanlanadi.
EMAIL_PROVIDER = os.environ.get("EMAIL_PROVIDER", "")
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
BREVO_SENDER_EMAIL = os.environ.get("BREVO_SENDER_EMAIL", "")
BREVO_SENDER_NAME = os.environ.get("BREVO_SENDER_NAME", "ALTB")
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
RESEND_FROM = os.environ.get("RESEND_FROM", "")
SENDGRID_API_KEY = os.environ.get("SENDGRID_API_KEY", "")
SENDGRID_FROM = os.environ.get("SENDGRID_FROM", "")

# Demo rejimi: SMTP sozlanmagan bo'lsa, tasdiqlash kodini API javobida qaytarish.
# XAVFSIZLIK: kod faqat ALTB_DEMO_EMAILS ro'yxatidagi emaillarga qaytariladi.
# Ro'yxat bo'sh bo'lsa — hech kimga qaytarilmaydi (fail-closed).
ALTB_DEMO_CODE = os.environ.get("ALTB_DEMO_CODE", "false").lower() == "true"
ALTB_DEMO_EMAILS = [
    e.strip().lower()
    for e in os.environ.get("ALTB_DEMO_EMAILS", "").split(",")
    if e.strip()
]
# Admin panelga noto'g'ri parol urinishlari limiti (IP bo'yicha).
ADMIN_LOGIN_MAX_FAILS = int(os.environ.get("ADMIN_LOGIN_MAX_FAILS", "5"))
ADMIN_LOGIN_WINDOW_SECONDS = int(os.environ.get("ADMIN_LOGIN_WINDOW_SECONDS", "900"))
# Bitta email soatiga nechta tunnel claim qilishi mumkin (suiiste'mol himoyasi).
CLAIM_MAX_PER_HOUR = int(os.environ.get("CLAIM_MAX_PER_HOUR", "120"))
# Bitta IP (relay/so'rov IP) soatiga nechta claim qilishi mumkin (nom-fermaga qarshi).
CLAIM_IP_MAX_PER_HOUR = int(os.environ.get("CLAIM_IP_MAX_PER_HOUR", "120"))
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"


# ------------------------------------------------------------------ CORS
CORS_ALLOWED_ORIGINS = [
    o
    for o in os.environ.get(
        "CORS_ORIGINS",
        "https://altb-project.vercel.app,"
        "http://localhost:8000,"
        "http://127.0.0.1:8000",
    ).split(",")
    if o
]
CORS_ALLOW_ALL_ORIGINS = DEBUG


# >>> ALTB-PRODUCTION-BLOCK (Render) >>>
# Shu blokni jprqbackend/settings.py ning ENG OXIRIGA qo'shing (o'zgartirmasdan).
# Lokal ishlaganda (RENDER o'zgaruvchisi yo'q) bu blok HECH NARSANI o'zgartirmaydi.
import os as _os

_ON_RENDER = bool(_os.environ.get("RENDER"))   # Render buni avtomatik o'rnatadi

if _ON_RENDER:
    DEBUG = False
    SECRET_KEY = _os.environ["SECRET_KEY"]                 # yo'q bo'lsa — ochiq xato
    ADMIN_API_KEY = _os.environ.get("ADMIN_API_KEY")
    ADMIN_PASSWORD = _os.environ.get("ADMIN_PASSWORD", "")
    ADMIN_SESSION_MAX_AGE = int(_os.environ.get("ADMIN_SESSION_MAX_AGE", "43200"))
    ADMIN_TOTP_SECRET = _os.environ.get("ADMIN_TOTP_SECRET", "").strip()
    GOOGLE_CLIENT_ID = _os.environ.get("GOOGLE_CLIENT_ID")
    # Relay server (altb-relay) shu kalit bilan /api/tunnel/* ga murojaat qiladi. Ikkala serverda bir xil.
    RELAY_API_KEY = _os.environ.get("RELAY_API_KEY")
    RELAY_REQUIRE_SIGNATURE = _os.environ.get("RELAY_REQUIRE_SIGNATURE", "false").lower() == "true"
    ORIGIN_SECRET = _os.environ.get("ORIGIN_SECRET", "")
    ALTB_PUBLIC_DOMAIN = _os.environ.get("ALTB_PUBLIC_DOMAIN", "altb.bbroot.com")
    ALTB_PUBLIC_DOMAINS = _os.environ.get("ALTB_PUBLIC_DOMAINS", "")
    ALTB_DEMO_EMAILS = [
        e.strip().lower()
        for e in _os.environ.get("ALTB_DEMO_EMAILS", "").split(",")
        if e.strip()
    ]
    ADMIN_LOGIN_MAX_FAILS = int(_os.environ.get("ADMIN_LOGIN_MAX_FAILS", "5"))
    ADMIN_LOGIN_WINDOW_SECONDS = int(_os.environ.get("ADMIN_LOGIN_WINDOW_SECONDS", "900"))
    CLAIM_MAX_PER_HOUR = int(_os.environ.get("CLAIM_MAX_PER_HOUR", "120"))
    CLAIM_IP_MAX_PER_HOUR = int(_os.environ.get("CLAIM_IP_MAX_PER_HOUR", "120"))

    _host = _os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    ALLOWED_HOSTS = ([_host] if _host else []) + [
        h for h in _os.environ.get("EXTRA_ALLOWED_HOSTS", "").split(",") if h
    ]
    CSRF_TRUSTED_ORIGINS = ["https://" + h for h in ALLOWED_HOSTS]

    import dj_database_url
    DATABASES = {
        "default": dj_database_url.parse(
            _os.environ["DATABASE_URL"],                   # yo'q bo'lsa — ochiq xato
            conn_max_age=600,
            ssl_require=_os.environ.get("DB_SSL_REQUIRE", "true").lower() == "true",
        )
    }

    # Static fayllar (admin uchun) — WhiteNoise
    if "whitenoise.middleware.WhiteNoiseMiddleware" not in MIDDLEWARE:
        MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    STATIC_ROOT = BASE_DIR / "staticfiles"
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
    }

    # CORS — veb-sahifa (Vercel) backend'ga murojaat qila olishi uchun
    if "corsheaders" not in INSTALLED_APPS:
        INSTALLED_APPS.append("corsheaders")
    if "corsheaders.middleware.CorsMiddleware" not in MIDDLEWARE:
        MIDDLEWARE.insert(0, "corsheaders.middleware.CorsMiddleware")
    CORS_ALLOW_ALL_ORIGINS = False
    CORS_ALLOWED_ORIGINS = [
        o for o in _os.environ.get(
            "CORS_ORIGINS",
            "https://altb-project.vercel.app",
        ).split(",") if o
    ]

    # HTTPS / cookie xavfsizligi (Render proxy orqali keladi)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = _os.environ.get("SECURE_SSL_REDIRECT", "true").lower() == "true"
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # HSTS: bir yil, subdomenlar bilan. Preload'ga qo'shilmagan (qaytarish osonroq).
    SECURE_HSTS_SECONDS = int(_os.environ.get("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_REFERRER_POLICY = "same-origin"
    SESSION_COOKIE_SAMESITE = "Lax"
    CSRF_COOKIE_SAMESITE = "Lax"
# <<< ALTB-PRODUCTION-BLOCK <<<
