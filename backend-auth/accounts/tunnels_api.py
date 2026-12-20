"""
ALTB manzillar (nom.jprq.run / nom.altb.live) вЂ” relay serverni backend bilan bog'laydi.

RELAY uchun (sarlavha X-Relay-Key = settings.RELAY_API_KEY, kalitsiz HECH KIM kira olmaydi):
  POST /api/tunnel/claim/      { token, name?, domain?, custom_domain?, ip? }
       -> 200 { ok, name, kind, plan, email, domain, url, trial_ends_at, name_limit, bonus_names }
       -> 4xx { error, code, suggestions? }   code: invalid_token | banned | trial_ended |
                                              invalid_name | reserved | blocked | taken |
                                              suspended | name_limit | invalid_domain | invalid_suffix
  POST /api/tunnel/release/    { name, requests }
  GET  /api/tunnel/blocklist/  -> { names: [...] }  (to'xtatilgan nomlar + bloklangan egalar)

OMMAVIY:
  POST /api/abuse/report/      { url, reason, details?, contact_email? }

ADMIN (X-Admin-Key yoki sessiya tokeni): /api/admin/tunnels/, /api/admin/abuse/ va ularning amallari.

Qoidalar:
  - Faqat tizimga kirgan foydalanuvchi (imzolangan token) ALTB manzil oladi.
  - Free: 7 ta nom bepul (muddatsiz). Admin har bir foydalanuvchiga +7 tagacha bonus beradi.
    Pro: 5 ta nom, Team: 20 ta (bonus bilan birga).
  - Band nom so'ralsa -> 409 + o'xshash bo'sh nomlar.
  - 30 kun ishlatilmagan nom boshqaga o'tishi mumkin.
  - 24 soatda 3 xil IP'dan shikoyat kelsa nom avtomatik to'xtatiladi (admin qaytarishi mumkin).
"""
import hashlib
import hmac
import ipaddress
import re
import threading
import time
from datetime import timedelta
from urllib.parse import urlparse

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from . import auditlog, subdomains, tokens
from .admin_api import admin_endpoint, _body, _iso, csv_response
from .models import (
    AbuseReport, License, MAX_BONUS_NAMES, PLAN_NAME_LIMITS, Subdomain, TunnelAccount,
)

AUTO_SUSPEND_REPORTS = 3
REPORTS_PER_IP_HOUR = 5
REPORTS_PER_SUBDOMAIN_HOUR = 10
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MESSAGES = {
    "invalid_token": "Please sign in to ALTB again, then retry.",
    "banned": "This account can no longer create ALTB addresses.",
    "trial_ended": "Your free 7-day ALTB address has ended. Upgrade to Pro to keep it, or use a random link.",
    "invalid_name": "Use 3-30 letters, numbers or dashes (no dash at the start or end).",
    "reserved": "That name is reserved.",
    "blocked": "That name isn't allowed (it looks like a bank, brand or login page).",
    "taken": "That name is already taken.",
    "suspended": "This address was suspended after abuse reports. Contact support.",
    "name_limit": "You've reached the number of ALTB names for your plan. Release one in the admin or upgrade.",
    "invalid_domain": "Enter a valid domain you own, for example mysite.com.",
    "invalid_suffix": "Choose one of the available ALTB addresses (for example altb.bbroot.com).",
    "rate_limited": "Too many attempts. Please wait a bit and try again.",
    "not_found": "That address isn't on your account.",
}


def _public_domain():
    return getattr(settings, "ALTB_PUBLIC_DOMAIN", "altb.bbroot.com") or "altb.bbroot.com"


def public_domains():
    """Ruxsat etilgan suffixlar ro'yxati. ALTB_PUBLIC_DOMAIN doim birinchi bo'lib qo'shiladi."""
    raw = getattr(settings, "ALTB_PUBLIC_DOMAINS", "") or ""
    items = [d.strip().lower() for d in str(raw).split(",") if d.strip()]
    base = _public_domain().strip().lower()
    if base and base not in items:
        items.insert(0, base)
    return items or [base]


