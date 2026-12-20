"""Kod tomonidagi lokal himoya qatlami (Cloudflare ishlatilmaydi)."""
import os
import re
import time
from urllib.parse import unquote

from django.core.cache import cache
from django.http import JsonResponse

from . import auditlog

try:
    from .netutil import client_ip
except ImportError:  # stub test muhiti
    from netutil import client_ip


class BaselineSecurityHeadersMiddleware:
    """Barcha javoblarga (API, admin, health, xato sahifalari) asosiy himoya headerlari."""

    HEADERS = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
        "X-Permitted-Cross-Domain-Policies": "none",
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resp = self.get_response(request)
        try:
            for name, value in self.HEADERS.items():
                if not resp.has_header(name):
                    resp[name] = value
        except Exception:
            pass
        return resp


class ApiNoStoreMiddleware:
    """Sensitive API responses should not be cached by browsers/proxies."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resp = self.get_response(request)
        try:
            path = request.path or ""
            if path.startswith("/api/"):
                if not resp.has_header("Cache-Control"):
                    resp["Cache-Control"] = "no-store"
                if not resp.has_header("X-Content-Type-Options"):
                    resp["X-Content-Type-Options"] = "nosniff"
                if not resp.has_header("Referrer-Policy"):
                    resp["Referrer-Policy"] = "no-referrer"
                if not resp.has_header("Permissions-Policy"):
                    resp["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if not resp.has_header("Cross-Origin-Opener-Policy"):
                    resp["Cross-Origin-Opener-Policy"] = "same-origin"
                if not resp.has_header("Cross-Origin-Resource-Policy"):
                    resp["Cross-Origin-Resource-Policy"] = "same-origin"
                if not resp.has_header("X-Permitted-Cross-Domain-Policies"):
                    resp["X-Permitted-Cross-Domain-Policies"] = "none"
        except Exception:
            pass
        return resp


class ApiGuardMiddleware:
    """Lokal WAF: IP bo'yicha risk-scoring, scanner va Flood himoyasi.

    Tashqi xizmat yo'q: faqat Django cache (Render'da LocMem) va oddiy qoidalar.
    Cache ishlamasa himoya fail-open bo'ladi (xizmat to'xtab qolmaydi).
    """

    SCANNER_PATHS = (
        "/.env", "/.git", "/wp-login.php", "/wp-admin", "/xmlrpc.php",
        "/phpinfo.php", "/phpmyadmin", "/cgi-bin/", "/actuator", "/shell",
        "/config.json", "/admin.php", "/setup.php", "/.aws",
    )
    WINDOW = 600
    MAX_REQUESTS = 400
    # Katta body bilan memory exhaustion qilishning oldini oladi (256 KB default).
    MAX_BODY_BYTES = int(os.environ.get("ALTB_API_MAX_BODY", "262144"))
    RISK_BLOCK_SCORE = 60
    SCANNER_POINTS = 8
    MALICIOUS_UA_POINTS = 20
    BOT_UA_POINTS = 4
    ATTACK_POINTS = 12
    MALICIOUS_UA_RE = re.compile(
        r"(sqlmap|nikto|nmap|masscan|acunetix|nessus|burp|zgrab|scrapy|dirbuster)", re.I)
    BOT_UA_RE = re.compile(
        r"(python-requests|curl|wget|go-http-client|httpie|scanner|crawler|spider)", re.I)
    ATTACK_RE = re.compile(
        r"(union\s+select|or\s+1\s*=\s*1|<script|document\.cookie|\.\.\/|%2e%2e%2f|"
        r"xp_cmdshell|sleep\s*\(|benchmark\s*\(|etc\/passwd|win\.ini)", re.I)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = (getattr(request, "path", "") or "").lower()
        if not path.startswith("/api/") or path == "/api/health/":
            return self._finish(request)

        meta = getattr(request, "META", {}) or {}
        try:
            body_len = int(meta.get("CONTENT_LENGTH") or 0)
        except (TypeError, ValueError):
            body_len = 0
        if body_len > self.MAX_BODY_BYTES:
            auditlog.log_event("api_body_rejected", request=request,
                               size=body_len, limit=self.MAX_BODY_BYTES)
            resp = JsonResponse({"error": "Payload too large."}, status=413)
            return self._finish(request, resp)

        # Faqat JSON qabul qilamiz: form-based CSRF va scanner payload'lari rad etiladi.
        if str(getattr(request, "method", "")).upper() in ("POST", "PUT", "PATCH"):
            ctype = str(meta.get("CONTENT_TYPE") or "").split(";", 1)[0].strip().lower()
            if ctype != "application/json" and (ctype or body_len > 0):
                auditlog.log_event("api_content_type_rejected", request=request,
                                   content_type=(ctype or "missing")[:60])
                resp = JsonResponse({"error": "Expected application/json."}, status=415)
                return self._finish(request, resp)

        ip = client_ip(request) or "unknown"
        bucket = int(time.time() // self.WINDOW)
        key = f"altb:api-guard:{ip}:{bucket}"
        # Scanner pathlari '/api' prefiksi bilan ham, ham undan keyin keladi.
        relative = path[len("/api"):] if path.startswith("/api") else path
        scanner_hit = any(
            p in (path, relative) or path.startswith(p) or relative.startswith(p)
            for p in self.SCANNER_PATHS
        )
        ua = str(meta.get("HTTP_USER_AGENT") or "")
        query = str(meta.get("QUERY_STRING") or "")
        malicious_ua = bool(ua and self.MALICIOUS_UA_RE.search(ua))
        bot_ua = bool(ua and not malicious_ua and self.BOT_UA_RE.search(ua))
        attack_hit = bool(self.ATTACK_RE.search(unquote(path + "?" + query)))
        blocked = False

        try:
            rec = cache.get(key)
            if not isinstance(rec, dict):
                rec = {"count": 0, "score": 0}
            rec["count"] = int(rec.get("count", 0)) + 1
            score = int(rec.get("score", 0))
            if scanner_hit:
                score += self.SCANNER_POINTS
            if malicious_ua:
                score += self.MALICIOUS_UA_POINTS
            elif bot_ua:
                score += self.BOT_UA_POINTS
            if attack_hit:
                score += self.ATTACK_POINTS
            rec["score"] = score
            cache.set(key, rec, timeout=self.WINDOW + 60)
            blocked = (
                rec["count"] > self.MAX_REQUESTS
                or rec["score"] >= self.RISK_BLOCK_SCORE
            )
        except Exception:
            # Fail-closed faqat aniq xavfli so'rovlar uchun; oddiy trafikni bloklamaymiz.
            blocked = scanner_hit or attack_hit or malicious_ua
            if blocked:
                auditlog.log_event("api_guard_cache_error", request=request, reason="fallback_block")

        if blocked or malicious_ua:
            auditlog.log_event("api_guard_blocked", request=request,
                               reason="malicious_ua" if malicious_ua else "risk_or_flood")
            resp = JsonResponse(
                {"error": "Too many requests. Please try again later."}, status=429
            )
            resp["Retry-After"] = str(self.WINDOW)
            return self._finish(request, resp)
        if scanner_hit or attack_hit:
            auditlog.log_event("api_guard_probe", request=request,
                               reason="scanner" if scanner_hit else "attack_pattern")
            resp = JsonResponse({"error": "Not found"}, status=404)
            resp["X-Robots-Tag"] = "noindex, nofollow"
            return self._finish(request, resp)
        return self._finish(request)

    def _finish(self, request, resp=None):
        resp = resp if resp is not None else self.get_response(request)
        try:
            path = request.path or ""
            if path.startswith("/api/"):
                if not resp.has_header("Cache-Control"):
                    resp["Cache-Control"] = "no-store"
                if not resp.has_header("X-Content-Type-Options"):
                    resp["X-Content-Type-Options"] = "nosniff"
                if not resp.has_header("Referrer-Policy"):
                    resp["Referrer-Policy"] = "no-referrer"
                if not resp.has_header("Permissions-Policy"):
                    resp["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if not resp.has_header("Cross-Origin-Opener-Policy"):
                    resp["Cross-Origin-Opener-Policy"] = "same-origin"
        except Exception:
            pass
        return resp
