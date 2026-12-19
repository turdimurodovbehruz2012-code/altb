import json, types
from datetime import datetime, timedelta, timezone as tz
from unittest import mock
from stub_django import load_views, settings, mail_outbox
views = load_views()
from accounts import admin_api as A

from fake_orm import *
from fake_orm import reset as _reset

def req(method="GET", params=None, body=None, key="right-key"):
    raw = body if isinstance(body, bytes) else json.dumps(body or {}).encode()
    return types.SimpleNamespace(method=method, GET=params or {}, body=raw, headers={"X-Admin-Key": key} if key is not None else {})
def reset(): _reset(); mail_outbox.clear()
J = lambda r: json.loads(r.content) if hasattr(r, "content") and isinstance(r.content, (bytes, str)) else r.data

settings.ADMIN_API_KEY = "right-key"
with mock.patch.object(A, "timezone", CLOCK), mock.patch.object(A, "License", FakeLicense), \
     mock.patch.object(A, "get_user_model", lambda: FakeUserModel), mock.patch.object(A, "ReferredUser", FakeReferred):

    # 1 auth on every endpoint, fail-closed when unset
    ENDPOINTS = [(A.overview, "GET"), (A.users_list, "GET"), (A.users_csv, "GET"), (A.licenses_list, "GET"),
                 (A.licenses_csv, "GET"), (A.grant, "POST"),
                 (A.extend, "POST"), (A.revoke, "POST"), (A.restore, "POST"), (A.reminders, "POST")]
    for fn, m in ENDPOINTS:
        assert fn(req(m, key=None)).status_code == 403, fn.__name__
        assert fn(req(m, key="wrong")).status_code == 403, fn.__name__
        assert fn(req(m, key="wrong-é")).status_code == 403, fn.__name__           # ASCII bo'lmagan kalit ham yiqitmaydi
    del settings.ADMIN_API_KEY
    for fn, m in ENDPOINTS: assert fn(req(m)).status_code == 500, fn.__name__
    settings.ADMIN_API_KEY = "right-key"
    print("1 all 10 endpoints: no/wrong/non-ASCII key -> 403; key unset -> 500   OK")

    assert A.overview(req("POST")).status_code == 405 and A.grant(req("GET")).status_code == 405
    print("2 wrong HTTP method -> 405                                         OK")

    # 3 overview
    reset()
    USERS += [U("a@x.co", 0), U("b@x.co", 0), U("c@x.co", 3), U("d@x.co", 13), U("e@x.co", 20)]
    FakeLicense.DB += [Lic("a@x.co", "pro", 30, "Humo ***1234"), Lic("b@x.co", "pro", 5, "Free trial — no payment received"),
                       Lic("c@x.co", "team", 10, "Referral reward — 3 friends invited"), Lic("d@x.co", "pro", -1, "old"),
                       Lic("e@x.co", "team", 20, "x", active=False), Lic("f@x.co", "pro", 2, "Uzcard")]
    d = J(A.overview(req()))
    assert d["users_total"] == 5 and len(d["signups_14d"]) == 14 and d["signups_14d"][-1] == {"date": "2026-10-24", "count": 2}
    assert sum(x["count"] for x in d["signups_14d"]) == 4 and d["users_last_7d"] == 3
    assert d["licenses_active"] == {"pro": 3, "team": 1}
    assert d["licenses_by_source"] == {"paid_or_other": 2, "free_trial": 1, "referral_reward": 1}
    assert [x["email"] for x in d["expiring_7d"]] == ["f@x.co", "b@x.co"] and d["referrals_total"] == 4
    sec = d["security"]
    assert sec["admin_totp_enabled"] is False and sec["debug"] is False
    assert "origin_secret" in sec and "relay_signature_required" in sec and "hsts_seconds" in sec
    print("3 overview: users, 14-day signups, active plans, sources, expiring + security    OK")

    # 4 users
    reset()
    USERS += [U("Ali@X.co", 1), U("bek@x.co", 2), U("cher@x.co", 3)]
    FakeLicense.DB += [Lic("ali@x.co", "pro", 15), Lic("ALI@x.co", "team", 3), Lic("bek@x.co", "pro", -2)]
    r = J(A.users_list(req(params={"q": "ALI"})))
    assert [u["email"] for u in r["users"]] == ["Ali@X.co"] and r["users"][0]["plan"] == "team"
    allr = {u["email"]: u["plan"] for u in J(A.users_list(req()))["users"]}
    assert allr == {"Ali@X.co": "team", "bek@x.co": "free", "cher@x.co": "free"}
    USERS[:] = [U(f"u{i}@x.co", 1) for i in range(120)]
    r = J(A.users_list(req()))
    assert len(r["users"]) == 100 and r["total_matching"] == 120 and r["truncated"] is True
    csv = A.users_csv(req(params={"q": "u0@x.co"}))
    assert csv.status_code == 200 and csv.content.startswith("\ufeff") and "u0@x.co" in csv.content
    assert "Email" in csv.content and csv.headers["Content-Disposition"] == 'attachment; filename="altb-users.csv"'
    print("4 users: case-insensitive search, best plan (team>pro), expired=free, 100 cap  OK")

    # 5 licenses
    reset()
    FakeLicense.DB += [Lic("a@x.co", "pro", 10, "n1", device="dev1", ago=5), Lic("b@x.co", "team", -3, "n2", ago=4),
                       Lic("c@x.co", "pro", 20, "n3", active=False, ago=3), Lic("d@x.co", "pro", 7, "n4", ago=1)]
    r = J(A.licenses_list(req()))
    assert [x["email"] for x in r["licenses"]] == ["d@x.co", "c@x.co", "b@x.co", "a@x.co"]
    assert r["counts"] == {"active": 2, "expired": 1, "revoked": 1}
    st = {x["email"]: x for x in r["licenses"]}
    assert st["a@x.co"]["device_bound"] and st["a@x.co"]["days_left"] == 10 and st["b@x.co"]["state"] == "expired" and st["b@x.co"]["days_left"] == 0
    assert [x["email"] for x in J(A.licenses_list(req(params={"status": "revoked"})))["licenses"]] == ["c@x.co"]
    key_b = FakeLicense.DB[1].key                                            # kalitlar fayl bo'yicha ketma-ket raqamlanadi
    assert [x["email"] for x in J(A.licenses_list(req(params={"q": key_b[-4:].lower()})))["licenses"]] == ["b@x.co"]
    assert [x["email"] for x in J(A.licenses_list(req(params={"q": "D@X", "status": "active"})))["licenses"]] == ["d@x.co"]
    print("5 licenses: newest first, state/days_left/device, status + key/email search   OK")

    # 6 grant
    reset()
    for bad, msg in (({"email": "nope", "plan": "pro"}, "valid email"), ({"email": "a@x.co", "plan": "gold"}, "pro or team"),
                     ({"email": "a@x.co", "days": 0}, "1 to 366"), ({"email": "a@x.co", "days": 367}, "1 to 366"),
                     ({"email": "a@x.co", "days": "x"}, "1 to 366"), ({"email": "a@x.co", "days": 1.5}, "1 to 366"),
                     ({"email": "a@x.co", "days": True}, "1 to 366")):
        r = A.grant(req("POST", body=bad)); assert r.status_code == 400 and msg in J(r)["error"], bad
    assert A.grant(req("POST", body=b"nope")).status_code == 400 and not FakeLicense.DB
    r = J(A.grant(req("POST", body={"email": "  Dilnoza@X.co ", "plan": "pro", "days": "45", "payment_note": "x" * 400})))
    lic = FakeLicense.DB[0]
    assert lic.email == "dilnoza@x.co" and lic.expires_at == NOW + D(days=45) and len(lic.payment_note) == 255
    assert r["license"]["key"] == lic.key and r["email_sent"] is False and not mail_outbox
    r = J(A.grant(req("POST", body={"email": "n@x.co", "plan": "team", "notify": True})))
    assert r["email_sent"] and mail_outbox[0]["to"] == ["n@x.co"] and FakeLicense.DB[1].key in mail_outbox[0]["message"]
    with mock.patch.object(A, "send_mail", side_effect=RuntimeError("smtp down")):
        r = J(A.grant(req("POST", body={"email": "m@x.co", "notify": True})))
    assert r["email_sent"] is False and "smtp down" in r["email_error"] and len(FakeLicense.DB) == 3
    print("6 grant: 7 invalid inputs refused; trimmed/lowercased; 255-char note; email + SMTP failure OK")

    # 7 extend
    reset()
    act, exp, rev = Lic("a@x.co", "pro", 10), Lic("b@x.co", "pro", -5), Lic("c@x.co", "pro", 10, active=False)
    FakeLicense.DB += [act, exp, rev]
    r = J(A.extend(req("POST", body={"key": act.key.lower(), "days": 30})))
    assert act.expires_at == NOW + D(days=40) and act.saved == [["expires_at"]] and r["license"]["days_left"] == 40
    A.extend(req("POST", body={"key": exp.key, "days": 30})); assert exp.expires_at == NOW + D(days=30)
    assert A.extend(req("POST", body={"key": rev.key, "days": 30})).status_code == 409 and rev.expires_at == NOW + D(days=10)
    assert A.extend(req("POST", body={"key": "NOPE", "days": 30})).status_code == 404
    assert A.extend(req("POST", body={"key": act.key, "days": 0})).status_code == 400
    print("7 extend: from expiry if active, from today if expired; revoked 409, unknown 404 OK")

    # 8 revoke / restore
    reset(); l = Lic("a@x.co", "pro", 10); FakeLicense.DB.append(l)
    assert J(A.revoke(req("POST", body={"key": l.key})))["license"]["state"] == "revoked" and l.saved == [["is_active"]]
    A.revoke(req("POST", body={"key": l.key})); assert l.saved == [["is_active"]]                       # takroran saqlanmaydi
    assert J(A.restore(req("POST", body={"key": l.key})))["license"]["state"] == "active" and len(l.saved) == 2
    assert A.revoke(req("POST", body={"key": "NOPE"})).status_code == 404
    print("8 revoke / restore: idempotent, no redundant writes, unknown 404         OK")

    # 9 reminders
    reset()
    FakeLicense.DB += [Lic("a@x.co", "pro", 3), Lic("dup@x.co", "pro", 3), Lic("dup@x.co", "team", 3), Lic("late@x.co", "pro", 3)]
    FakeLicense.DB[-1].expires_at = NOW + D(days=3, hours=13)            # keyingi sana, kiritilmasligi kerak
    FakeLicense.DB += [Lic("four@x.co", "pro", 4), Lic("two@x.co", "pro", 2), Lic("rev@x.co", "pro", 3, active=False), Lic("gone@x.co", "pro", -3)]
    r = J(A.reminders(req("POST", body={"dry_run": True})))
    assert r["dry_run"] and r["matching"] == 2 and r["recipients"] == ["a@x.co", "dup@x.co"] and r["sent"] == 0 and not mail_outbox
    r = J(A.reminders(req("POST", body={})))
    assert r["sent"] == 2 and sorted(m["to"][0] for m in mail_outbox) == ["a@x.co", "dup@x.co"] and "3 days" in mail_outbox[0]["subject"]
    mail_outbox.clear()
    r4 = J(A.reminders(req("POST", body={"days": 4, "dry_run": True})))
    assert r4["recipients"] == ["four@x.co", "late@x.co"] and not mail_outbox       # 3k13s -> 4-kun sanasiga tushadi
    real = A.send_mail
    def flaky(subject, message, frm, to, fail_silently=False):
        if to[0] == "a@x.co": raise RuntimeError("550 mailbox full")
        return real(subject, message, frm, to, fail_silently)
    with mock.patch.object(A, "send_mail", flaky):
        r = J(A.reminders(req("POST", body={})))
    assert r["sent"] == 1 and r["failed"] == [{"email": "a@x.co", "error": "550 mailbox full"}]
    assert A.reminders(req("POST", body={"days": 999})).status_code == 400
    print("9 reminders: exact UTC-date window, dedupe, dry run, partial SMTP failure  OK")

    # 10 panel page: public HTML, never cached, not indexed; missing file -> 404
    r = A.panel(req(key=None))
    assert r.status_code == 200 and b"ALTB Admin" in r.content
    assert "no-store" in r.headers["Cache-Control"] and "noindex" in r.headers["X-Robots-Tag"]
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    csp = r.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp
    assert "sha256-" in csp
    assert r.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    with mock.patch.object(A, "PANEL_PATH", "/nonexistent/index.html"): assert A.panel(req()).status_code == 404
    print("10 panel page served without a key, no-store + noindex; missing file 404   OK")

    # 11 origin secret (Cloudflare bypass himoyasi) admin API + login uchun ham
    settings.ORIGIN_SECRET = "s3cr3t"
    for fn, m in ENDPOINTS:
        bad = fn(req(m, key="right-key")); assert bad.status_code == 403, fn.__name__
    ok = A.overview(types.SimpleNamespace(method="GET", GET={}, body=b"{}", headers={"X-Admin-Key":"right-key","X-Altb-Origin":"s3cr3t"}))
    assert ok.status_code == 200
    bad_login = A.login(types.SimpleNamespace(method="POST", body=b'{"password":"x"}', headers={}, META={"REMOTE_ADDR":"127.0.0.1"}))
    assert bad_login.status_code == 403
    bad_panel = A.panel(types.SimpleNamespace(method="GET", GET={}, headers={}, META={}))
    assert bad_panel.status_code == 403
    settings.ORIGIN_SECRET = ""
    print("11 origin secret: admin endpointlar + login + panel origin bypassdan himoyalangan   OK")
print("ALL 10 ADMIN API CHECKS PASSED (real admin_api.py, Django + ORM stubbed)")