def name_limit_for(acct, plan):
    """Reja limiti + admin bergan bonus (0..7)."""
    extra = max(0, min(int(getattr(acct, "bonus_names", 0) or 0), MAX_BONUS_NAMES))
    return PLAN_NAME_LIMITS.get(plan, 1) + extra


def _fail(code, status, **extra):
    return JsonResponse({"error": MESSAGES.get(code, code), "code": code, **extra}, status=status)


_LOCAL_RL = {}
_LOCAL_RL_LOCK = threading.Lock()


def _local_ratelimit_hit(key, limit, window):
    """Cache ishlamaganda ham jarayon ichida fixed-window limit."""
    now = time.monotonic()
    with _LOCAL_RL_LOCK:
        if len(_LOCAL_RL) > 5000:
            for old in [k for k, (_n, exp) in _LOCAL_RL.items() if exp <= now]:
                _LOCAL_RL.pop(old, None)
        count, expires = _LOCAL_RL.get(key, (0, 0))
        if expires <= now:
            _LOCAL_RL[key] = (1, now + window)
            return False
        if count >= int(limit):
            return True
        _LOCAL_RL[key] = (count + 1, expires)
        return False


def _ratelimit_hit(key, limit, window_seconds):
    """Oddiy fixed-window limit. Cache xatosida lokal zaxira ishlaydi (fail-open emas)."""
    try:
        from django.core.cache import cache
        now_bucket = int(timezone.now().timestamp() // window_seconds)
        cache_key = f"rl:{key}:{now_bucket}"
        added = cache.add(cache_key, 1, timeout=window_seconds + 5)
        if added:
            return False
        try:
            return cache.incr(cache_key) > limit
        except Exception:
            current = cache.get(cache_key, 0) + 1
            cache.set(cache_key, current, timeout=window_seconds + 5)
            return current > limit
    except Exception:
        if _local_ratelimit_hit(f"rl:{key}", limit, window_seconds):
            auditlog.log_event("rate_limit_hit", kind=str(key).split(":", 1)[0],
                               limit=int(limit), window=int(window_seconds), fallback="local")
            return True
        return False


def token_endpoint(*methods):
    """Ilova to'g'ridan-to'g'ri chaqiradigan endpoint: relay kaliti emas,
    imzolangan foydalanuvchi tokeni bilan himoyalanadi (csrf_exempt)."""
    def deco(fn):
        @csrf_exempt
        def wrapper(request, *a, **k):
            if request.method not in methods:
                return JsonResponse({"error": "Method not allowed"}, status=405)
            ip = _client_ip(request) or "none"
            if _ratelimit_hit(f"token:{fn.__name__}:{ip}", 120, 60):
                return JsonResponse({"error": "Too many requests. Please try again later."}, status=429)
            return fn(request, *a, **k)
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


def _origin_denied(request):
    """Optional Cloudflare-origin check (defense-in-depth). When ORIGIN_SECRET is set,
    direct hits to the origin bypassing Cloudflare are rejected. Off by default so
    existing deployments keep working until the secret is configured on both sides."""
    expected = getattr(settings, "ORIGIN_SECRET", None) or ""
    if not expected:
        return None
    given = request.headers.get("X-Altb-Origin", "")
    if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        auditlog.log_event("origin_rejected", request=request, surface="relay")
        return JsonResponse({"error": "Forbidden"}, status=403)
    return None


# Cache ishlamagan taqdirda ham replay himoyasi jarayon ichida ishda qolsin.
_LOCAL_NONCES = {}
_NONCE_LIMIT = 4096
_NONCE_TTL = 310  # imzo oynasi (300 s) + kichik ilova


def _nonce_seen(key):
    """Nonce bir marta ishlatiladi. Cache bo'lmasa lokal zaxira ishlatiladi."""
    now = time.time()
    if len(_LOCAL_NONCES) > _NONCE_LIMIT:
        for old_key in [k for k, until in list(_LOCAL_NONCES.items()) if until < now]:
            _LOCAL_NONCES.pop(old_key, None)
    if _LOCAL_NONCES.get(key, 0) > now:
        return True
    try:
        from django.core.cache import cache

        if cache.get(key) is not None:
            return True
        cache.set(key, 1, timeout=_NONCE_TTL)
    except Exception:
        pass
    _LOCAL_NONCES[key] = now + _NONCE_TTL
    return False


def _signature_valid(request, expected):
    """X-Altb-Timestamp + X-Altb-Nonce + X-Altb-Signature HMAC tekshiruvi.

    Eski relay'lar nonce yubormasa, eski format (ts.method.path.body) qabul qilinadi.
    Nonce bo'lsa u imzoga kiritiladi va bir marta ishlatilishdan keyin esdan chiqariladi.
    """
    ts = request.headers.get("X-Altb-Timestamp", "")
    sig = request.headers.get("X-Altb-Signature", "")
    nonce = str(request.headers.get("X-Altb-Nonce", "") or "").strip()
    if nonce and (len(nonce) > 128 or not re.fullmatch(r"[A-Za-z0-9._-]+", nonce)):
        return False
    try:
        stamp = int(ts)
    except (TypeError, ValueError):
        return False
    if abs(time.time() - stamp) > 300:
        return False
    body = request.body or b""
    prefix = f"{stamp}." + (nonce + "." if nonce else "")
    msg = (prefix + f"{request.method}.{request.path}.").encode("utf-8") + bytes(body)
    mac = hmac.new(expected.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig.strip().lower(), mac):
        return False
    if nonce:
        replay_key = "relay:nonce:" + hmac.new(
            expected.encode("utf-8"), nonce.encode("utf-8"), hashlib.sha256
        ).hexdigest()[:32]
        if _nonce_seen(replay_key):
            auditlog.log_event("relay_signature_replayed", request=request)
            return False
    return True


def relay_endpoint(*methods):
    def deco(fn):
        @csrf_exempt
        def wrapper(request, *a, **k):
            denied = _origin_denied(request)
            if denied:
                return denied
            expected = getattr(settings, "RELAY_API_KEY", None)
            if not expected:
                return JsonResponse({"error": "Server misconfigured: RELAY_API_KEY not set."}, status=500)
            given = request.headers.get("X-Relay-Key", "")
            if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
                auditlog.log_event("relay_key_rejected", request=request)
                return JsonResponse({"error": "Forbidden"}, status=403)
            signed = bool(request.headers.get("X-Altb-Signature"))
            if signed and not _signature_valid(request, expected):
                auditlog.log_event("relay_signature_invalid", request=request)
                return JsonResponse({"error": "Forbidden"}, status=403)
            if getattr(settings, "RELAY_REQUIRE_SIGNATURE", False) and not signed:
                auditlog.log_event("relay_signature_missing", request=request)
                return JsonResponse({"error": "Forbidden"}, status=403)
            if request.method not in methods:
                return JsonResponse({"error": "Method not allowed"}, status=405)
            return fn(request, *a, **k)
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


def plan_for(email, now):
    rank = {"team": 2, "pro": 1}
    best = "free"
    for l in License.objects.filter(email__iexact=email, is_active=True):
        if l.expires_at > now and rank.get(l.plan, 0) > rank.get(best, 0):
            best = l.plan
    return best


def _is_taken_for(email, now):
    stale_before = now - timedelta(days=Subdomain.STALE_DAYS)

    def is_taken(name):
        s = Subdomain.objects.filter(name=name).first()
        if s is None or s.owner_email == email:
            return False
        return not (not s.is_suspended and not s.is_online and s.last_seen_at < stale_before)
    return is_taken


# ----------------------------------------------------------------- relay
@relay_endpoint("POST")
def claim(request):
    data = _body(request)
    if data is None:
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        email = tokens.read_token(data.get("token") or "", settings.SECRET_KEY)
    except tokens.TokenError:
        return _fail("invalid_token", 401)

    now = timezone.now()

    # Suiiste'molga qarshi: bitta email soatiga ko'pi bilan 120 marta claim.
    # (Ilova qayta ulanganda shu endpoint chaqiriladi ? 120 dan ko'p kerak emas.)
    rate_key = f"altb:claim:{email}:{int(now.timestamp() // 3600)}"
    try:
        used = int(cache.get(rate_key, 0) or 0) + 1
        cache.set(rate_key, used, timeout=3700)
    except Exception:
        used = 0
    if used > int(getattr(settings, "CLAIM_MAX_PER_HOUR", 120) or 120):
        return _fail("rate_limited", 429)

    # Bir xil IP dan ko'p akkaunt bilan "nom fermasi" ochishni sekinlashtirish.
    # IP relay tomonidan yuboriladi (ishonchliroq), bo'lmasa so'rov IP'si olinadi.
    req_ip = str(data.get("ip") or _client_ip(request) or "").strip()[:64]
    if req_ip:
        ip_key = f"altb:claimip:{req_ip}:{int(now.timestamp() // 3600)}"
        try:
            ip_used = int(cache.get(ip_key, 0) or 0) + 1
            cache.set(ip_key, ip_used, timeout=3700)
        except Exception:
            ip_used = 0
        if ip_used > int(getattr(settings, "CLAIM_IP_MAX_PER_HOUR", 120) or 120):
            return _fail("rate_limited", 429)

    acct, _ = TunnelAccount.objects.get_or_create(email=email)
    if req_ip and acct.last_ip != req_ip:
        acct.last_ip = req_ip
        try:
            acct.save(update_fields=["last_ip"])
        except Exception:
            pass
    if acct.is_banned:
        return _fail("banned", 403)
    if Subdomain.objects.filter(owner_email=email, is_suspended=True).exists():
        return _fail("suspended", 403)

    plan = plan_for(email, now)

    is_taken = _is_taken_for(email, now)
    custom = subdomains.normalize_domain(data.get("custom_domain"))
    chosen_domain = ""
    if custom:
        ok, code = subdomains.check_custom_domain(custom, _public_domain())
        for pd in public_domains():
            if custom == pd or custom.endswith("." + pd):
                ok, code = False, "invalid_domain"
        if not ok:
            return _fail(code, 400)
        name, kind = custom, "custom"
        if is_taken(name):
            return _fail("taken", 409, suggestions=[])
    else:
        kind = "altb"
        allowed_domains = public_domains()
        chosen_domain = (data.get("domain") or "").strip().lower() or allowed_domains[0]
        if chosen_domain not in allowed_domains:
            return _fail("invalid_suffix", 400, domains=allowed_domains)
        requested = subdomains.normalize(data.get("name"))
        if requested:
            ok, code = subdomains.check_name(requested)
            if not ok:
                return _fail(code, 400, suggestions=subdomains.suggest(requested, is_taken))
            if is_taken(requested):
                return _fail("taken", 409, suggestions=subdomains.suggest(requested, is_taken))
            name = requested
        else:
            own = Subdomain.objects.filter(owner_email=email, kind="altb").order_by("-last_seen_at").first()
            name = own.name if own else None
            while not name or is_taken(name):
                name = subdomains.random_name()

    try:
        with transaction.atomic():
            sub = Subdomain.objects.filter(name=name).first()
            if sub is not None and sub.owner_email != email:
                sub.delete()                                  # eskirgan (30+ kun) nom вЂ” is_taken() tasdiqlagan
                sub = None
            if sub is None:
                owned = list(Subdomain.objects.filter(owner_email=email, kind=kind).order_by("last_seen_at"))
                limit = name_limit_for(acct, plan)
                if len(owned) >= limit:
                    if plan != "free":
                        return _fail("name_limit", 409, owned=[o.name for o in owned])
                    for old in owned[: len(owned) - limit + 1]:   # Free: yangi nom eskisini almashtiradi
                        old.delete()
                sub = Subdomain.objects.create(name=name, kind=kind, owner_email=email, domain=chosen_domain)
            elif kind == "altb":
                sub.domain = chosen_domain                   # egasi suffixni almashtirsa, manzil ham ko'chadi
            sub.is_online = True
            sub.last_seen_at = now
            sub.save()
    except IntegrityError:
        return _fail("taken", 409, suggestions=subdomains.suggest(name, is_taken) if kind == "altb" else [])

    if plan == "free" and not acct.trial_started_at:
        acct.trial_started_at = now
    try:
        acct.last_ip = str(ipaddress.ip_address((data.get("ip") or "").strip()))
    except ValueError:
        pass
    acct.save()

    url = f"https://{sub.name}" if kind == "custom" else f"https://{sub.name}.{sub.domain or _public_domain()}"
    return JsonResponse({
        "ok": True, "name": sub.name, "kind": kind, "plan": plan, "email": email,
        "domain": sub.domain or "", "url": url,
        "trial_ends_at": _iso(acct.trial_ends_at()) if plan == "free" else None,
        "name_limit": name_limit_for(acct, plan), "bonus_names": acct.bonus_names,
    })


@relay_endpoint("POST")
def release(request):
    data = _body(request) or {}
    name = (data.get("name") or "").strip().lower()
    sub = Subdomain.objects.filter(name=name).first()
    if sub is None:
        return JsonResponse({"ok": False})
    try:
        n = max(0, min(int(data.get("requests") or 0), 10_000_000))
    except (TypeError, ValueError):
        n = 0
    sub.is_online = False
    sub.last_seen_at = timezone.now()
    sub.requests_total = (sub.requests_total or 0) + n
    sub.save()
    return JsonResponse({"ok": True})


def _address_json(s):
    """Bitta manzilni ilova uchun JSON ko'rinishiga aylantiradi."""
    domain = s.domain or (_public_domain() if s.kind == "altb" else "")
    url = f"https://{s.name}" if s.kind == "custom" else f"https://{s.name}.{domain}"
    return {
        "name": s.name, "kind": s.kind, "domain": domain, "url": url,
        "is_online": s.is_online, "is_suspended": s.is_suspended,
        "requests_total": s.requests_total or 0,
        "created_at": _iso(s.created_at), "last_seen_at": _iso(s.last_seen_at),
    }


def _email_from_request(data):
    """Token'ni tekshirib email qaytaradi. Xato bo'lsa (None, xato_javobi)."""
    raw = ((data or {}).get("token") or "")
    if len(raw) > 2048:
        return None, _fail("invalid_token", 401)
    try:
        return tokens.read_token(raw, settings.SECRET_KEY), None
    except tokens.TokenError:
        return None, _fail("invalid_token", 401)


@token_endpoint("POST")
def mine(request):
    """Ilovadagi "Mening manzillarim" bo'limi uchun: foydalanuvchining manzillari,
    tarifi va limiti. Token imzolangan bo'lishi shart."""
    data = _body(request)
    if data is None:
        return JsonResponse({"error": "Invalid request"}, status=400)
    email, err = _email_from_request(data)
    if err:
        return err

    now = timezone.now()
    acct, _ = TunnelAccount.objects.get_or_create(email=email)
    plan = plan_for(email, now)
    rows = list(Subdomain.objects.filter(owner_email=email).order_by("-last_seen_at", "id"))
    return JsonResponse({
        "ok": True, "email": email, "plan": plan,
        "name_limit": name_limit_for(acct, plan),
        "bonus_names": int(getattr(acct, "bonus_names", 0) or 0),
        "used": sum(1 for s in rows if s.kind == "altb"),
        "custom_count": sum(1 for s in rows if s.kind == "custom"),
        "trial_ends_at": _iso(acct.trial_ends_at()) if plan == "free" else None,
        "addresses": [_address_json(s) for s in rows],
    })


@token_endpoint("POST")
def delete_address(request):
    """Foydalanuvchi o'z manzilini o'chiradi (nom boshqalarga bo'shaydi)."""
    data = _body(request)
    if data is None:
        return JsonResponse({"error": "Invalid request"}, status=400)
    email, err = _email_from_request(data)
    if err:
        return err

    name = (data.get("name") or "").strip().lower()
    if not name or len(name) > 253:
        return _fail("invalid_name", 400)
    sub = Subdomain.objects.filter(name=name, owner_email=email).first()
    if sub is None:
        return _fail("not_found", 404)
    sub.delete()
    return JsonResponse({
        "ok": True, "deleted": name,
        "remaining": Subdomain.objects.filter(owner_email=email).count(),
    })


@relay_endpoint("GET")
def blocklist(request):
    banned = set(TunnelAccount.objects.filter(is_banned=True).values_list("email", flat=True))
    names = set(Subdomain.objects.filter(is_suspended=True).values_list("name", flat=True))
    if banned:
        names |= set(Subdomain.objects.filter(owner_email__in=banned).values_list("name", flat=True))
    return JsonResponse({"names": sorted(names)})


# ----------------------------------------------------------------- public abuse report
def _client_ip(request):
    from .netutil import client_ip

    return client_ip(request)


def subdomain_from_url(url):
    raw = (url or "").strip()
    if "://" not in raw:
        raw = "https://" + raw
    host = (urlparse(raw).hostname or "").lower()
    for pd in sorted(public_domains(), key=len, reverse=True):
        if host.endswith("." + pd):
            return host[: -len(pd) - 1].split(".")[-1]
    return host


@csrf_exempt
def report_abuse(request):
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)
    data = _body(request)
    if data is None:
        return JsonResponse({"error": "Invalid request"}, status=400)

    url = (data.get("url") or "").strip()[:500]
    reason = data.get("reason") or "other"
    details = (data.get("details") or "").strip()[:2000]
    contact = (data.get("contact_email") or "").strip().lower()[:254]
    if reason not in dict(AbuseReport.REASON_CHOICES):
        reason = "other"
    if contact and not EMAIL_RE.match(contact):
        return JsonResponse({"error": "Enter a valid contact email or leave it empty."}, status=400)
    sub_name = subdomain_from_url(url)
    if not url or not sub_name:
        return JsonResponse({"error": "Enter the full address you want to report."}, status=400)

    now = timezone.now()
    ip = _client_ip(request)
    if ip and AbuseReport.objects.filter(ip_address=ip, created_at__gte=now - timedelta(hours=1)).count() >= REPORTS_PER_IP_HOUR:
        return JsonResponse({"error": "Too many reports from this network. Try again later."}, status=429)
    # Bitta manzilga spam-shikoyat ham cheklanadi (auto-suspend suiiste'molini qiyinlashtiradi).
    if AbuseReport.objects.filter(subdomain=sub_name, created_at__gte=now - timedelta(hours=1)).count() >= REPORTS_PER_SUBDOMAIN_HOUR:
        return JsonResponse({"error": "This address has received too many reports recently. Try again later."}, status=429)

    AbuseReport.objects.create(url=url, subdomain=sub_name, reason=reason, details=details,
                               contact_email=contact, ip_address=ip)

    sub = Subdomain.objects.filter(name=sub_name).first()
    suspended = False
    if sub and not sub.is_suspended:
        ips = set(AbuseReport.objects.filter(subdomain=sub_name, status="open",
                                             created_at__gte=now - timedelta(hours=24)).values_list("ip_address", flat=True))
        if len({i for i in ips if i}) >= AUTO_SUSPEND_REPORTS:
            sub.is_suspended = True
            sub.suspend_reason = f"Auto: {AUTO_SUSPEND_REPORTS}+ abuse reports in 24h"
            sub.save()
            suspended = True
    return JsonResponse({"ok": True, "auto_suspended": suspended})


