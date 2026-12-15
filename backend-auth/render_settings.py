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
    GOOGLE_CLIENT_ID = _os.environ.get("GOOGLE_CLIENT_ID")
    # Relay server (altb-relay) shu kalit bilan /api/tunnel/* ga murojaat qiladi. Ikkala serverda bir xil.
    RELAY_API_KEY = _os.environ.get("RELAY_API_KEY")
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

    # CORS — veb-sahifa (Netlify) backend'ga murojaat qila olishi uchun
    if "corsheaders" not in INSTALLED_APPS:
        INSTALLED_APPS.append("corsheaders")
    if "corsheaders.middleware.CorsMiddleware" not in MIDDLEWARE:
        MIDDLEWARE.insert(0, "corsheaders.middleware.CorsMiddleware")
    CORS_ALLOWED_ORIGINS = [
        o for o in _os.environ.get(
            "CORS_ORIGINS", "https://jprq-frontend.vercel.app,https://altb-project.vercel.app,https://steady-gnome-747a0f.netlify.app"
        ).split(",") if o
    ]

    # HTTPS / cookie xavfsizligi (Render proxy orqali keladi)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = _os.environ.get("SECURE_SSL_REDIRECT", "true").lower() == "true"
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # HSTS ataylab o'chiq (qaytarish qiyin). Hammasi ishlagach yoqing: SECURE_HSTS_SECONDS=31536000
    SECURE_HSTS_SECONDS = int(_os.environ.get("SECURE_HSTS_SECONDS", "0"))
# <<< ALTB-PRODUCTION-BLOCK <<<
