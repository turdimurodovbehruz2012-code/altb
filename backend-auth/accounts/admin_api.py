"""
ALTB admin API: litsenziyalar, foydalanuvchilar va ALTB manzillarni boshqarish.

Panel parol bilan ochiladi (POST /api/admin/login/ -> imzolangan sessiya tokeni).
Master kalit (X-Admin-Key) ham API uchun ishlaydi. Kalit ham, parol ham sozlanmagan
bo'lsa HECH KIM kira olmaydi (fail-closed).
"""
import csv
import base64
import hashlib
import hmac
import io
import json
import os
import re
import threading
import time
from datetime import timedelta, timezone as dt_timezone

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .mailer import send_mail
from . import auditlog

from .models import (
    License, MAX_BONUS_NAMES, PLAN_NAME_LIMITS, ReferredUser, Subdomain, TunnelAccount,
)
from .netutil import client_ip
from .totp import verify as totp_verify, used_step as totp_used_step

# TOTP kodining bir marta ishlatilishi: Redis/LocMem unavailable bo'lsa ham ishda qoladi.
_LOCAL_TOTP_USED = {}
_TOTP_USE_TTL = 90
_ADMIN_RL = {}
_ADMIN_RL_LOCK = threading.Lock()


def _totp_use_once(key):
    now = time.time()
    if len(_LOCAL_TOTP_USED) > 512:
        for old_key in [k for k, until in list(_LOCAL_TOTP_USED.items()) if until < now]:
            _LOCAL_TOTP_USED.pop(old_key, None)
    if _LOCAL_TOTP_USED.get(key, 0) > now:
        return True
    try:
        if cache.get(key):
            return True
        cache.set(key, 1, timeout=_TOTP_USE_TTL)
    except Exception:
        pass
    _LOCAL_TOTP_USED[key] = now + _TOTP_USE_TTL
    return False


MAX_DAYS = 366
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PANEL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "admin_panel", "index.html")
ADMIN_SALT = "altb-admin-session-v1"
DEFAULT_NAME_LIMIT = PLAN_NAME_LIMITS["free"]


# ----------------------------------------------------------------- helpers
def _default_domain():
    return getattr(settings, "ALTB_PUBLIC_DOMAIN", "altb.bbroot.com") or "altb.bbroot.com"


def _origin_denied(request):
    """Ixtiyoriy Cloudflare origin himoyasi. ORIGIN_SECRET o'rnatilsa,
    to'g'ridan-to'g'ri origin bypass so'rovlari rad etiladi (admin ham)."""
    expected = getattr(settings, "ORIGIN_SECRET", None) or ""
    if not expected:
        return None
    given = request.headers.get("X-Altb-Origin", "")
    if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        auditlog.log_event("origin_rejected", request=request, surface="admin")
        return _j({"error": "Forbidden"}, status=403)
    return None


def _denied(request):
    denied = _origin_denied(request)
    if denied:
        return denied
    if _admin_ratelimit_hit(request, "api", 120, 60):
        auditlog.log_event("admin_rate_limited", request=request)
        resp = _j({"error": "Too many requests. Please try again later."}, status=429)
        resp["Retry-After"] = "60"
        return resp
    expected_key = getattr(settings, "ADMIN_API_KEY", None)
    given_key = request.headers.get("X-Admin-Key", "")
    if expected_key and hmac.compare_digest(given_key.encode("utf-8"), expected_key.encode("utf-8")):
        return None

    session = request.headers.get("X-Admin-Session", "")
    if session:
        try:
            payload = signing.loads(
                session, salt=ADMIN_SALT,
                max_age=int(getattr(settings, "ADMIN_SESSION_MAX_AGE", 43200)),
            )
            if payload.get("scope") == "admin":
                return None
        except (signing.BadSignature, signing.SignatureExpired, ValueError, TypeError):
            pass

    if not expected_key and not getattr(settings, "ADMIN_PASSWORD", None):
        return _j({"error": "Server misconfigured: ADMIN_PASSWORD / ADMIN_API_KEY not set."}, status=500)
    return _j({"error": "Forbidden - invalid or missing admin credentials."}, status=403)