# ----------------------------------------------------------------- admin
def _sub_json(s, accounts, now, open_reports=None):
    acct = accounts.get(s.owner_email)
    plan = plan_for(s.owner_email, now)
    trial_end = acct.trial_ends_at() if acct else None
    return {
        "name": s.name, "kind": s.kind, "domain": s.domain or (_public_domain() if s.kind == "altb" else ""),
        "url": f"https://{s.name}.{s.domain or _public_domain()}" if s.kind == "altb" else f"https://{s.name}",
        "owner_email": s.owner_email, "plan": plan, "created_at": _iso(s.created_at), "last_seen_at": _iso(s.last_seen_at),
        "is_online": s.is_online, "requests_total": s.requests_total or 0,
        "is_suspended": s.is_suspended, "suspend_reason": s.suspend_reason or "",
        "owner_banned": bool(acct and acct.is_banned),
        "trial_ends_at": _iso(trial_end) if plan == "free" else None,
        "trial_expired": bool(plan == "free" and trial_end and trial_end <= now),
        "open_reports": (AbuseReport.objects.filter(subdomain=s.name, status="open").count()
                         if open_reports is None else open_reports),
    }


def _sub_status(row):
    if row["is_suspended"]:
        return "suspended"
    if row["owner_banned"]:
        return "banned"
    return "online" if row["is_online"] else "offline"


