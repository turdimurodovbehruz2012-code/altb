import os, sys, types
from pathlib import Path
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "..", "render_settings.py"), encoding="utf-8").read()

class _Db(types.ModuleType):
    def parse(self, url, conn_max_age=0, ssl_require=False):
        return {"URL": url, "CONN_MAX_AGE": conn_max_age, "SSL": ssl_require}
sys.modules["dj_database_url"] = _Db("dj_database_url")

KEYS = ("RENDER","SECRET_KEY","DATABASE_URL","RENDER_EXTERNAL_HOSTNAME","EXTRA_ALLOWED_HOSTS",
        "ADMIN_API_KEY","GOOGLE_CLIENT_ID","CORS_ORIGINS","DB_SSL_REQUIRE","SECURE_SSL_REDIRECT","SECURE_HSTS_SECONDS")

def fresh():
    return {"BASE_DIR": Path("/srv/app"), "DEBUG": True, "ALLOWED_HOSTS": ["*"],
            "MIDDLEWARE": ["django.middleware.security.SecurityMiddleware",
                           "django.contrib.sessions.middleware.SessionMiddleware"],
            "INSTALLED_APPS": ["django.contrib.auth"], "DATABASES": {"default": {"ENGINE": "sqlite"}}}

def run(env, ns=None):
    ns = ns if ns is not None else fresh()
    saved = dict(os.environ)
    for k in KEYS: os.environ.pop(k, None)
    os.environ.update(env)
    try: exec(compile(SRC, "render_settings.py", "exec"), ns)
    finally: os.environ.clear(); os.environ.update(saved)
    return ns

# a) local dev must be untouched
ns = run({})
assert ns["DEBUG"] is True and ns["ALLOWED_HOSTS"] == ["*"]
assert ns["DATABASES"]["default"]["ENGINE"] == "sqlite" and len(ns["MIDDLEWARE"]) == 2
assert "SESSION_COOKIE_SECURE" not in ns and "CORS_ALLOWED_ORIGINS" not in ns
print("a local development: block changes NOTHING                 OK")

PROD = {"RENDER": "true", "SECRET_KEY": "s3cret", "DATABASE_URL": "postgres://u:p@h/db",
        "RENDER_EXTERNAL_HOSTNAME": "altb-backend.onrender.com", "ADMIN_API_KEY": "k", "GOOGLE_CLIENT_ID": "cid"}

# b) production
ns = run(PROD)
assert ns["DEBUG"] is False and ns["SECRET_KEY"] == "s3cret"
assert ns["ALLOWED_HOSTS"] == ["altb-backend.onrender.com"]
assert ns["CSRF_TRUSTED_ORIGINS"] == ["https://altb-backend.onrender.com"]
assert ns["DATABASES"]["default"] == {"URL": "postgres://u:p@h/db", "CONN_MAX_AGE": 600, "SSL": True}
mw = ns["MIDDLEWARE"]
assert mw[0] == "corsheaders.middleware.CorsMiddleware"
assert mw.index("whitenoise.middleware.WhiteNoiseMiddleware") == mw.index("django.middleware.security.SecurityMiddleware") + 1
assert "corsheaders" in ns["INSTALLED_APPS"]
assert ns["SESSION_COOKIE_SECURE"] and ns["CSRF_COOKIE_SECURE"] and ns["SECURE_SSL_REDIRECT"]
assert ns["SECURE_PROXY_SSL_HEADER"] == ("HTTP_X_FORWARDED_PROTO", "https")
assert ns["SECURE_REDIRECT_EXEMPT"] == [r"^api/health/$"] and ns["SECURE_HSTS_SECONDS"] == 0
assert ns["GOOGLE_CLIENT_ID"] == "cid" and ns["ADMIN_API_KEY"] == "k"
print("b production: hosts, DB, SSL, cookies, CORS, whitenoise    OK")

# c) must fail loudly, never silently run insecure
for missing in ("SECRET_KEY", "DATABASE_URL"):
    env = {k: v for k, v in PROD.items() if k != missing}
    try: run(env); raise SystemExit("did not fail without " + missing)
    except KeyError: pass
print("c missing SECRET_KEY / DATABASE_URL -> loud KeyError        OK")

# d) idempotent
ns = run(PROD); ns = run(PROD, ns)
assert ns["MIDDLEWARE"].count("whitenoise.middleware.WhiteNoiseMiddleware") == 1
assert ns["MIDDLEWARE"].count("corsheaders.middleware.CorsMiddleware") == 1
assert ns["INSTALLED_APPS"].count("corsheaders") == 1
print("d running the block twice does not duplicate middleware     OK")
print("ALL 4 SETTINGS CHECKS PASSED")