def _client_ip(request):
    return client_ip(request)


def _admin_ratelimit_hit(request, bucket, limit, window):
    ip = _client_ip(request) or "none"
    key = f"admin:{bucket}:{ip}"
    try:
        now_bucket = int(timezone.now().timestamp() // window)
        cache_key = f"rl:{key}:{now_bucket}"
        added = cache.add(cache_key, 1, timeout=window + 5)
        if added:
            return False
        try:
            return cache.incr(cache_key) > limit
        except Exception:
            current = cache.get(cache_key, 0) + 1
            cache.set(cache_key, current, timeout=window + 5)
            return current > limit
    except Exception:
        now = time.monotonic()
        with _ADMIN_RL_LOCK:
            if len(_ADMIN_RL) > 2000:
                for old in [k for k, (_n, exp) in _ADMIN_RL.items() if exp <= now]:
                    _ADMIN_RL.pop(old, None)
            count, expires = _ADMIN_RL.get(key, (0, 0))
            if expires <= now:
                _ADMIN_RL[key] = (1, now + window)
                return False
            if count >= int(limit):
                return True
            _ADMIN_RL[key] = (count + 1, expires)
            return False


_HASH_PREFIXES = ("pbkdf2_", "argon2", "bcrypt", "scrypt")


def password_matches(given, expected):
    """Parolni doimiy vaqt bilan tekshiradi.

    ``ADMIN_PASSWORD`` oddiy matn yoki Django hash (pbkdf2_/argon2/...) bo'lishi mumkin.
    Hash ko'rinishida bo'lsa Django'ning ``check_password`` funksiyasi ishlatiladi.
    Tashqi kutubxona yo'q bo'lsa xavfsiz tarzda rad etiladi (fail-closed).
    """
    if not expected:
        return False
    expected = str(expected)
    given = str(given or "")
    if expected.startswith(_HASH_PREFIXES):
        try:
            from django.contrib.auth.hashers import check_password
            return bool(check_password(given, expected))
        except Exception:
            return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


@csrf_exempt
def login(request):
    """Parolni tekshirib, 12 soatlik imzolangan sessiya tokenini qaytaradi.

    XAVFSIZLIK: bitta IP dan 15 daqiqada 5 martadan ko'p noto'g'ri urinish
    bo'lsa, 429 qaytariladi (parolni cheksiz terib ko'rishning oldini oladi).
    """
    if request.method != "POST":
        return _j({"error": "Method not allowed"}, status=405)
    denied = _origin_denied(request)
    if denied:
        return denied

    ip = _client_ip(request)
    cache_key = f"altb:admin-login-fail:{ip}"
    max_fails = int(getattr(settings, "ADMIN_LOGIN_MAX_FAILS", 5) or 5)
    window = int(getattr(settings, "ADMIN_LOGIN_WINDOW_SECONDS", 900) or 900)
    try:
        fails = int(cache.get(cache_key, 0) or 0)
    except Exception:
        fails = 0
    if fails >= max_fails:
        auditlog.log_event("admin_login_blocked", request=request, fails=int(fails))
        resp = _j({"error": "Juda ko'p noto'g'ri urinish. 15 daqiqadan keyin qayta urinib ko'ring."},
                  status=429)
        resp["Retry-After"] = str(window)
        return resp

    data = _body(request)
    if data is None:
        return _j({"error": "Invalid request"}, status=400)
    expected = getattr(settings, "ADMIN_PASSWORD", None)
    if not expected:
        return _j({"error": "Server misconfigured: ADMIN_PASSWORD not set."}, status=500)
    given = str(data.get("password") or "")
    password_ok = password_matches(given, expected)
    totp_secret = str(getattr(settings, "ADMIN_TOTP_SECRET", "") or "")
    # Sekret bo'lmaganda 2FA o'chik тАФ mavjud deployment'lar buzilmaydi.
    totp_ok = True
    if password_ok and totp_secret:
        step = totp_used_step(str(data.get("totp") or ""), totp_secret)
        totp_ok = step is not None
        if totp_ok:
            # Sekret log/cache kalitiga kirmaydi: faqat uning HMAC qisqartmasi + qadam.
            used_key = "altb:totp-used:" + hmac.new(
                totp_secret.encode("utf-8"), str(step).encode("utf-8"), hashlib.sha256
            ).hexdigest()[:24]
            if _totp_use_once(used_key):
                totp_ok = False
                auditlog.log_event("admin_totp_replayed", request=request)
    if not (password_ok and totp_ok):
        # Atomik hisoblagich: parallel urinishlar ham sanaladi.
        new_fails = fails + 1
        try:
            added = cache.add(cache_key, 1, timeout=window)
            if not added:
                try:
                    new_fails = int(cache.incr(cache_key))
                except Exception:
                    new_fails = int(cache.get(cache_key, 0) or 0) + 1
                    cache.set(cache_key, new_fails, timeout=window)
        except Exception:
            new_fails = fails + 1
        time.sleep(0.35)  # brute-force'ni sekinlashtirish
        # Parol va kod farqi oshkor qilinmaydi (password oracle bo'lmasin).
        auditlog.log_event("admin_login_failed", request=request,
                           password_ok=bool(password_ok), totp_ok=bool(totp_ok),
                           totp_required=bool(totp_secret), fails=int(new_fails))
        return _j({"error": "Parol yoki tasdiqlash kodi noto'g'ri.",
                             "totp_required": bool(totp_secret)}, status=403)

    auditlog.log_event("admin_login_success", request=request, totp_used=bool(totp_secret))
    try:
        cache.delete(cache_key)
    except Exception:
        pass
    token = signing.dumps({"scope": "admin"}, salt=ADMIN_SALT, compress=True)
    return _j({"ok": True, "token": token,
                         "expires_in": int(getattr(settings, "ADMIN_SESSION_MAX_AGE", 43200))})


def admin_endpoint(*methods):
    def deco(fn):
        @csrf_exempt                       # kalit sarlavhada, cookie emas, shuning uchun CSRF kerak emas
        def wrapper(request, *a, **k):
            denied = _denied(request)
            if denied:
                return denied
            if request.method not in methods:
                return _j({"error": "Method not allowed"}, status=405)
            return fn(request, *a, **k)
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


def _body(request):
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _days(value, default=30):
    """Butun son (yoki raqamlardan iborat matn) 1..366. 1.5, True, 'x' rad etiladi."""
    if value is None:
        value = default
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int):
        return None
    return value if 1 <= value <= MAX_DAYS else None