def _filtered_tunnels(request, cap):
    """q/status/plan bo'yicha filtr. cap вЂ” qaytariladigan qatorlar soni (JSON 300, CSV 10000)."""
    now = timezone.now()
    q = (request.GET.get("q") or "").strip().lower()
    status = (request.GET.get("status") or "all").strip().lower()
    plan_filter = (request.GET.get("plan") or "all").strip().lower()

    subs = list(Subdomain.objects.all().order_by("-last_seen_at")[:5000])
    if q:
        subs = [s for s in subs if q in s.name or q in s.owner_email.lower()]
    accounts = {a.email: a for a in TunnelAccount.objects.filter(email__in={s.owner_email for s in subs})}
    open_counts = {i["subdomain"]: i["n"] for i in
                   AbuseReport.objects.filter(status="open", subdomain__in={s.name for s in subs})
                   .values("subdomain").annotate(n=Count("id"))}
    rows = []
    for s in subs:
        row = _sub_json(s, accounts, now, open_counts.get(s.name, 0))
        if status != "all" and _sub_status(row) != status:
            continue
        if plan_filter != "all" and row["plan"] != plan_filter:
            continue
        rows.append(row)
        if len(rows) >= cap:
            break
    return rows


@admin_endpoint("GET")
def admin_tunnels(request):
    rows = _filtered_tunnels(request, 300)
    all_subs = Subdomain.objects.all()
    return JsonResponse({
        "tunnels": rows,
        "counts": {
            "total": all_subs.count(),
            "online": Subdomain.objects.filter(is_online=True).count(),
            "suspended": Subdomain.objects.filter(is_suspended=True).count(),
            "banned_accounts": TunnelAccount.objects.filter(is_banned=True).count(),
            "open_reports": AbuseReport.objects.filter(status="open").count(),
        },
    })


