"""
ALTB manzillar (tunnels_api.py) — HAQIQIY Django + SQLite (xotirada) bilan.
Ishga tushirish:  pip install "django>=5.2,<5.3"  &&  python backend-auth/tests/test_tunnels_django.py
"""
import hashlib
import hmac
import json
import os
import sys
import time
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
    ADMIN_PASSWORD="salom12@",
    ALTB_PUBLIC_DOMAIN="altb.dev",
    ALTB_PUBLIC_DOMAINS="jprq.run,altb.live",
    ALLOWED_HOSTS=["testserver"],
    ROOT_URLCONF=__name__,
    INSTALLED_APPS=["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "accounts"],
    MIDDLEWARE=["django.contrib.sessions.middleware.SessionMiddleware"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    USE_TZ=True,
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    ALTB_DEMO_CODE=True,
    ALTB_DEMO_EMAILS=["demo@x.uz"],
)
django.setup()

from django.urls import include, path  # noqa: E402
urlpatterns = [path("api/", include("accounts.urls"))]

from django.core.management import call_command  # noqa: E402
call_command("migrate", run_syncdb=True, verbosity=0)

from django.test import Client  # noqa: E402
from django.utils import timezone  # noqa: E402
from accounts import tokens  # noqa: E402
from accounts.models import AbuseReport, EmailVerificationCode, License, Subdomain, TunnelAccount  # noqa: E402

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

# --- IP bo'yicha claim limiti (nom-fermaga qarshi). Har email yangi, lekin bitta IP.
from django.test import override_settings
with override_settings(CLAIM_MAX_PER_HOUR=9999, CLAIM_IP_MAX_PER_HOUR=2):
    Subdomain.objects.filter(name__startswith="iplim-").delete()
    r1 = claim("iplim1@x.uz", "iplim-1", ip="203.0.113.9")
    r2 = claim("iplim2@x.uz", "iplim-2", ip="203.0.113.9")
    r3 = claim("iplim3@x.uz", "iplim-3", ip="203.0.113.9")
    check(r1.status_code == 200 and r2.status_code == 200, "IP limiti ostida claim ishlaydi")
    check(r3.status_code == 429 and r3.json()["code"] == "rate_limited", "bir IP dan ko'p akkaunt bilan claim -> 429")
    r4 = claim("iplim4@x.uz", "iplim-4", ip="203.0.113.10")
    check(r4.status_code == 200, "boshqa IP'dan claim davom etadi")

# --- origin secret (Cloudflare bypass himoyasi). Sekret o'rnatilsa: noto'g'ri/yo'q -> 403, to'g'ri -> o'tadi.
from django.test import override_settings
with override_settings(ORIGIN_SECRET="s3cr3t"):
    r = post("/api/tunnel/claim/", {"token": tok("a@x.uz")}, **R)
    check(r.status_code == 403, "origin secret o'rnatilganda X-Altb-Origin yo'q bo'lsa rad etiladi")
    r = post("/api/tunnel/claim/", {"token": tok("a@x.uz")}, HTTP_X_RELAY_KEY="relay-key", HTTP_X_ALTB_ORIGIN="wrong")
    check(r.status_code == 403, "noto'g'ri origin secret rad etiladi")
    r = post("/api/tunnel/claim/", {"token": "bad.token"}, HTTP_X_RELAY_KEY="relay-key", HTTP_X_ALTB_ORIGIN="s3cr3t")
    check(r.status_code == 401 and r.json()["code"] == "invalid_token", "to'g'ri origin secret + relay key bilan so'rov o'tadi (keyin token tekshiriladi)")

# --- relay HMAC imzosi (timestamp + method + path + body, replay/body-tamper himoyasi)
def signed(body_str, ts=None, key="relay-key"):
    ts = str(int(time.time()) if ts is None else ts)
    msg = f"{ts}.POST./api/tunnel/claim/.".encode("utf-8") + body_str.encode("utf-8")
    sig = hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return {"HTTP_X_RELAY_KEY": key, "HTTP_X_ALTB_TIMESTAMP": ts, "HTTP_X_ALTB_SIGNATURE": sig}


with override_settings(RELAY_REQUIRE_SIGNATURE=True):
    raw = json.dumps({"token": "bad.token", "name": "sigtest"})
    url = "/api/tunnel/claim/"
    no_sig = c.post(url, raw, content_type="application/json", HTTP_X_RELAY_KEY="relay-key")
    check(no_sig.status_code == 403, "imzo majburiy bo'lganda imzosiz relay so'rovi rad etiladi")
    bad = signed(raw); bad["HTTP_X_ALTB_SIGNATURE"] = "0" * 64
    r = c.post(url, raw, content_type="application/json", **bad)
    check(r.status_code == 403, "noto'g'ri HMAC imzo rad etiladi")
    stale = signed(raw, ts=int(time.time()) - 600)
    r = c.post(url, raw, content_type="application/json", **stale)
    check(r.status_code == 403, "eskirgan timestamp (replay) rad etiladi")
    h = signed(raw)  # boshqa body uchun imzolangan
    r = c.post(url, json.dumps({"token": "bad.token", "name": "tampered"}), content_type="application/json", **h)
    check(r.status_code == 403, "body o'zgartirilgan so'rov rad etiladi")
    r = c.post(url, raw, content_type="application/json", **signed(raw))
    check(r.status_code == 401 and r.json()["code"] == "invalid_token", "to'g'ri HMAC imzo tekshiruvdan o'tadi (keyin token tekshiriladi)")

# --- yangi himoya: har so'rovga alohida nonce, bir xil imzoni qayta ishlatib bo'lmaydi
def signed_nonce(body_str, nonce, ts=None, key="relay-key"):
    ts = str(int(time.time()) if ts is None else ts)
    msg = f"{ts}.{nonce}.POST./api/tunnel/claim/.".encode("utf-8") + body_str.encode("utf-8")
    sig = hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return {
        "HTTP_X_RELAY_KEY": key, "HTTP_X_ALTB_TIMESTAMP": ts,
        "HTTP_X_ALTB_NONCE": nonce, "HTTP_X_ALTB_SIGNATURE": sig,
    }


with override_settings(RELAY_REQUIRE_SIGNATURE=True):
    raw_n = json.dumps({"token": "bad.token", "name": "nonce-replay"})
    h1 = signed_nonce(raw_n, "nonce-test-1")
    r1 = c.post("/api/tunnel/claim/", raw_n, content_type="application/json", **h1)
    check(r1.status_code == 401, "nonce bilan imzolangan so'rov birinchi marta o'tadi")
    r2 = c.post("/api/tunnel/claim/", raw_n, content_type="application/json", **h1)
    check(r2.status_code == 403, "ayni nonce/imzo qayta yuborilsa (replay) rad etiladi")
    r3 = c.post("/api/tunnel/claim/", raw_n, content_type="application/json", **signed_nonce(raw_n, "nonce-test-2"))
    check(r3.status_code == 401, "yangi nonce bilan so'rov yana o'tadi")
    bad_nonce = signed_nonce(raw_n, "bad nonce!")
    r4 = c.post("/api/tunnel/claim/", raw_n, content_type="application/json", **bad_nonce)
    check(r4.status_code == 403, "noto'g'ri formatdagi nonce rad etiladi")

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

# --- Free: 7 tagacha nom, 8-nom eng eskisini almashtiradi
free_email = "limit@x.uz"
for i in range(1, 8):
    r = claim(free_email, f"limit-{i}")
    check(r.status_code == 200, f"Free: {i}-manzil beriladi")
check(Subdomain.objects.filter(owner_email=free_email, kind="altb").count() == 7, "Free: 7 ta manzil limiti ishlaydi")
r = claim(free_email, "limit-8")
check(r.status_code == 200 and Subdomain.objects.filter(owner_email=free_email).count() == 7, "Free: 8-nom eng eskisini almashtiradi")
check(not Subdomain.objects.filter(name="limit-1").exists(), "Free: eng eski nom o'chirildi")

# --- suffix tanlash (jprq.run / altb.live)
d = claim("ali@x.uz", "ali-dev", domain="jprq.run").json()
check(d.get("domain") == "jprq.run" and d.get("url") == "https://ali-dev.jprq.run", "suffix jprq.run tanlanadi")
d = claim("ali@x.uz", "ali-dev", domain="altb.live").json()
check(d.get("domain") == "altb.live" and d.get("url") == "https://ali-dev.altb.live", "suffix altb.live tanlanadi")
r = claim("ali@x.uz", "ali-dev", domain="evil.tld")
check(r.status_code == 400 and r.json()["code"] == "invalid_suffix", "begona suffix rad etiladi")
claim("ali@x.uz", "ali-dev", domain="jprq.run")

# --- Pro: 5 ta nom (bonussiz)
License.create_license("ali@x.uz", plan="pro", days=30)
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

# --- manzillar ro'yxati (ilova) va o'chirish
r = post("/api/tunnel/mine/", {"token": tok("ali@x.uz")})
d = r.json()
check(r.status_code == 200 and d["ok"] and d["email"] == "ali@x.uz", "mine: token bilan manzillar ro'yxati")
check(any(a["name"] == "ali-b" for a in d["addresses"]), "mine: manzillar va URL ko'rinadi")
check(all(a["url"].startswith("https://") for a in d["addresses"]), "mine: har bir manzilda https URL")
d = post("/api/tunnel/mine/", {"token": tok("limit@x.uz")}).json()
check(d["plan"] == "free" and d["name_limit"] == 7 and d["used"] == 7, "mine: free reja limiti 7, ishlatilgani 7")
TunnelAccount.objects.filter(email="limit@x.uz").update(bonus_names=7)
check(post("/api/tunnel/mine/", {"token": tok("limit@x.uz")}).json()["name_limit"] == 14, "mine: 7 bonus manzil limitga qo'shiladi")
TunnelAccount.objects.filter(email="limit@x.uz").update(bonus_names=0)
check(post("/api/tunnel/mine/", {"token": "buzuq.token"}).status_code == 401, "mine: yaroqsiz token 401")
check(post("/api/tunnel/delete/", {"token": tok("gulnora@x.uz"), "name": "ali-b"}).status_code == 404, "delete: begona manzil o'chirilmaydi")
r = post("/api/tunnel/delete/", {"token": tok("ali@x.uz"), "name": "ali-b"})
check(r.status_code == 200 and not Subdomain.objects.filter(name="ali-b").exists(), "delete: o'z manzili o'chiriladi")
check(post("/api/tunnel/delete/", {"token": tok("ali@x.uz"), "name": "ali-b"}).status_code == 404, "delete: o'chirilgan manzil 404")

# --- o'z domeni
check(claim("ali@x.uz", custom_domain="app.mysite.com").json()["kind"] == "custom", "o'z domeni qabul qilinadi")
check(claim("vali@x.uz", custom_domain="app.mysite.com").json()["code"] == "taken", "birovning domeni olinmaydi")
check(claim("vali@x.uz", custom_domain="x.altb.dev").json()["code"] == "invalid_domain", "*.altb.dev o'z domeni sifatida rad etiladi")

# --- claim rate limiti (bir email uchun soatiga N marta)
settings.CLAIM_MAX_PER_HOUR = 2
check(claim("rate@x.uz", "rate-one").status_code == 200, "rate: 1-claim o'tadi")
check(claim("rate@x.uz", "rate-two").status_code == 200, "rate: 2-claim o'tadi")
check(claim("rate@x.uz", "rate-three").json()["code"] == "rate_limited", "rate: limitdan keyin 429 rate_limited")
settings.CLAIM_MAX_PER_HOUR = 120

# --- shikoyat va avtomatik to'xtatish
for i in range(3):
    r = post("/api/abuse/report/", {"url": "https://ali-c.altb.dev/login", "reason": "phishing"}, REMOTE_ADDR=f"10.0.0.{i + 1}")
check(r.status_code == 200 and r.json()["auto_suspended"], "3 xil IP'dan shikoyat -> nom avtomatik to'xtatiladi")
check("ali-c" in c.get("/api/tunnel/blocklist/", **R).json()["names"], "to'xtatilgan nom relay blocklist'ida")
check(claim("ali@x.uz", "ali-d").json()["code"] == "suspended", "to'xtatilgan nomi bor egasi yangi tunnel ocholmaydi")
for i in range(5):
    post("/api/abuse/report/", {"url": "zz.altb.dev", "reason": "spam"}, REMOTE_ADDR="10.9.9.9")
check(post("/api/abuse/report/", {"url": "zz.altb.dev"}, REMOTE_ADDR="10.9.9.9").status_code == 429, "bitta IP'dan soatiga 5 tadan ortiq shikoyat -> 429")

# bitta manzilga spam-shikoyat ham cheklanadi
from accounts import tunnels_api as TUN
for i in range(TUN.REPORTS_PER_SUBDOMAIN_HOUR):
    post("/api/abuse/report/", {"url": "https://spammy.altb.dev", "reason": "other"}, REMOTE_ADDR=f"7.7.{i//200}.{(i%200)+1}")
blocked = post("/api/abuse/report/", {"url": "https://spammy.altb.dev", "reason": "other"}, REMOTE_ADDR="7.7.9.250")
check(blocked.status_code == 429, "bitta manzilga soatiga ko'p shikoyat -> 429 (spam himoya)")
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

# --- admin: parol bilan kirish
r = post("/api/admin/login/", {"password": "salom12@"})
check(r.status_code == 200 and r.json().get("token"), "admin: parol bilan sessiya tokeni olinadi")
sess = r.json()["token"]
check(c.get("/api/admin/overview/", HTTP_X_ADMIN_SESSION=sess).status_code == 200, "admin: sessiya tokeni ishlaydi")
check(post("/api/admin/login/", {"password": "wrong"}).status_code == 403, "admin: noto'g'ri parol rad etiladi")

# --- admin: brute-force himoyasi (IP bo'yicha 5 xato -> 429)
from django.core.cache import cache as _cache  # noqa: E402
_cache.clear()
for i in range(5):
    r = post("/api/admin/login/", {"password": "wrong"}, REMOTE_ADDR="10.9.9.9")
check(r.status_code == 403, "admin: 5 ta xato urinish 403 qaytaradi")
check(post("/api/admin/login/", {"password": "salom12@"}, REMOTE_ADDR="10.9.9.9").status_code == 429, "admin: 5 xatodan keyin IP vaqtincha bloklanadi")
check(post("/api/admin/login/", {"password": "salom12@"}, REMOTE_ADDR="10.9.9.10").status_code == 200, "admin: boshqa IP bloklanmaydi")

# --- X-Forwarded-For: birinchi (soxta) qism aldamaydi, oxirgisi hisoblanadi
_cache.clear()
for i in range(5):
    r = post("/api/admin/login/", {"password": "wrong"}, HTTP_X_FORWARDED_FOR=f"9.9.9.{i}, 10.9.9.20")
check(r.status_code == 403, "admin: XFF soxta birinchi qism bilan 5 xato 403")
check(post("/api/admin/login/", {"password": "salom12@"}, HTTP_X_FORWARDED_FOR="8.8.8.8, 10.9.9.20").status_code == 429, "admin: XFF oxirgi IP bo'yicha bloklanadi")

# --- CSRF: login haqiqiy CSRF tekshiruvi bilan ham ishlaydi (csrf_exempt joyida)
import json as _json  # noqa: E402
from django.test import Client as _Strict  # noqa: E402
_strict = _Strict(enforce_csrf_checks=True)
r = _strict.post("/api/admin/login/", _json.dumps({"password": "salom12@"}),
                 content_type="application/json", REMOTE_ADDR="10.9.9.30")
check(r.status_code == 200, "admin: CSRF tekshiruvi login'ni to'smaydi")

# --- admin TOTP 2FA (ikkinchi faktor). Sekret yo'q bo'lsa eski oqim ishlayveradi.
from accounts import totp as _totp  # noqa: E402
TOTP_SECRET = "JBSWY3DPEHPK3PXP"
with override_settings(ADMIN_TOTP_SECRET=TOTP_SECRET):
    good = _totp.code_at(TOTP_SECRET)
    r = post("/api/admin/login/", {"password": "salom12@"}, REMOTE_ADDR="10.9.9.41")
    check(r.status_code == 403 and r.json().get("totp_required") is True, "admin: 2FA yoqilganda kodsiz login rad etiladi")
    r = post("/api/admin/login/", {"password": "salom12@", "totp": "000000" if good != "000000" else "111111"},
             REMOTE_ADDR="10.9.9.42")
    check(r.status_code == 403, "admin: noto'g'ri TOTP kodi rad etiladi")
    r = post("/api/admin/login/", {"password": "salom12@", "totp": good}, REMOTE_ADDR="10.9.9.43")
    check(r.status_code == 200 and "token" in r.json(), "admin: to'g'ri parol + TOTP -> sessiya")
    r = post("/api/admin/login/", {"password": "wrong", "totp": good}, REMOTE_ADDR="10.9.9.44")
    check(r.status_code == 403, "admin: to'g'ri kod, lekin noto'g'ri parol ham rad etiladi")
    r = post("/api/admin/login/", {"password": "salom12@", "totp": good}, REMOTE_ADDR="10.9.9.43")
    check(r.status_code == 403, "admin: bir marta ishlatilgan TOTP kodi qayta ishlamaydi (replay)")

# --- demo kod API javobida qaytarilmaydi (xavfsizlik: hisob egallashning oldini olish)
r = post("/api/auth/send-code/", {"email": "demo@x.uz"})
check(r.status_code == 200 and "dev_code" not in r.json(), "demo emailda ham dev_code javobga chiqmaydi")
r = post("/api/auth/send-code/", {"email": "stranger@x.uz"})
check(r.status_code == 403 and "dev_code" not in r.json(), "begona emailga kod yuborilmaydi (403)")

# --- SMTP sozlangan bo'lsa-yu yuborish xato bo'lsa: 500 emas, 502 JSON + kod o'chiriladi
from unittest import mock  # noqa: E402
settings.EMAIL_HOST_USER = "smtp-user@test"
try:
    with mock.patch("accounts.views.send_mail", side_effect=RuntimeError("smtp down")):
        r = post("/api/auth/send-code/", {"email": "smtp-test@x.uz"})
    check(r.status_code == 502 and "Couldn't send the email" in r.json().get("error", ""), "SMTP xatosi -> 502 tushunarli JSON")
    check(not EmailVerificationCode.objects.filter(email="smtp-test@x.uz").exists(), "SMTP xatosi -> kod yozuvi o'chiriladi (retry mumkin)")
finally:
    settings.EMAIL_HOST_USER = None

# --- HTTPS email API (Brevo): kod emailga ketadi, dev_code qaytmaydi (Render Free SMTP'ni bloklaydi)
class _ApiResp:
    status = 201
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return b'{"messageId":"x"}'

settings.BREVO_API_KEY = "test-key"
settings.BREVO_SENDER_EMAIL = "altb@x.uz"
_brevo_calls = []
def _fake_brevo(req, timeout=None):
    _brevo_calls.append(req.full_url)
    return _ApiResp()

try:
    with mock.patch("accounts.mailer.urllib.request.urlopen", _fake_brevo):
        r = post("/api/auth/send-code/", {"email": "brevo-test@x.uz"})
    check(r.status_code == 200 and "dev_code" not in r.json(), "Brevo sozlangan -> dev_code qaytmaydi")
    check(_brevo_calls == ["https://api.brevo.com/v3/smtp/email"], "Brevo API'ga HTTPS so'rov yuboriladi")
finally:
    settings.BREVO_API_KEY = None
    settings.BREVO_SENDER_EMAIL = None

# --- admin: foydalanuvchiga +7 tagacha bonus manzil
r = post("/api/admin/users/extra/", {"email": "limit@x.uz", "bonus": 7}, **A)
check(r.status_code == 200 and r.json()["name_limit"] == 14, "admin: 7 ta bonus manzil beriladi")
check(post("/api/admin/users/extra/", {"email": "limit@x.uz", "bonus": 8}, **A).status_code == 400, "admin: 7 tadan ortiq bonus rad etiladi")
d = c.get("/api/admin/users/", **A).json()
row = next(u for u in d["users"] if u["email"] == "limit@x.uz")
check(row["bonus_names"] == 7 and row["name_limit"] == 14 and row["names_used"] == 7, "admin: manzillar, limit va bonus ko'rinadi")
check(any(a["domain"] in ("jprq.run", "altb.live", "altb.dev") for a in row["addresses"]), "admin: manzil suffixi bilan qaytadi")

# --- admin: CSV eksport va filtrlar
csv_paths = ["/api/admin/tunnels.csv", "/api/admin/users.csv", "/api/admin/licenses.csv", "/api/admin/abuse.csv"]
for p in csv_paths:
    check(c.get(p).status_code == 403, f"CSV {p}: kalitsiz yopiq")
    r = c.get(p, **A)
    check(r.status_code == 200 and r["Content-Type"].startswith("text/csv"), f"CSV {p}: 200 text/csv")
    check(r.content.startswith(b"\xef\xbb\xbf"), f"CSV {p}: UTF-8 BOM (Excel uchun)")
    check("attachment" in r["Content-Disposition"] and r["Content-Disposition"].endswith('.csv"'), f"CSV {p}: attachment fayl nomi")
tun_csv = c.get("/api/admin/tunnels.csv", **A).content.decode("utf-8-sig")
check("ali-dev" in tun_csv and "ali@x.uz" in tun_csv and "Open reports" in tun_csv, "CSV manzillar: sarlavha, nom va egasi bor")

Subdomain.objects.filter(name="ali-dev").update(is_suspended=True, suspend_reason="CSV test sababi")
r = c.get("/api/admin/tunnels/", {"status": "suspended"}, **A).json()
check(r["tunnels"] and all(t["is_suspended"] for t in r["tunnels"]) and any(t["name"] == "ali-dev" for t in r["tunnels"]), "admin filtr: status=suspended faqat to'xtatilganlarni beradi")
check("CSV test sababi" in c.get("/api/admin/tunnels.csv", {"status": "suspended"}, **A).content.decode("utf-8-sig"), "CSV manzillar: to'xtatish sababi ham chiqadi")
Subdomain.objects.filter(name="ali-dev").update(is_suspended=False, suspend_reason="")

r = c.get("/api/admin/tunnels/", {"plan": "pro"}, **A).json()
check(r["tunnels"] and all(t["plan"] == "pro" for t in r["tunnels"]), "admin filtr: plan=pro faqat Pro manzillarni beradi")
r = c.get("/api/admin/tunnels/", {"status": "banned"}, **A).json()
check(r["tunnels"] and all(t["owner_banned"] for t in r["tunnels"]), "admin filtr: status=banned faqat bloklangan egalarni beradi")

r = c.get("/api/admin/users/", {"plan": "pro"}, **A).json()
check(r["users"] and all(u["plan"] == "pro" for u in r["users"]), "admin filtr: users?plan=pro faqat Pro foydalanuvchilar")
check([u["email"] for u in c.get("/api/admin/users/", {"q": "gulnora"}, **A).json()["users"]] == ["gulnora@x.uz"], "admin filtr: users qidiruvi ishlaydi")

r = c.get("/api/admin/abuse/", {"status": "all", "q": "phishing"}, **A).json()
check(r["reports"] and all(x["reason"] == "phishing" for x in r["reports"]), "admin filtr: shikoyatlarni sabab bo'yicha qidirish")
check("zz.altb.dev" in c.get("/api/admin/abuse.csv", {"status": "all", "q": "spam"}, **A).content.decode("utf-8-sig"), "CSV shikoyatlar: matn bo'yicha filtr")

License.create_license("csv@x.uz", plan="pro", days=5, payment_note="=HYPERLINK(\"http://evil\")")
lic_csv = c.get("/api/admin/licenses.csv", {"q": "csv@x.uz"}, **A).content.decode("utf-8-sig")
check("'=HYPERLINK" in lic_csv and "csv@x.uz" in lic_csv, "CSV litsenziyalar: Excel formula in'ektsiyasi neytrallanadi")

print(f"\n{passed} ta tekshiruv o'tdi")