def _all_users():
    return list(get_user_model().objects.all().order_by("-date_joined")[:5000])


def _utc_date(dt):
    return dt.astimezone(dt_timezone.utc).date() if dt.tzinfo else dt.date()


def _iso(dt):
    return dt.isoformat() if dt else None


# ----------------------------------------------------------------- CSV export
_CSV_UNSAFE = ("=", "+", "-", "@", "\t", "\r", "\n")


def _csv_cell(value):
    """Excel'da formula sifatida bajarilmasligi uchun xavfli boshlanishni neytrallashtiradi."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    text = str(value)
    return "'" + text if text.startswith(_CSV_UNSAFE) else text


def _no_store(resp):
    try:
        resp["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp["Pragma"] = "no-cache"
    except Exception:
        pass
    return resp


def _j(data, status=200):
    return _no_store(JsonResponse(data, status=status))


def csv_response(header, rows, filename):
    """UTF-8 BOM bilan CSV тАФ Excel/LibreOffice'da kirill va o'zbek harflari to'g'ri ochiladi."""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(header)
    for row in rows:
        writer.writerow([_csv_cell(v) for v in row])
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp["Cache-Control"] = "no-store"
    return resp


def _lic(l, now):
    if not l.is_active:
        state = "revoked"
    elif l.expires_at <= now:
        state = "expired"
    else:
        state = "active"
    return {
        "key": l.key, "email": l.email, "plan": l.plan, "state": state,
        "created_at": _iso(getattr(l, "created_at", None)), "expires_at": _iso(l.expires_at),
        "days_left": int((l.expires_at - now).total_seconds() // 86400) if state == "active" else 0,
        "device_bound": bool(l.activated_device_id), "payment_note": l.payment_note or "",
    }


def _source(l):
    note = (l.payment_note or "").lower()
    if note.startswith("free trial"):
        return "free_trial"
    if note.startswith("referral reward"):
        return "referral_reward"
    return "paid_or_other"


def _best_by_email(now):
    rank = {"team": 2, "pro": 1}
    best = {}
    for l in License.objects.filter(is_active=True):
        if l.expires_at <= now:
            continue
        cur = best.get(l.email.lower())
        if cur is None or (rank.get(l.plan, 0), l.expires_at) > (rank.get(cur.plan, 0), cur.expires_at):
            best[l.email.lower()] = l
    return best


def _find(key):
    try:
        return License.objects.get(key=(key or "").strip().upper())
    except License.DoesNotExist:
        return None


# ----------------------------------------------------------------- read endpoints
@admin_endpoint("GET")
def overview(request):
    now = timezone.now()
    User = get_user_model()
    users = _all_users()

    today = _utc_date(now)
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    per_day = {d: 0 for d in days}
    for u in users:
        d = _utc_date(u.date_joined)
        if d in per_day:
            per_day[d] += 1

    plans, sources, expiring = {"pro": 0, "team": 0}, {"paid_or_other": 0, "free_trial": 0, "referral_reward": 0}, []
    for l in License.objects.filter(is_active=True):
        if l.expires_at <= now:
            continue
        plans[l.plan] = plans.get(l.plan, 0) + 1
        sources[_source(l)] += 1
        if l.expires_at <= now + timedelta(days=7):
            expiring.append(l)
    expiring.sort(key=lambda l: l.expires_at)

    security = {
        "origin_secret": bool(getattr(settings, "ORIGIN_SECRET", "")),
        "relay_signature_required": bool(getattr(settings, "RELAY_REQUIRE_SIGNATURE", False)),
        "admin_totp_enabled": bool(getattr(settings, "ADMIN_TOTP_SECRET", "")),
        "https_redirect": bool(getattr(settings, "SECURE_SSL_REDIRECT", False)),
        "hsts_seconds": int(getattr(settings, "SECURE_HSTS_SECONDS", 0) or 0),
        "secure_cookies": bool(getattr(settings, "SESSION_COOKIE_SECURE", False) and getattr(settings, "CSRF_COOKIE_SECURE", False)),
        "debug": bool(getattr(settings, "DEBUG", False)),
    }
    return _j({
        "users_total": User.objects.count(),
        "users_last_7d": sum(per_day[d] for d in days[-7:]),
        "signups_14d": [{"date": d.isoformat(), "count": per_day[d]} for d in days],
        "licenses_active": plans, "licenses_by_source": sources,
        "expiring_7d": [_lic(l, now) for l in expiring[:20]],
        "referrals_total": ReferredUser.objects.count(),
        "security": security,
    })


@admin_endpoint("GET")
def security_alerts(request):
    """Anomaliya ogohlantirishlari: deduplikatsiyalangan, maxfiysiz, HMAC zanjirli."""
    return _j({
        "alerts": auditlog.recent_alerts(),
        "stats": auditlog.audit_stats(),
    })


@admin_endpoint("GET")
def users_list(request):
    """Foydalanuvchilar + ularning ALTB manzillari va bonus limiti."""
    q = (request.GET.get("q") or "").strip().lower()
    plan = (request.GET.get("plan") or "all").strip().lower()
    rows = _user_rows(q, plan)
    return _j({"users": rows[:100], "total_matching": len(rows), "truncated": len(rows) > 100})


@admin_endpoint("GET")
def users_csv(request):
    """Filtrga mos BARCHA foydalanuvchilar (100 ta cheklovisiz) тАФ CSV."""
    q = (request.GET.get("q") or "").strip().lower()
    plan = (request.GET.get("plan") or "all").strip().lower()
    rows = _user_rows(q, plan)[:10000]
    return csv_response(
        ["Email", "Joined", "Plan", "Expires", "Bonus names", "Name limit", "Names used", "Banned", "Addresses"],
        [[r["email"], r["joined"], r["plan"], r["expires_at"], r["bonus_names"], r["name_limit"],
          r["names_used"], r["is_banned"], "; ".join(a["url"] for a in r["addresses"])] for r in rows],
        "altb-users.csv",
    )


def _user_rows(q, plan_filter="all"):
    now = timezone.now()
    best = _best_by_email(now)
    accounts = {a.email.lower(): a for a in TunnelAccount.objects.all()}
    subs_by_email = {}
    for s in Subdomain.objects.all().order_by("-last_seen_at"):
        subs_by_email.setdefault(s.owner_email.lower(), []).append(s)
    users = {u.email.lower(): u for u in _all_users()}
    joined = {k: v.date_joined for k, v in users.items()}

    rows = []
    for email_l in set(joined) | set(accounts) | set(subs_by_email):
        if q and q not in email_l:
            continue
        acct = accounts.get(email_l)
        l = best.get(email_l)
        plan = l.plan if l else "free"
        if plan_filter != "all" and plan != plan_filter:
            continue
        bonus = max(0, min(int(acct.bonus_names if acct else 0), MAX_BONUS_NAMES))
        limit = PLAN_NAME_LIMITS.get(plan, DEFAULT_NAME_LIMIT) + bonus
        addresses = []
        for s in subs_by_email.get(email_l, [])[:200]:
            domain = s.domain or _default_domain()
            addresses.append({
                "name": s.name,
                "kind": s.kind,
                "domain": domain if s.kind == "altb" else "",
                "url": f"https://{s.name}" if s.kind == "custom" else f"https://{s.name}.{domain}",
                "is_online": s.is_online,
                "is_suspended": s.is_suspended,
            })
        rows.append({
            "email": users[email_l].email if email_l in users else (acct.email if acct else email_l),
            "joined": _iso(joined.get(email_l) or (acct.created_at if acct else None)),
            "plan": plan,
            "expires_at": _iso(l.expires_at) if l else None,
            "bonus_names": bonus,
            "name_limit": limit,
            "names_used": len(addresses),
            "addresses": addresses,
            "is_banned": bool(acct and acct.is_banned),
        })
    rows.sort(key=lambda r: (r["joined"] or ""), reverse=True)
    return rows


@admin_endpoint("POST")
def users_extra(request):
    """Foydalanuvchiga bepul qo'shimcha manzil berish: bonus 0..7."""
    data = _body(request)
    if data is None:
        return _j({"error": "Invalid request"}, status=400)
    email = (data.get("email") or "").strip().lower()
    if not EMAIL_RE.match(email):
        return _j({"error": "Enter a valid email address."}, status=400)
    bonus = data.get("bonus")
    if isinstance(bonus, bool):
        bonus = None
    elif isinstance(bonus, str) and bonus.strip().isdigit():
        bonus = int(bonus.strip())
    elif isinstance(bonus, float) and bonus.is_integer():
        bonus = int(bonus)
    if not isinstance(bonus, int) or not 0 <= bonus <= MAX_BONUS_NAMES:
        return _j({"error": f"Bonus must be a whole number from 0 to {MAX_BONUS_NAMES}."}, status=400)

    acct, _ = TunnelAccount.objects.get_or_create(email=email)
    acct.bonus_names = bonus
    acct.save(update_fields=["bonus_names"])
    lic = _best_by_email(timezone.now()).get(email)
    plan = lic.plan if lic else "free"
    return _j({
        "ok": True, "email": email, "bonus_names": bonus,
        "name_limit": PLAN_NAME_LIMITS.get(plan, DEFAULT_NAME_LIMIT) + bonus,
    })