@admin_endpoint("GET")
def admin_tunnels_csv(request):
    """Filtrga mos BARCHA manzillar (300 ta cheklovisiz) вЂ” CSV."""
    rows = _filtered_tunnels(request, 10000)
    return csv_response(
        ["Address", "URL", "Kind", "Owner", "Plan", "Status", "Online", "Suspended", "Suspension reason",
         "Owner banned", "Requests", "Open reports", "Last seen", "Created"],
        [[r["name"], r["url"], r["kind"], r["owner_email"], r["plan"], _sub_status(r), r["is_online"],
          r["is_suspended"], r["suspend_reason"], r["owner_banned"], r["requests_total"], r["open_reports"],
          r["last_seen_at"], r["created_at"]] for r in rows],
        "altb-addresses.csv",
    )


@admin_endpoint("POST")
def admin_tunnel_action(request):
    data = _body(request) or {}
    action = data.get("action")
    if action in ("suspend", "unsuspend", "release"):
        sub = Subdomain.objects.filter(name=(data.get("name") or "").strip().lower()).first()
        if sub is None:
            return JsonResponse({"error": "No such name."}, status=404)
        if action == "release":
            sub.delete()
        else:
            sub.is_suspended = action == "suspend"
            sub.suspend_reason = (data.get("reason") or "Suspended by admin")[:255] if sub.is_suspended else ""
            sub.save()
        return JsonResponse({"ok": True})
    if action in ("ban", "unban"):
        email = (data.get("email") or "").strip().lower()
        if not EMAIL_RE.match(email):
            return JsonResponse({"error": "Enter a valid email."}, status=400)
        acct, _ = TunnelAccount.objects.get_or_create(email=email)
        acct.is_banned = action == "ban"
        acct.ban_reason = (data.get("reason") or "")[:255] if acct.is_banned else ""
        acct.save()
        return JsonResponse({"ok": True})
    if action == "reset_trial":
        email = (data.get("email") or "").strip().lower()
        acct = TunnelAccount.objects.filter(email=email).first()
        if acct is None:
            return JsonResponse({"error": "No such account."}, status=404)
        acct.trial_started_at = None
        acct.save()
        return JsonResponse({"ok": True})
    return JsonResponse({"error": "Unknown action."}, status=400)


