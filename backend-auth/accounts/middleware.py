"""Kod tomonidagi lokal himoya qatlami (Cloudflare ishlatilmaydi)."""
import time

from django.core.cache import cache
from django.http import JsonResponse

try:
    from .netutil import client_ip
except ImportError:  # stub test muhiti
    from netutil import client_ip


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
    RISK_BLOCK_SCORE = 60
    SCANNER_POINTS = 8

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = (getattr(request, "path", "") or "").lower()
        if not path.startswith("/api/") or path == "/api/health/":
            return self._finish(request)

        ip = client_ip(request) or "unknown"
        bucket = int(time.time() // self.WINDOW)
        key = f"altb:api-guard:{ip}:{bucket}"
        # Scanner pathlari '/api' prefiksi bilan ham, ham undan keyin keladi.
        relative = path[len("/api"):] if path.startswith("/api") else path
        scanner_hit = any(
            p in (path, relative) or path.startswith(p) or relative.startswith(p)
            for p in self.SCANNER_PATHS
        )
        blocked = False

        try:
            rec = cache.get(key)
            if not isinstance(rec, dict):
                rec = {"count": 0, "score": 0}
            rec["count"] = int(rec.get("count", 0)) + 1
            if scanner_hit:
                rec["score"] = int(rec.get("score", 0)) + self.SCANNER_POINTS
            cache.set(key, rec, timeout=self.WINDOW + 60)
            blocked = (
                rec["count"] > self.MAX_REQUESTS
                or rec["score"] >= self.RISK_BLOCK_SCORE
            )
        except Exception:
            blocked = False  # fail-open: cache xatoligi xizmatni to'xtatmasin

        if scanner_hit and not blocked:
            resp = JsonResponse({"error": "Not found"}, status=404)
            resp["X-Robots-Tag"] = "noindex, nofollow"
            return self._finish(request, resp)
        if blocked:
            resp = JsonResponse(
                {"error": "Too many requests. Please try again later."}, status=429
            )
            resp["Retry-After"] = str(self.WINDOW)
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