@admin_endpoint("GET")
def licenses_list(request):
    q = (request.GET.get("q") or "").strip().lower()
    status = (request.GET.get("status") or "all").lower()
    rows, counts = _licenses_filtered(q, status)
    return _j({"licenses": rows[:200], "total_matching": len(rows), "truncated": len(rows) > 200, "counts": counts})


@admin_endpoint("GET")
def licenses_csv(request):
    """Filtrga mos BARCHA litsenziyalar (200 ta cheklovisiz) тАФ CSV."""
    q = (request.GET.get("q") or "").strip().lower()
    status = (request.GET.get("status") or "all").lower()
    rows, _ = _licenses_filtered(q, status)
    return csv_response(
        ["Key", "Email", "Plan", "State", "Created", "Expires", "Days left", "Payment note", "Device bound"],
        [[r["key"], r["email"], r["plan"], r["state"], r["created_at"], r["expires_at"], r["days_left"],
          r["payment_note"], r["device_bound"]] for r in rows[:10000]],
        "altb-licenses.csv",
    )


def _licenses_filtered(q, status):
    now = timezone.now()
    everything = [_lic(l, now) for l in License.objects.all().order_by("-created_at")[:2000]]
    counts = {"active": 0, "expired": 0, "revoked": 0}
    for r in everything:
        counts[r["state"]] += 1
    rows = [r for r in everything
            if (status == "all" or r["state"] == status)
            and (not q or q in r["email"].lower() or q in r["key"].lower())]
    return rows, counts


