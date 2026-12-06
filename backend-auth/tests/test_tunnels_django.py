"""
ALTB manzillar (tunnels_api.py) — HAQIQIY Django + SQLite (xotirada) bilan.
Ishga tushirish:  pip install "django>=5.2,<5.3"  &&  python backend-auth/tests/test_tunnels_django.py
"""
import os
import sys
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))           # backend-auth/ -> "accounts" paketi

import django
from django.conf import settings

settings.configure(
    DEBUG=False,
    SECRET_KEY="test-secret",
    RELAY_API_KEY="relay-key",
    ADMIN_API_KEY="admin-key",
    ALTB_PUBLIC_DOMAIN="altb.dev",
    ALLOWED_HOSTS=["testserver"],
    ROOT_URLCONF=__name__,
    INSTALLED_APPS=["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "accounts"],
    MIDDLEWARE=["django.contrib.sessions.middleware.SessionMiddleware"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    USE_TZ=True,
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
django.setup()

from django.urls import include, path  # noqa: E402
urlpatterns = [path("api/", include("accounts.urls"))]

from django.core.management import call_command  # noqa: E402
call_command("migrate", run_syncdb=True, verbosity=0)

from django.test import Client  # noqa: E402
from django.utils import timezone  # noqa: E402
from accounts import tokens  # noqa: E402
from accounts.models import AbuseReport, License, Subdomain, TunnelAccount  # noqa: E402

c = Client()
R = {"HTTP_X_RELAY_KEY": "relay-key"}
A = {"HTTP_X_ADMIN_KEY": "admin-key"}
tok = lambda email: tokens.make_token(email, "test-secret")
passed = 0


def post(url, body, **h):
    return c.post(url, body, content_type="application/json", **h)


def check(cond, label):
    global passed
    assert cond, label
    passed += 1
    print("  ok  " + label)


def claim(email, name="", **extra):
    return post("/api/tunnel/claim/", {"token": tok(email), "name": name, **extra}, **R)


# --- relay kaliti
check(post("/api/tunnel/claim/", {"token": tok("a@x.uz")}).status_code == 403, "kalitsiz relay rad etiladi")
check(post("/api/tunnel/claim/", {"token": tok("a@x.uz")}, HTTP_X_RELAY_KEY="wrong").status_code == 403, "noto'g'ri relay kaliti rad etiladi")
check(post("/api/tunnel/claim/", {"token": "bad.token"}, **R).json()["code"] == "invalid_token", "soxta token -> invalid_token")

# --- birinchi nom, sinov boshlanadi
r = claim("ali@x.uz", "Ali Dev")
d = r.json()
check(r.status_code == 200 and d["name"] == "ali-dev" and d["plan"] == "free", "nom normallashtiriladi va beriladi (Ali Dev -> ali-dev)")
check(d["trial_ends_at"] is not None, "Free foydalanuvchiga 7 kunlik sinov muddati qaytariladi")
acct = TunnelAccount.objects.get(email="ali@x.uz")
check(acct.trial_ends_at() - acct.trial_started_at == timedelta(days=7), "sinov aynan 7 kun")
check(Subdomain.objects.get(name="ali-dev").is_online, "nom onlayn deb belgilanadi")

# --- band nom -> takliflar
r = claim("vali@x.uz", "ali-dev")
d = r.json()
check(r.status_code == 409 and d["code"] == "taken", "boshqa egasi bor nom -> 409 taken")
check(len(d["suggestions"]) >= 3 and all(s != "ali-dev" for s in d["suggestions"]), "o'xshash bo'sh nomlar taklif qilinadi: " + ", ".join(d["suggestions"]))
check(any(s.startswith("ali-dev") or s.endswith("ali-dev") for s in d["suggestions"]), "takliflar asl nomga o'xshaydi")
vali_name = d["suggestions"][0]
r2 = claim("vali@x.uz", vali_name)
check(r2.status_code == 200, "taklif qilingan nom haqiqatan bo'sh")

# --- egasi o'z nomini qayta oladi, nomsiz so'rasa ham o'sha nom
check(claim("ali@x.uz", "ali-dev").status_code == 200, "egasi o'z nomini qayta oladi")
check(claim("ali@x.uz", "").json()["name"] == "ali-dev", "nom ko'rsatilmasa oxirgi nomi qaytariladi")

# --- taqiqlangan va noto'g'ri nomlar
for bad, code in [("paypal-login", "blocked"), ("my-bank", "blocked"), ("admin", "reserved"), ("ab", "invalid"), ("kapitalbank-uz", "blocked")]:
    r = claim("ali@x.uz", bad)
    check(r.status_code == 400 and r.json()["code"] == ("invalid_name" if code == "invalid" else code), f"'{bad}' -> {code}")
r = claim("ali@x.uz", "paypal-login")
check(all("paypal" not in s for s in r.json()["suggestions"]), "taqiqlangan nomdan taklif yasalmaydi")

# --- Free: 1 ta nom, yangisi eskisini almashtiradi
claim("ali@x.uz", "ali-new")
check(not Subdomain.objects.filter(name="ali-dev").exists() and Subdomain.objects.filter(name="ali-new").exists(), "Free: yangi nom eskisini almashtiradi")

# --- sinov tugashi
acct = TunnelAccount.objects.get(email="ali@x.uz")
acct.trial_started_at = timezone.now() - timedelta(days=8)
acct.save()
r = claim("ali@x.uz", "ali-new")
check(r.status_code == 402 and r.json()["code"] == "trial_ended", "7 kundan keyin Free -> 402 trial_ended")

# --- Pro bo'lsa muddatsiz va 5 ta nom
License.create_license("ali@x.uz", plan="pro", days=30)
check(claim("ali@x.uz", "ali-new").json()["plan"] == "pro", "Pro litsenziya bilan sinov tugagani to'siq emas")
for n in ["ali-a", "ali-b", "ali-c", "ali-d"]:
    claim("ali@x.uz", n)
r = claim("ali@x.uz", "ali-e")
check(r.status_code == 409 and r.json()["code"] == "name_limit", "Pro: 6-nom -> name_limit")

# --- 30 kun ishlatilmagan nom boshqaga o'tadi
s = Subdomain.objects.get(name="ali-a")
s.is_online = False
s.last_seen_at = timezone.now() - timedelta(days=31)
s.save()
r = claim("gulnora@x.uz", "ali-a")
check(r.status_code == 200 and Subdomain.objects.get(name="ali-a").owner_email == "gulnora@x.uz", "30+ kun ishlatilmagan nom boshqaga o'tadi")

# --- release
post("/api/tunnel/release/", {"name": "ali-b", "requests": 42}, **R)
s = Subdomain.objects.get(name="ali-b")
check(not s.is_online and s.requests_total == 42, "release: oflayn + so'rovlar soni qo'shiladi")

# --- o'z domeni
check(claim("ali@x.uz", custom_domain="app.mysite.com").json()["kind"] == "custom", "o'z domeni qabul qilinadi")
check(claim("vali@x.uz", custom_domain="app.mysite.com").json()["code"] == "taken", "birovning domeni olinmaydi")
check(claim("vali@x.uz", custom_domain="x.altb.dev").json()["code"] == "invalid_domain", "*.altb.dev o'z domeni sifatida rad etiladi")

# --- shikoyat va avtomatik to'xtatish
for i in range(3):
    r = post("/api/abuse/report/", {"url": "https://ali-c.altb.dev/login", "reason": "phishing"}, REMOTE_ADDR=f"10.0.0.{i + 1}")
check(r.status_code == 200 and r.json()["auto_suspended"], "3 xil IP'dan shikoyat -> nom avtomatik to'xtatiladi")
check("ali-c" in c.get("/api/tunnel/blocklist/", **R).json()["names"], "to'xtatilgan nom relay blocklist'ida")
check(claim("ali@x.uz", "ali-d").json()["code"] == "suspended", "to'xtatilgan nomi bor egasi yangi tunnel ocholmaydi")
for i in range(5):
    post("/api/abuse/report/", {"url": "zz.altb.dev", "reason": "spam"}, REMOTE_ADDR="10.9.9.9")
check(post("/api/abuse/report/", {"url": "zz.altb.dev"}, REMOTE_ADDR="10.9.9.9").status_code == 429, "bitta IP'dan soatiga 5 tadan ortiq shikoyat -> 429")
check(post("/api/abuse/report/", {"url": "", "reason": "spam"}).status_code == 400, "manzilsiz shikoyat rad etiladi")

# --- admin
check(c.get("/api/admin/tunnels/").status_code == 403, "admin endpoint kalitsiz yopiq")
d = c.get("/api/admin/tunnels/", **A).json()
row = next(t for t in d["tunnels"] if t["name"] == "ali-c")
check(row["is_suspended"] and row["open_reports"] == 3 and row["owner_email"] == "ali@x.uz", "admin: nom, egasi, shikoyatlar soni ko'rinadi")
check(d["counts"]["suspended"] >= 1 and d["counts"]["open_reports"] >= 3, "admin: umumiy hisoblar")
post("/api/admin/tunnels/action/", {"action": "unsuspend", "name": "ali-c"}, **A)
check(not Subdomain.objects.get(name="ali-c").is_suspended, "admin: to'xtatishni bekor qilish")
post("/api/admin/tunnels/action/", {"action": "ban", "email": "vali@x.uz", "reason": "phishing"}, **A)
check(claim("vali@x.uz").json()["code"] == "banned", "admin bloklagan foydalanuvchi -> banned")
check(vali_name in c.get("/api/tunnel/blocklist/", **R).json()["names"], "bloklangan egasining nomlari blocklist'da")
reports = c.get("/api/admin/abuse/", **A).json()["reports"]
check(any(r["subdomain"] == "ali-c" and r["owner_email"] == "ali@x.uz" for r in reports), "admin: shikoyatlar ro'yxati egasi bilan")
post("/api/admin/abuse/resolve/", {"id": reports[0]["id"], "status": "resolved"}, **A)
check(AbuseReport.objects.get(id=reports[0]["id"]).status == "resolved", "admin: shikoyatni yopish")
post("/api/admin/tunnels/action/", {"action": "reset_trial", "email": "gulnora@x.uz"}, **A)
check(TunnelAccount.objects.get(email="gulnora@x.uz").trial_started_at is None, "admin: sinovni qayta boshlash")

print(f"\n{passed} ta tekshiruv o'tdi")
