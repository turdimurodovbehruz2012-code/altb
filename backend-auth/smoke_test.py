#!/usr/bin/env python3
"""
Ishlab turgan backend'ni (lokal yoki Render) HAQIQIY Django va baza bilan tekshiradi.

  python smoke_test.py                                   -> http://localhost:8000/api
  python smoke_test.py https://NOM.onrender.com/api
  ADMIN_API_KEY=... python smoke_test.py URL             -> litsenziya oqimini ham tekshiradi
  python smoke_test.py URL --read-only                   -> bazaga hech narsa yozmaydi

Standart kutubxonadan boshqa narsa kerak emas. Chiqish kodi 0 = FAIL yo'q, 1 = kamida bitta FAIL.
DIQQAT: yozuvchi tekshiruvlar bazada 1 ta referral yozuvi va (ADMIN_API_KEY bo'lsa) 1 ta
sinov litsenziyasi (smoke+...@example.com) qoldiradi. Litsenziyani admin panelda bekor qiling.
"""
import json, os, secrets, sys, time, urllib.error, urllib.request

ORIGIN = os.environ.get("SMOKE_ORIGIN", "https://steady-gnome-747a0f.netlify.app")


def call(base, method, path, body=None, headers=None, timeout=90):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, status, hdrs = r.read().decode("utf-8", "replace"), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        raw, status, hdrs = e.read().decode("utf-8", "replace"), e.code, dict(e.headers)
    except Exception as e:                                   # ulanib bo'lmadi
        return 0, None, str(e), {}
    try: parsed = json.loads(raw)
    except Exception: parsed = None
    return status, parsed, raw, {k.lower(): v for k, v in hdrs.items()}