# ----------------------------------------------------------------- write endpoints
def _grant_email(lic, now):
    plan = lic.plan.capitalize()
    until = _utc_date(lic.expires_at).isoformat()
    return (f"Your ALTB {plan} plan is active until {until}.\n\n"
            f"To use it: install ALTB and sign in with this email ({lic.email}). {plan} turns on automatically.\n"
            f"If you prefer a key, it is: {lic.key}\n\n"
            f"ALTB {plan} tarifingiz {until} gacha faol. ALTB'ga shu email ({lic.email}) bilan kiring, tarif o'zi yoqiladi.\n"
            f"Kalit bilan kirmoqchi bo'lsangiz: {lic.key}\n\nтАФ ALTB")


@admin_endpoint("POST")
def grant(request):
    data = _body(request)
    if data is None:
        return _j({"error": "Invalid request"}, status=400)
    email = (data.get("email") or "").strip().lower()
    plan = data.get("plan", "pro")
    days = _days(data.get("days"))
    if not EMAIL_RE.match(email):
        return _j({"error": "Enter a valid email address."}, status=400)
    if plan not in ("pro", "team"):
        return _j({"error": "Plan must be pro or team."}, status=400)
    if days is None:
        return _j({"error": f"Days must be a whole number from 1 to {MAX_DAYS}."}, status=400)

    note = str(data.get("payment_note") or "")[:255]
    lic = License.create_license(email=email, plan=plan, days=days, payment_note=note)
    now = timezone.now()
    result = {"license": _lic(lic, now), "email_sent": False, "email_error": None}

    if data.get("notify"):
        try:
            send_mail(f"Your ALTB {plan.capitalize()} plan is active", _grant_email(lic, now),
                      settings.DEFAULT_FROM_EMAIL, [email], fail_silently=False)
            result["email_sent"] = True
        except Exception as e:                                    # litsenziya baribir yaratilgan
            result["email_error"] = str(e)[:200]
    return _j(result)


