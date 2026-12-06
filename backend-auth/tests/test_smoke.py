"""smoke_test.py ning o'zini soxta serverlarga qarshi sinaydi: to'g'ri server -> o'tadi, har bir nosoz xatti-harakat -> aniq FAIL."""
import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import smoke_test

ADMIN = "right-admin-key"

def serve(**flags):
    state = {"bound": None, "paths": [], "generated": 0}
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, status, body=None, headers=None):
            raw = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else b"")
            self.send_response(status)
            for k, v in (headers or {}).items(): self.send_header(k, v)
            self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
        def do_OPTIONS(self):
            h = {} if flags.get("no_cors") else {"Access-Control-Allow-Origin": self.headers.get("Origin", "*")}
            self._send(204, None, h)
        def do_GET(self):
            state["paths"].append(self.path); p = self.path.split("/api", 1)[-1]
            if p == "/admin/":
                if flags.get("panel_missing"): return self._send(404, {"error": "missing"})
                return self._send(200, b"<title>ALTB Admin</title>", {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"})
            if p.startswith("/admin/"):
                if flags.get("admin_open") or self.headers.get("X-Admin-Key") == ADMIN:
                    return self._send(200, {"users_total": 1, "counts": {"active": 0}})
                return self._send(403, {"error": "Forbidden"})
            self._send(200, {"ok": True})
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0)); b = json.loads(self.rfile.read(n) or b"{}")
            p = self.path.split("/api", 1)[1]; state["paths"].append(p)
            if p == "/license/generate/":
                if flags.get("open_generate") or self.headers.get("X-Admin-Key") == ADMIN:
                    state["generated"] += 1
                    return self._send(200, {"key": "ALTB-TEST", "email": b.get("email"), "plan": "pro"})
                return self._send(403, {"error": "Forbidden"})
            if p == "/auth/google/": return self._send(200, {"email": "x"}) if flags.get("google_open") else self._send(401, {"error": "bad"})
            if p == "/auth/send-code/": return self._send(400 if "@" not in b.get("email", "") else 200, {})
            if p == "/auth/verify-code/": return self._send(400, {})
            if p == "/license/mine/":
                return self._send(200, {"license": None}) if flags.get("mine_accepts_garbage") else self._send(401, {"code": "invalid_token"})
            if p == "/referral/status/": return self._send(200, {"code": "C" + str(abs(hash(b.get("email"))) % 10**6)})
            if p == "/license/activate/":
                if state["bound"] in (None, b.get("device_id")): state["bound"] = b.get("device_id"); return self._send(200, {"plan": "pro"})
                return self._send(403, {"error": "other device"})
            if p == "/license/deactivate/":
                if state["bound"] not in (None, b.get("device_id")): return self._send(403, {})
                if not flags.get("deactivate_noop"): state["bound"] = None
                return self._send(200, {"ok": True})
            self._send(404, {})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/api", state

def results(base, **kw): return smoke_test.run(base, timeout=5, **kw)
fails = lambda res: [n for l, n, _ in res if l == "FAIL"]

srv, base, st = serve()
res = results(base, admin_key=ADMIN)
assert not fails(res), fails(res)
assert sum(1 for l, *_ in res if l == "PASS") >= 18, res
print("1 correct server, full run -> no FAIL, 18+ checks passed       OK")
srv.shutdown()

srv, base, st = serve()
res = results(base, read_only=True)
assert not fails(res)
assert "/referral/status/" not in st["paths"] and st["generated"] == 0 and "/license/activate/" not in st["paths"]
assert "/license/generate/" in st["paths"]          # the *closed-door* probes still run, they just don't succeed
print("2 --read-only: no referral/activate, no successful generate    OK")
srv.shutdown()

srv, base, _ = serve(); res = results(base)           # no admin key
assert not fails(res) and any(l == "SKIP" and "license lifecycle" in n for l, n, _ in res)
print("3 without ADMIN_API_KEY the license flow is skipped, not failed OK")
srv.shutdown()

for flag, expect in (("open_generate", "license/generate rejects no key"),
                     ("google_open", "auth/google rejects a fake token"),
                     ("mine_accepts_garbage", "license/mine rejects a forged token"),
                     ("deactivate_noop", "after release, device 2 can activate"),
                     ("admin_open", "admin/overview is closed without the key"),
                     ("panel_missing", "admin panel page is served")):
    srv, base, _ = serve(**{flag: True}); res = results(base, admin_key=ADMIN)
    assert any(expect in n for n in fails(res)), (flag, fails(res))
    srv.shutdown()
print("4 six broken servers (open admin API / open google / forged token / no release / open admin stats / missing panel) each caught by name  OK")

srv, base, _ = serve(no_cors=True); res = results(base, admin_key=ADMIN)
assert not fails(res) and any(l == "WARN" and n == "CORS" for l, n, _ in res)
srv.shutdown()
print("5 missing CORS is a WARNING, not a failure                     OK")

res = smoke_test.run("http://127.0.0.1:9/api", timeout=2)
assert fails(res) == ["server reachable"] and len(res) == 1
print("6 unreachable server -> one clear FAIL, stops immediately      OK")
print("ALL 6 SMOKE-SCRIPT CHECKS PASSED")
