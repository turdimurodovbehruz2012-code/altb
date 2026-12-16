class ApiNoStoreMiddleware:
    """Sensitive API responses should not be cached by browsers/proxies."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resp = self.get_response(request)
        try:
            path = request.path or ""
            if path.startswith("/api/"):
                # Do not override explicit cache headers (e.g. health can be no-store anyway).
                if not resp.has_header("Cache-Control"):
                    resp["Cache-Control"] = "no-store"
                # Defensive defaults for API JSON.
                if not resp.has_header("X-Content-Type-Options"):
                    resp["X-Content-Type-Options"] = "nosniff"
        except Exception:
            pass
        return resp