def run(base, admin_key=None, read_only=False, timeout=90):
    out = []
    def rec(level, name, detail=""): out.append((level, name, detail))
    C = lambda *a, **k: call(base, *a, timeout=timeout, **k)

    t0 = time.time(); st, js, raw, _ = C("GET", "/health/"); took = time.time() - t0
    if st == 0:
        rec("FAIL", "server reachable", raw[:120]); return out
    if st == 200 and js and js.get("ok") is True:
        rec("PASS", "GET /health/ answers {ok: true}")
        if took > 10: rec("WARN", "cold start", f"first response took {took:.0f}s (the free server was asleep)")
    else:
        rec("FAIL", "GET /health/", f"HTTP {st}: {raw[:100]}"); return out

    if base.startswith("http://") and "localhost" not in base and "127.0.0.1" not in base:
        rec("WARN", "HTTPS", "production should be served over https")

    # --- admin endpoint must be closed ---
    for label, hdr in (("no key", {}), ("wrong key", {"X-Admin-Key": "definitely-wrong-" + secrets.token_hex(4)})):
        st, js, raw, _ = C("POST", "/license/generate/", {"email": "x@example.com", "plan": "pro"}, hdr)
        if st == 403: rec("PASS", f"license/generate rejects {label}")
        elif st == 500: rec("WARN", f"license/generate ({label})", "ADMIN_API_KEY is not set on the server (closed, but you cannot issue licenses)")
        else: rec("FAIL", f"license/generate rejects {label}", f"HTTP {st} - ANYONE CAN MINT LICENSES" if st == 200 else f"HTTP {st}")

    # --- admin read API must be closed too, and the panel page must be served ---
    st, js, raw, _ = C("GET", "/admin/overview/")
    if st == 403: rec("PASS", "admin/overview is closed without the key")
    elif st == 500: rec("WARN", "admin/overview", "ADMIN_API_KEY is not set on the server (closed, but the panel cannot be used)")
    else: rec("FAIL", "admin/overview is closed without the key", f"HTTP {st}" + (" - ANYONE CAN READ YOUR USER STATS" if st == 200 else ""))
    st, _, raw, h = C("GET", "/admin/")
    ok = st == 200 and "text/html" in h.get("content-type", "") and "no-store" in h.get("cache-control", "") and "ALTB Admin" in raw
    rec("PASS" if ok else "FAIL", "admin panel page is served (HTML, no-store)", f"HTTP {st}")
    if admin_key:
        st, js, raw, _ = C("GET", "/admin/overview/", None, {"X-Admin-Key": admin_key})
        rec("PASS" if st == 200 and js and "users_total" in js else "FAIL", "admin/overview answers with the key", f"HTTP {st}: {raw[:80]}")
        st, js, raw, _ = C("GET", "/admin/licenses/", None, {"X-Admin-Key": admin_key})
        rec("PASS" if st == 200 and js and "counts" in js else "FAIL", "admin/licenses answers with the key", f"HTTP {st}: {raw[:80]}")

    # --- google sign-in must refuse a fake token ---
    st, js, raw, _ = C("POST", "/auth/google/", {"access_token": "not-a-real-token"})
    if st == 401: rec("PASS", "auth/google rejects a fake token (Google verified it)")
    elif st == 500 and "GOOGLE_CLIENT_ID" in raw: rec("WARN", "auth/google", "GOOGLE_CLIENT_ID not set on the server (closed, but Google sign-in cannot work)")
    else: rec("FAIL", "auth/google rejects a fake token", f"HTTP {st}: {raw[:100]}")

    # --- email-code flow input validation ---
    st, *_ = C("POST", "/auth/send-code/", {"email": "not-an-email"})
    rec("PASS" if st == 400 else "FAIL", "auth/send-code rejects an invalid email", f"HTTP {st}")
    st, *_ = C("POST", "/auth/verify-code/", {"email": f"nobody+{secrets.token_hex(3)}@example.com", "code": "000000"})
    rec("PASS" if st == 400 else "FAIL", "auth/verify-code rejects an unknown code", f"HTTP {st}")

    # --- session token must be unforgeable ---
    st, js, raw, _ = C("POST", "/license/mine/", {"token": "garbage.token"})
    rec("PASS" if st == 401 and js and js.get("code") == "invalid_token" else "FAIL",
        "license/mine rejects a forged token", f"HTTP {st}: {raw[:80]}")

    # --- CORS for the web sign-up page ---
    st, _, _, h = C("OPTIONS", "/auth/send-code/", None,
                    {"Origin": ORIGIN, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    if h.get("access-control-allow-origin") in (ORIGIN, "*"): rec("PASS", "CORS allows the website origin")
    else: rec("WARN", "CORS", f"{ORIGIN} is not allowed (join.html would fail from the website)")

    if read_only:
        rec("SKIP", "database-writing checks", "--read-only"); return out

    # --- real database round trips ---
    email = f"smoke+{secrets.token_hex(4)}@example.com"
    st, a, raw, _ = C("POST", "/referral/status/", {"email": email})
    st2, b, _, _ = C("POST", "/referral/status/", {"email": email})
    ok = st == 200 and a and a.get("code") and st2 == 200 and b and b.get("code") == a.get("code")
    rec("PASS" if ok else "FAIL", "referral code is created and stable (database works)", f"HTTP {st}/{st2}: {raw[:80]}")

    if not admin_key:
        rec("SKIP", "license lifecycle", "set ADMIN_API_KEY to test it"); return out

    adm = {"X-Admin-Key": admin_key}
    st, g, raw, _ = C("POST", "/license/generate/", {"email": email, "plan": "pro", "payment_note": "smoke test"}, adm)
    if not (st == 200 and g and g.get("key")):
        rec("FAIL", "license/generate with the real admin key", f"HTTP {st}: {raw[:100]}"); return out
    rec("PASS", "license/generate works with the admin key"); key = g["key"]

    st, act, raw, _ = C("POST", "/license/activate/", {"key": key, "device_id": "smoke-device-1"})
    rec("PASS" if st == 200 and act and act.get("plan") == "pro" else "FAIL", "activate on device 1", f"HTTP {st}: {raw[:80]}")
    st, *_ = C("POST", "/license/activate/", {"key": key, "device_id": "smoke-device-2"})
    rec("PASS" if st == 403 else "FAIL", "same key refused on device 2", f"HTTP {st}")
    st, *_ = C("POST", "/license/deactivate/", {"key": key, "device_id": "smoke-device-2"})
    rec("PASS" if st == 403 else "FAIL", "device 2 cannot release device 1's key", f"HTTP {st}")
    st, *_ = C("POST", "/license/deactivate/", {"key": key, "device_id": "smoke-device-1"})
    rec("PASS" if st == 200 else "FAIL", "device 1 releases its key", f"HTTP {st}")
    st, *_ = C("POST", "/license/activate/", {"key": key, "device_id": "smoke-device-2"})
    rec("PASS" if st == 200 else "FAIL", "after release, device 2 can activate", f"HTTP {st}")
    C("POST", "/license/deactivate/", {"key": key, "device_id": "smoke-device-2"})
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    read_only = "--read-only" in argv
    args = [a for a in argv if not a.startswith("--")]
    base = args[0] if args else "http://localhost:8000/api"
    print(f"Smoke test: {base}" + ("  (read-only)" if read_only else ""))
    res = run(base, os.environ.get("ADMIN_API_KEY"), read_only)
    for level, name, detail in res:
        print(f"  {level:<4}  {name}" + (f"  - {detail}" if detail else ""))
    fails = sum(1 for r in res if r[0] == "FAIL"); warns = sum(1 for r in res if r[0] == "WARN")
    print(f"\n{sum(1 for r in res if r[0]=='PASS')} passed, {warns} warnings, {fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
