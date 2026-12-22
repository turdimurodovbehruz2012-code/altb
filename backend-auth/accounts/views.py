"""
jprq — Email code request/verify views
---------------------------------------
Bu ikki endpoint frontend'dagi login oqimiga to'g'ridan-to'g'ri ulanadi:
  POST /api/auth/send-code/    { "email": "user@gmail.com" }
  POST /api/auth/verify-code/  { "email": "user@gmail.com", "code": "123456" }
"""

import json
import logging
import re
import hmac
import threading
import time
import urllib.request
import urllib.parse
from .mailer import send_mail, configured as mail_configured
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib.auth import get_user_model, login
from django.utils import timezone

from . import tokens
from . import auditlog
from .models import EmailVerificationCode, License, Referral, ReferredUser
from .netutil import client_ip


_LOCAL_RL = {}
_LOCAL_RL_LOCK = threading.Lock()


def _local_ratelimit_hit(key, limit, window):
    """Cache ishlamaganda ham jarayon ichida fixed-window limit (fail-closed)."""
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


def _ratelimit_hit(bucket, limit, window):
    """Fixed-window rate limit. Cache xato bersa ham limit ishlaydi."""
    key = f"rl:{bucket}"
    try:
        from django.core.cache import cache
        n = cache.get(key)
        if n is None:
            cache.set(key, 1, window)
            return False
        if int(n) >= int(limit):
            # Bucket ichida IP/email bo'lishi mumkin -> faqat tur qismini yozamiz.
            auditlog.log_event("rate_limit_hit", kind=str(bucket).split(":", 1)[0],
                               limit=int(limit), window=int(window))
            return True
        try:
            cache.incr(key)
        except Exception:
            cache.set(key, int(n) + 1, window)
        return False
    except Exception:
        if _local_ratelimit_hit(key, limit, window):
            auditlog.log_event("rate_limit_hit", kind=str(bucket).split(":", 1)[0],
                               limit=int(limit), window=int(window), fallback="local")
            return True
        return False


def _distinct_account_hit(bucket, value, limit, window):
    """Bitta IP'dan qisqa vaqtda juda ko'p TURLI account'ni sinash himoyasi.

    Oddiy rate-limit bitta email/kod uchun ishlaydi; bu esa 'email bomb' va
    credential stuffing'da har xil email bilan bir xil IP'dan yuborishni ushlaydi.
    Cache ishlamasa jarayon ichidagi zaxira limit ishlaydi (fail-open emas).
    """
    key = f"rl:{bucket}"
    value = str(value or "")[:254]
    if not value:
        return False
    try:
        from django.core.cache import cache

        seen = cache.get(key)
        if not isinstance(seen, list):
            seen = []
        if value in seen:
            return False
        if len(seen) >= int(limit):
            auditlog.log_event("distinct_account_limit", kind=bucket,
                               limit=int(limit), window=int(window))
            return True
        seen.append(value)
        cache.set(key, seen[:int(limit) + 1], window)
        return False
    except Exception:
        # Cache xatosida lokal zaxira: bir IP ko'p turli account sinashini to'sadi.
        with _LOCAL_RL_LOCK:
            now = time.monotonic()
            seen, expires = _LOCAL_RL.get(key, (set(), 0))
            if expires <= now or not isinstance(seen, set):
                seen, expires = set(), now + window
            if value in seen:
                return False
            if len(seen) >= int(limit):
                auditlog.log_event("distinct_account_limit", kind=bucket,
                                   limit=int(limit), window=int(window), fallback="local")
                _LOCAL_RL[key] = (seen, expires)
                return True
            seen.add(value)
            _LOCAL_RL[key] = (seen, expires)
            return False