def _abuse_rows(request, cap):
    status = request.GET.get("status") or "open"
    q = (request.GET.get("q") or "").strip().lower()
    qs = AbuseReport.objects.all().order_by("-created_at")
    if status in dict(AbuseReport.STATUS_CHOICES):
        qs = qs.filter(status=status)
    rows = list(qs[:5000 if q else 300])
    if q:
        rows = [r for r in rows
                if q in (r.subdomain or "").lower() or q in (r.reason or "").lower()
                or q in (r.details or "").lower() or q in (r.contact_email or "").lower()
                or q in (r.url or "").lower()]
    rows = rows[:cap]
    owners = {s.name: s for s in Subdomain.objects.filter(name__in={r.subdomain for r in rows})}
    return rows, owners


@admin_endpoint("GET")
def admin_abuse(request):
    rows, owners = _abuse_rows(request, 300)
    return JsonResponse({"reports": [{
        "id": r.id, "url": r.url, "subdomain": r.subdomain, "reason": r.reason, "details": r.details,
        "contact_email": r.contact_email, "created_at": _iso(r.created_at), "status": r.status,
        "owner_email": owners[r.subdomain].owner_email if r.subdomain in owners else None,
        "is_suspended": owners[r.subdomain].is_suspended if r.subdomain in owners else False,
    } for r in rows]})


@admin_endpoint("GET")
def admin_abuse_csv(request):
    """Filtrga mos BARCHA shikoyatlar (300 ta cheklovisiz) вЂ” CSV."""
    rows, owners = _abuse_rows(request, 10000)
    return csv_response(
        ["Date", "URL", "Address", "Reason", "Details", "Contact email", "Owner", "Address suspended", "Status"],
        [[_iso(r.created_at), r.url, r.subdomain, r.reason,
          (r.details or "").replace("\r", " ").replace("\n", " "), r.contact_email,
          owners[r.subdomain].owner_email if r.subdomain in owners else "",
          owners[r.subdomain].is_suspended if r.subdomain in owners else False, r.status] for r in rows],
        "altb-abuse-reports.csv",
    )


@admin_endpoint("POST")
def admin_abuse_resolve(request):
    data = _body(request) or {}
    status = data.get("status")
    if status not in ("resolved", "dismissed", "open"):
        return JsonResponse({"error": "Unknown status."}, status=400)
    r = AbuseReport.objects.filter(id=data.get("id")).first()
    if r is None:
        return JsonResponse({"error": "No such report."}, status=404)
    r.status = status
    r.save()
    return JsonResponse({"ok": True})