@admin_endpoint("POST")
def extend(request):
    data = _body(request)
    if data is None:
        return _j({"error": "Invalid request"}, status=400)
    days = _days(data.get("days"))
    if days is None:
        return _j({"error": f"Days must be a whole number from 1 to {MAX_DAYS}."}, status=400)
    lic = _find(data.get("key"))
    if lic is None:
        return _j({"error": "License key not found."}, status=404)
    if not lic.is_active:
        return _j({"error": "This license is revoked. Restore it first."}, status=409)
    now = timezone.now()
    lic.expires_at = max(lic.expires_at, now) + timedelta(days=days)      # muddati o'tgan bo'lsa, bugundan boshlanadi
    lic.save(update_fields=["expires_at"])
    return _j({"license": _lic(lic, now)})


def _set_active(request, active):
    data = _body(request)
    if data is None:
        return _j({"error": "Invalid request"}, status=400)
    lic = _find(data.get("key"))
    if lic is None:
        return _j({"error": "License key not found."}, status=404)
    if lic.is_active != active:
        lic.is_active = active
        lic.save(update_fields=["is_active"])
    return _j({"license": _lic(lic, timezone.now())})


@admin_endpoint("POST")
def revoke(request):
    return _set_active(request, False)


@admin_endpoint("POST")
def restore(request):
    return _set_active(request, True)