def _no_store(resp):
    try:
        resp["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp["Pragma"] = "no-cache"
        resp["Vary"] = "Origin"
    except Exception:
        pass
    return resp


def _j(data, status=200):
    return _no_store(JsonResponse(data, status=status))

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
logger = logging.getLogger(__name__)


def health(request):
    """Render health-check / keep-warm ping. Ataylab bazaga murojaat qilmaydi."""
    return _j({"ok": True})


def get_client_ip(request):
    return client_ip(request)


def _origin_denied(request):
    """Ixtiyoriy Cloudflare origin himoyasi (ORIGIN_SECRET)."""
    expected = getattr(settings, "ORIGIN_SECRET", None) or ""
    if not expected:
        return None
    given = request.headers.get("X-Altb-Origin", "")
    if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        return _j({"error": "Forbidden"}, status=403)
    return None


@csrf_exempt  # Real loyihada CSRF'ni to'g'ri sozlash tavsiya etiladi (masalan SPA token orqali)
@require_POST
def send_code(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    email = (data.get("email") or "").strip().lower()
    ip = get_client_ip(request)
    if _ratelimit_hit(f"sendcode:{ip or 'none'}", 20, 600):
        return _j({"error": "Too many requests. Please try again later."}, status=429)
    if _ratelimit_hit(f"sendcode-email:{email or 'none'}", 5, 600):
        return _j({"error": "Too many code requests for this email. Please try again later."}, status=429)

    if not EMAIL_RE.match(email) or len(email) > 254:
        return _j({"error": "Enter a valid email address."}, status=400)
    if _distinct_account_hit(f"sendcode-emails:{ip or 'none'}", email, 10, 600):
        return _j({"error": "Too many different accounts from this network. Try again later."}, status=429)

    # XAVFSIZLIK: SMTP sozlanmagan bo'lsa, email-kod bilan kirish faqat
    # demo allowlist'idagi emaillarga ishlaydi. Boshqalarga aniq xabar
    # qaytaramiz (kod yuborilmaydi) — "sent" deb yolg'on aytmaymiz.
    demo_emails = getattr(settings, "ALTB_DEMO_EMAILS", []) or []
    smtp_ready = mail_configured()
    # Demo fallback faqat aniq allowlist bilan (fail-closed). Kod API javobida qaytarilmaydi.
    demo_allowed = getattr(settings, "ALTB_DEMO_CODE", False) and email in demo_emails
    if not smtp_ready and not demo_allowed:
        return _j({"error": "Email login isn't configured yet. Please sign in with Google."}, status=403)

    # 1) Bir email 1 daqiqada faqat 1 marta kod so'rashi mumkin
    recent = EmailVerificationCode.objects.filter(
        email=email, created_at__gte=timezone.now() - timezone.timedelta(seconds=60)
    ).exists()
    if recent:
        return _j({"error": "Please wait a minute before requesting another code."}, status=429)

    # 2) Bir email — kuniga ko'pi bilan 10 marta (uzoq muddatli spam'ning oldini olish)
    daily_email_count = EmailVerificationCode.objects.filter(
        email=email, created_at__gte=timezone.now() - timezone.timedelta(hours=24)
    ).count()
    if daily_email_count >= 10:
        return _j({"error": "Too many requests for this email today. Try again tomorrow."}, status=429)

    # 3) Bitta IP — soatiga ko'pi bilan 15 marta (turli soxta email'lar bilan spam qilishning oldini olish)
    if ip:
        hourly_ip_count = EmailVerificationCode.objects.filter(
            ip_address=ip, created_at__gte=timezone.now() - timezone.timedelta(hours=1)
        ).count()
        if hourly_ip_count >= 15:
            return _j({"error": "Too many requests from this network. Please try again later."}, status=429)

    verification = EmailVerificationCode.create_for_email(email, ip_address=ip)

    try:
        send_mail(
            subject="Your ALTB verification code",
            message=(
                f"Your ALTB verification code is: {verification.code}\n\n"
                f"This code expires in 10 minutes. If you didn't request this, "
                f"you can safely ignore this email."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # masalan: "jprq <no-reply@jprq.dev>"
            recipient_list=[email],
            fail_silently=False,
        )
    except Exception as exc:  # SMTP o'chgan/parol xato — 500 emas, tushunarli JSON qaytaramiz
        logger.warning("send-code SMTP failure for %s: %s", email, exc)
        verification.delete()  # kod yuborilmadi — 60 soniyalik limitni ham band qilmaymiz
        return _j({"error": "Couldn't send the email. Please try again in a minute."}, status=502)

    payload = {"status": "sent"}
    # XAVFSIZLIK: kod API javobida HECH QACHON qaytarilmaydi.
    # Demo rejim faqat server logida ko'rinadi (DEBUG), allowlist email uchun.
    demo_emails = getattr(settings, "ALTB_DEMO_EMAILS", []) or []
    if (
        getattr(settings, "ALTB_DEMO_CODE", False)
        and not mail_configured()
        and email in demo_emails
        and getattr(settings, "DEBUG", False)
    ):
        logger.warning("ALTB DEMO CODE for %s: %s (DEBUG only)", email, verification.code)
    return _j(payload)


@csrf_exempt
@require_POST
def establish_session(request, email, referral_code=""):
    """
    Email tasdiqlangandan keyin (kod orqali YOKI Google orqali) hisob
    yaratiladi/topiladi, sessiya ochiladi, taklif hisoblanadi. Ikkala
    kirish usuli ham shu bitta funksiyani chaqiradi.
    """
    User = get_user_model()
    user, created = User.objects.get_or_create(
        email=email,
        defaults={"username": email.split("@")[0]},
    )
    login(request, user)

    my_referral = Referral.get_or_create_for_email(email)

    if created and referral_code and referral_code != my_referral.code:
        process_referral_redemption(referral_code, email)

    return {
        "status": "verified",
        "redirect": "/app/tunnels/",
        "is_new_user": created,
        "referral_code": my_referral.code,
        "email": email,
        # Imzolangan sessiya tokeni: ilova shu bilan "bu email egasiman" deb isbotlaydi
        "token": tokens.make_token(email, settings.SECRET_KEY),
    }


@csrf_exempt
@require_POST
def verify_code(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    email = (data.get("email") or "").strip().lower()
    code = (data.get("code") or "").strip()
    referral_code = (data.get("referral_code") or "").strip().upper()
    ip = get_client_ip(request)
    if _ratelimit_hit(f"verify:{ip or 'none'}", 40, 600):
        return _j({"error": "Too many attempts. Please try again later."}, status=429)
    if len(email) > 254 or len(code) > 16 or len(referral_code) > 32:
        return _j({"error": "Invalid request."}, status=400)
    if _distinct_account_hit(f"verify-emails:{ip or 'none'}", email, 15, 600):
        return _j({"error": "Too many different accounts from this network. Try again later."}, status=429)

    verification = (
        EmailVerificationCode.objects
        .filter(email=email, is_used=False)
        .order_by("-created_at")
        .first()
    )

    if not verification or not verification.is_valid():
        auditlog.log_event("verify_code_rejected", request=request, reason="expired_or_missing")
        return _j({"error": "Code expired or not found. Request a new one."}, status=400)

    # Brute-force himoyasi: bitta kod uchun 5 tadan ko'p noto'g'ri urinish bo'lmasin.
    if verification.attempts >= 5:
        verification.is_used = True
        verification.save(update_fields=["is_used"])
        auditlog.log_event("verify_code_blocked", request=request, attempts=5)
        return _j({"error": "Too many incorrect attempts. Request a new code."}, status=429)

    if not hmac.compare_digest(str(verification.code), str(code)):
        verification.attempts += 1
        # 5-urinishda kodni butunlay yopamiz.
        if verification.attempts >= 5:
            verification.is_used = True
            verification.save(update_fields=["attempts", "is_used"])
        else:
            verification.save(update_fields=["attempts"])
        auditlog.log_event("verify_code_failed", request=request,
                           attempts=int(verification.attempts))
        return _j({"error": "Incorrect code."}, status=400)

    verification.is_used = True
    verification.save(update_fields=["is_used"])
    auditlog.log_event("verify_code_success", request=request, email=email)

    return _j(establish_session(request, email, referral_code))


@csrf_exempt
@require_POST
def google_auth(request):
    """
    POST /api/auth/google/  { "access_token": "...", "referral_code": "..." }

    Electron'dan kelgan Google access_token'ni biz MUSTAQIL ravishda
    Google'ning o'zidan tekshiramiz (Electron aytgan email'ga ishonmaymiz).
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    access_token = (data.get("access_token") or "").strip()
    referral_code = (data.get("referral_code") or "").strip().upper()

    if not access_token:
        auditlog.log_event("oauth_token_rejected", request=request, provider="google",
                           reason="missing")
        return _j({"error": "Missing access token."}, status=400)
    if len(access_token) > 512:
        auditlog.log_event("oauth_token_rejected", request=request, provider="google",
                           reason="oversized")
        return _j({"error": "Invalid token."}, status=400)
    ip = get_client_ip(request)
    if _ratelimit_hit(f"google:{ip or 'none'}", 30, 300):
        return _j({"error": "Too many requests. Please try again later."}, status=429)

    expected_client_id = getattr(settings, "GOOGLE_CLIENT_ID", None)
    if not expected_client_id:
        # Fail-closed: kalit sozlanmagan bo'lsa, hech kimni kiritmaymiz
        return _j({"error": "Server misconfigured: GOOGLE_CLIENT_ID not set."}, status=500)

    def truthy(v):
        return str(v).lower() == "true"

    # 1) Token QAYSI ILOVA uchun berilganini tekshiramiz (aud). Busiz, boshqa
    #    ilovaga berilgan Google token bilan bizga kirib olish mumkin bo'lardi.
    try:
        tokeninfo_req = urllib.request.Request(
            "https://oauth2.googleapis.com/tokeninfo",
            data=urllib.parse.urlencode({"access_token": access_token}).encode("utf-8"),
            method="POST",
        )
        token_data = json.loads(urllib.request.urlopen(tokeninfo_req, timeout=8).read().decode("utf-8"))
    except Exception:
        return _j({"error": "Couldn't verify this token with Google."}, status=401)

    if token_data.get("aud") != expected_client_id:
        return _j({"error": "This token wasn't issued for ALTB."}, status=401)

    if not token_data.get("email") or not truthy(token_data.get("email_verified")):
        return _j({"error": "Google account has no verified email."}, status=401)

    # 2) Ism va rasm uchun profilni olamiz (token header'da — URL'da emas, log'ga tushmasligi uchun)
    google_data = {}
    try:
        profile_req = urllib.request.Request(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": "Bearer " + access_token},
        )
        google_data = json.loads(urllib.request.urlopen(profile_req, timeout=8).read().decode("utf-8"))
    except Exception:
        pass  # ism/rasm bo'lmasa ham kirish ishlayveradi

    email = token_data["email"].strip().lower()
    result = establish_session(request, email, referral_code)
    result["name"] = google_data.get("name", "")
    result["picture"] = google_data.get("picture", "")
    return _j(result)


GITHUB_API = "https://api.github.com"


def _github_get(path, access_token):
    req = urllib.request.Request(
        GITHUB_API + path,
        headers={
            "Authorization": "Bearer " + access_token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ALTB-Desktop",
        },
    )
    return json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8"))


@csrf_exempt
@require_POST
def github_auth(request):
    """POST /api/auth/github/  { "access_token": "...", "referral_code": "..." }

    Desktop ilova GitHub device-flow orqali olgan access_token'ni yuboradi.
    Token'ni GitHub'ning o'zidan tekshiramiz va faqat tasdiqlangan email'ni
    qabul qilamiz (ilova aytgan email'ga ishonmaymiz).
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    access_token = (data.get("access_token") or "").strip()
    referral_code = (data.get("referral_code") or "").strip().upper()

    if not access_token:
        auditlog.log_event("oauth_token_rejected", request=request, provider="github",
                           reason="missing")
        return _j({"error": "Missing access token."}, status=400)
    if len(access_token) > 512:
        auditlog.log_event("oauth_token_rejected", request=request, provider="github",
                           reason="oversized")
        return _j({"error": "Invalid token."}, status=400)
    ip = get_client_ip(request)
    if _ratelimit_hit(f"github:{ip or 'none'}", 30, 300):
        return _j({"error": "Too many requests. Please try again later."}, status=429)

    try:
        profile = _github_get("/user", access_token)
    except Exception:
        return _j({"error": "Couldn't verify this token with GitHub."}, status=401)

    try:
        emails = _github_get("/user/emails", access_token)
    except Exception:
        return _j({
            "error": "Couldn't read your GitHub email. Sign in again and allow email access."
        }, status=401)

    pick = None
    for item in emails or []:
        if not isinstance(item, dict) or not item.get("verified"):
            continue
        if item.get("primary"):
            pick = item
            break
        if pick is None:
            pick = item

    if not pick:
        return _j({"error": "GitHub account has no verified email."}, status=401)

    email = pick["email"].strip().lower()
    result = establish_session(request, email, referral_code)
    result["name"] = profile.get("name") or profile.get("login") or ""
    result["picture"] = profile.get("avatar_url") or ""
    return _j(result)


# =====================================================================
# LITSENZIYA — Pro/Team faollashtirish
# =====================================================================
# POST /api/license/activate/  { "key": "ALTB-XXXX-XXXX-XXXX", "device_id": "..." }
# POST /api/license/status/    { "key": "ALTB-XXXX-XXXX-XXXX" }

@csrf_exempt
@require_POST
def activate_license(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    key = (data.get("key") or "").strip().upper()
    device_id = (data.get("device_id") or "").strip()
    ip = get_client_ip(request)
    if _ratelimit_hit(f"lic-act:{ip or 'none'}", 60, 600):
        return _j({"error": "Too many requests. Please try again later."}, status=429)
    if len(key) > 64 or len(device_id) > 128:
        return _j({"error": "Invalid request."}, status=400)

    try:
        license_obj = License.objects.get(key=key)
    except License.DoesNotExist:
        return _j({"error": "License key not found."}, status=404)

    if not license_obj.is_valid():
        return _j({"error": "This license has expired or was revoked."}, status=403)

    if not license_obj.activated_device_id:
        license_obj.activated_device_id = device_id
        license_obj.activated_at = timezone.now()
        license_obj.save(update_fields=["activated_device_id", "activated_at"])
    elif license_obj.activated_device_id != device_id:
        return _j({"error": "This license is already activated on another device."}, status=403)

    return _j({"status": "activated", "plan": license_obj.plan, "tunnel_limit": license_obj.tunnel_limit(), "expires_at": license_obj.expires_at.isoformat()})


@csrf_exempt
@require_POST
def license_mine(request):
    """
    POST /api/license/mine/  { "token": "<sessiya tokeni>" }
    -> { "license": { key, plan, tunnel_limit, expires_at } | null }

    Kalit ko'chirib qo'yish shart emas: admin litsenziyani EMAIL'ga bergan bo'lsa,
    egasi kirgach Pro avtomatik yoqiladi. Email'ga faqat imzolangan token orqali
    ishonamiz (so'rovdagi email'ga emas), shuning uchun birovning litsenziyasini
    so'rab bo'lmaydi. Qurilmaga bog'lanmaydi: hisob (email) o'zi kalit vazifasini o'taydi.
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    ip = get_client_ip(request)
    if _ratelimit_hit(f"lic-mine:{ip or 'none'}", 120, 600):
        return _j({"error": "Too many requests. Please try again later."}, status=429)

    raw_token = (data.get("token") or "")
    if len(raw_token) > 2048:
        return _j({"error": "Invalid request."}, status=400)
    try:
        email = tokens.read_token(raw_token, settings.SECRET_KEY)
    except tokens.TokenError:
        return _j({"error": "Your session expired. Please sign in again.", "code": "invalid_token"}, status=401)

    fresh_token = tokens.make_token(email, settings.SECRET_KEY)   # faol foydalanuvchi qayta kirmaydi
    rank = {"team": 2, "pro": 1}
    valid = [l for l in License.objects.filter(email__iexact=email, is_active=True) if l.is_valid()]
    if not valid:
        return _j({"license": None, "token": fresh_token})

    best = max(valid, key=lambda l: (rank.get(l.plan, 0), l.expires_at))
    return _j({"license": {"key": best.key, "plan": best.plan, "tunnel_limit": best.tunnel_limit(), "expires_at": best.expires_at.isoformat()}, "token": fresh_token})


@csrf_exempt
@require_POST
def license_deactivate(request):
    """
    POST /api/license/deactivate/  { "key": "...", "device_id": "..." }
    Kalitni SHU qurilmadan bo'shatadi, shunda uni boshqa qurilmada faollashtirish mumkin.
    Avval ilovadagi "Deactivate" faqat lokal o'chirardi, server kalitni eski qurilmaga
    bog'lab qo'yaverardi.
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    key = (data.get("key") or "").strip().upper()
    device_id = (data.get("device_id") or "").strip()
    ip = get_client_ip(request)
    if _ratelimit_hit(f"lic-deact:{ip or 'none'}", 60, 600):
        return _j({"error": "Too many requests. Please try again later."}, status=429)
    if len(key) > 64 or len(device_id) > 128:
        return _j({"error": "Invalid request."}, status=400)
    try:
        license_obj = License.objects.get(key=key)
    except License.DoesNotExist:
        return _j({"error": "License key not found."}, status=404)

    if license_obj.activated_device_id and license_obj.activated_device_id != device_id:
        return _j({"error": "This license is activated on a different device."}, status=403)

    license_obj.activated_device_id = None
    license_obj.save(update_fields=["activated_device_id"])
    return _j({"ok": True})


@csrf_exempt
@require_POST
def license_status(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    key = (data.get("key") or "").strip().upper()
    ip = get_client_ip(request)
    if _ratelimit_hit(f"lic-status:{ip or 'none'}", 120, 600):
        return _j({"valid": False, "plan": "free", "tunnel_limit": 1, "error": "rate_limited"}, status=429)
    if len(key) > 64:
        return _j({"valid": False, "plan": "free", "tunnel_limit": 1})

    try:
        license_obj = License.objects.get(key=key)
    except License.DoesNotExist:
        return _j({"valid": False, "plan": "free", "tunnel_limit": 1})

    if not license_obj.is_valid():
        return _j({"valid": False, "plan": "free", "tunnel_limit": 1})

    return _j({
        "valid": True,
        "plan": license_obj.plan,
        "tunnel_limit": license_obj.tunnel_limit(),
        "expires_at": license_obj.expires_at.isoformat(),
    })


@csrf_exempt
@require_POST
def generate_license(request):
    """
    Faqat admin uchun — foydalanuvchi to'lov qilgandan keyin (hozircha
    qo'lda, karta orqali) shu endpoint chaqirilib, litsenziya kaliti
    yaratiladi.

    HIMOYALANGAN: so'rov sarlavhasida to'g'ri X-Admin-Key bo'lmasa,
    endpoint ishlamaydi. Kalitni settings.py'da ADMIN_API_KEY sifatida
    (yoki .env orqali) o'rnatasiz — bu maxfiy, hech kimga aytmang.
    """
    denied = _origin_denied(request)
    if denied:
        return denied
    admin_key = request.headers.get("X-Admin-Key", "")
    expected_key = getattr(settings, "ADMIN_API_KEY", None)

    if not expected_key:
        # Agar ADMIN_API_KEY sozlanmagan bo'lsa, xavfsizlik uchun butunlay rad etamiz
        return _j({"error": "Server misconfigured: ADMIN_API_KEY not set."}, status=500)

    if not hmac.compare_digest(str(admin_key), str(expected_key)):
        return _j({"error": "Forbidden - invalid or missing admin key."}, status=403)
    ip = get_client_ip(request)
    if _ratelimit_hit(f"lic-gen:{ip or 'none'}", 30, 600):
        return _j({"error": "Too many requests. Please try again later."}, status=429)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    email = (data.get("email") or "").strip().lower()
    plan = data.get("plan", "pro")
    payment_note = data.get("payment_note", "")
    days_raw = data.get("days", 30)

    if not email or plan not in ("pro", "team"):
        return _j({"error": "Email and plan (pro or team) are required."}, status=400)
    if len(email) > 254 or len(str(payment_note)) > 500:
        return _j({"error": "Invalid request."}, status=400)
    try:
        days = int(days_raw)
    except (TypeError, ValueError):
        return _j({"error": "days must be a number."}, status=400)
    if days < 1 or days > 3650:
        return _j({"error": "days must be between 1 and 3650."}, status=400)

    license_obj = License.create_license(email=email, plan=plan, days=days, payment_note=str(payment_note)[:500])

    return _j({
        "key": license_obj.key,
        "email": license_obj.email,
        "plan": license_obj.plan,
        "expires_at": license_obj.expires_at.isoformat(),
    })


# =====================================================================
# TAKLIF QILISH TIZIMI (Referral)
# =====================================================================

def process_referral_redemption(referral_code, new_user_email):
    """
    Yangi foydalanuvchi kimningdir taklif kodi orqali ro'yxatdan
    o'tganda chaqiriladi. 3-chi (yoki har keyingi 3-chi) taklifda
    taklif qilganga avtomatik 1 oylik bepul Pro beriladi.
    """
    try:
        referral = Referral.objects.get(code=referral_code)
    except Referral.DoesNotExist:
        return  # noto'g'ri kod bo'lsa, sokin e'tiborsiz qoldiramiz

    # Bir email faqat bir marta "taklif qilingan" deb hisoblanadi
    if ReferredUser.objects.filter(referred_email=new_user_email).exists():
        return

    ReferredUser.objects.create(referral=referral, referred_email=new_user_email)

    count = referral.redeemed_count()
    milestones_reached = count // Referral.REFERRALS_NEEDED_FOR_REWARD
    milestones_already_rewarded = referral.last_rewarded_at_count // Referral.REFERRALS_NEEDED_FOR_REWARD

    if milestones_reached > milestones_already_rewarded:
        License.create_license(
            email=referral.owner_email,
            plan="pro",
            days=Referral.REWARD_DAYS,
            payment_note=f"Referral reward — {count} friends invited",
        )
        referral.last_rewarded_at_count = count
        referral.save(update_fields=["last_rewarded_at_count"])


@csrf_exempt
@require_POST
def referral_status(request):
    """
    POST /api/referral/status/  { "email": "user@gmail.com" }
    Foydalanuvchining taklif kodi va hozirgi holatini qaytaradi —
    auth-gate.html shu yerdan o'qib, "N/3 do'st taklif qilindi" deb ko'rsatadi.
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return _j({"error": "Invalid request"}, status=400)
    if not isinstance(data, dict):
        return _j({"error": "Invalid request"}, status=400)

    email = (data.get("email") or "").strip().lower()
    if not email:
        return _j({"error": "email talab qilinadi."}, status=400)
    ip = get_client_ip(request)
    if _ratelimit_hit(f"ref-status:{ip or 'none'}", 60, 600):
        return _j({"error": "Too many requests. Please try again later."}, status=429)
    if len(email) > 254:
        return _j({"error": "Invalid request."}, status=400)

    referral = Referral.get_or_create_for_email(email)
    count = referral.redeemed_count()
    remainder = count % Referral.REFERRALS_NEEDED_FOR_REWARD
    remaining_for_next_reward = (
        0 if remainder == 0 and count > 0 and count == referral.last_rewarded_at_count
        else Referral.REFERRALS_NEEDED_FOR_REWARD - remainder
    )

    return _j({
        "code": referral.code,
        "redeemed_count": count,
        "needed_for_next_reward": Referral.REFERRALS_NEEDED_FOR_REWARD,
        "remaining_for_next_reward": remaining_for_next_reward,
    })