@admin_endpoint("POST")
def reminders(request):
    """
    Muddati aynan N kundan keyin (UTC sana bo'yicha) tugaydigan faol litsenziyalar egalariga eslatma.
    Kuniga BIR marta ishga tushiring (masalan cron-job.org), aks holda xat takrorlanadi.
    {"dry_run": true} faqat ro'yxatni qaytaradi, hech narsa yubormaydi.
    """
    data = _body(request)
    if data is None:
        return _j({"error": "Invalid request"}, status=400)
    days = _days(data.get("days"), default=3)
    if days is None:
        return _j({"error": f"Days must be a whole number from 1 to {MAX_DAYS}."}, status=400)
    now = timezone.now()
    target = _utc_date(now + timedelta(days=days))
    best = {}
    for l in License.objects.filter(is_active=True):
        if l.expires_at > now and _utc_date(l.expires_at) == target:
            cur = best.get(l.email.lower())
            if cur is None or (l.plan == "team", l.expires_at) > (cur.plan == "team", cur.expires_at):
                best[l.email.lower()] = l

    dry = bool(data.get("dry_run"))
    sent, failed = [], []
    if not dry:
        for email, l in best.items():
            plan, until = l.plan.capitalize(), target.isoformat()
            body = (f"Your ALTB {plan} plan expires on {until}.\nTo keep it, reply to this email and we will renew it.\n\n"
                    f"ALTB {plan} tarifingiz {until} kuni tugaydi. Davom ettirish uchun shu xatga javob yozing.\n\nтАФ ALTB")
            try:
                send_mail(f"Your ALTB {plan} plan expires in {days} days", body, settings.DEFAULT_FROM_EMAIL, [email], fail_silently=False)
                sent.append(email)
            except Exception as e:
                failed.append({"email": email, "error": str(e)[:120]})
    return _j({"dry_run": dry, "matching": len(best), "recipients": sorted(best), "sent": len(sent), "failed": failed})


# ----------------------------------------------------------------- the panel itself (same origin -> no CORS to configure)
def _panel_csp(html_bytes):
    text = html_bytes.decode("utf-8", errors="replace")
    def hashes(tag):
        out = []
        for m in re.finditer(rf"<{tag}(?![^>]*\bsrc=)[^>]*>(.*?)</{tag}>", text, re.S | re.I):
            dig = hashlib.sha256(m.group(1).encode("utf-8")).digest()
            out.append("sha256-" + base64.b64encode(dig).decode("ascii"))
        return " ".join("'" + h + "'" for h in out)
    script = hashes("script")
    style = hashes("style")
    return (
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        f"script-src 'self'{(' ' + script) if script else ''}; "
        f"style-src 'self' https://fonts.googleapis.com{(' ' + style) if style else ''}; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data:; connect-src 'self'; form-action 'self'"
    )


@csrf_exempt
def panel(request):
    denied = _origin_denied(request)
    if denied:
        return denied
    try:
        with open(PANEL_PATH, "rb") as f:
            html = f.read()
    except OSError:
        return _j({"error": "Admin panel file is missing."}, status=404)
    resp = HttpResponse(html, content_type="text/html; charset=utf-8")
    resp["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp["Pragma"] = "no-cache"
    resp["X-Frame-Options"] = "DENY"
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Referrer-Policy"] = "no-referrer"
    resp["Cross-Origin-Opener-Policy"] = "same-origin"
    resp["Cross-Origin-Resource-Policy"] = "same-origin"
    resp["X-Permitted-Cross-Domain-Policies"] = "none"
    resp["X-Robots-Tag"] = "noindex, nofollow"
    resp["Content-Security-Policy"] = _panel_csp(html)
    resp["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return resp
