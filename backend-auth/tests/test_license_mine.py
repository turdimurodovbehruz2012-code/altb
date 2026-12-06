import json, types, datetime as dt
from unittest import mock
from stub_django import load_views, settings
views = load_views()
from accounts import tokens

NOW = dt.datetime.now(dt.timezone.utc)
class L:
    def __init__(s, key, email, plan, days, active=True):
        s.key, s.email, s.plan, s.is_active = key, email, plan, active
        s.expires_at = NOW + dt.timedelta(days=days)
    def is_valid(s): return s.is_active and NOW < s.expires_at
    def tunnel_limit(s): return {"pro": 4, "team": 9999}.get(s.plan, 1)

DB = []
class FakeLicense:
    class objects:
        @staticmethod
        def filter(email__iexact, is_active):
            return [l for l in DB if l.email.lower() == email__iexact.lower() and l.is_active == is_active]

def call(body):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return views.license_mine(types.SimpleNamespace(body=raw))
tok = lambda e, secret=None, **k: tokens.make_token(e, secret or settings.SECRET_KEY, **k)

with mock.patch.object(views, "License", FakeLicense):
    r = call({"token": tok("dilnoza@gmail.com")}); assert r.status_code == 200 and r.data["license"] is None
    assert tokens.read_token(r.data["token"], settings.SECRET_KEY) == "dilnoza@gmail.com"
    print("1 no license -> license: null, plus a refreshed token  OK")

    DB.append(L("K-PRO", "Dilnoza@Gmail.com", "pro", 10))
    d = call({"token": tok("dilnoza@gmail.com")}).data["license"]
    assert d["key"] == "K-PRO" and d["plan"] == "pro" and d["tunnel_limit"] == 4 and d["expires_at"]
    print("2 license stored with different case still matches         OK")

    DB.append(L("K-TEAM", "dilnoza@gmail.com", "team", 3))
    assert call({"token": tok("dilnoza@gmail.com")}).data["license"]["key"] == "K-TEAM"
    print("3 team beats pro even if it expires sooner                 OK")

    DB[:] = [L("K-A", "u@x.co", "pro", 5), L("K-B", "u@x.co", "pro", 20)]
    assert call({"token": tok("u@x.co")}).data["license"]["key"] == "K-B"
    print("4 same plan -> the one that expires later wins             OK")

    DB[:] = [L("K-OLD", "u@x.co", "pro", -1), L("K-REV", "u@x.co", "team", 30, active=False)]
    assert call({"token": tok("u@x.co")}).data["license"] is None
    print("5 expired and revoked licenses are never returned          OK")

    DB[:] = [L("K-OTHER", "someone.else@x.co", "team", 30)]
    assert call({"token": tok("u@x.co")}).data["license"] is None
    print("6 another user's license is never returned                 OK")

    DB[:] = [L("K-1", "u@x.co", "pro", 30)]
    good = tok("u@x.co"); body, sig = good.split(".")
    for label, payload in (("tampered", {"token": body[:-1] + "A." + sig}),
                           ("other secret", {"token": tok("u@x.co", secret="other")}),
                           ("expired", {"token": tok("u@x.co", now=0)}),
                           ("empty", {"token": ""}), ("missing", {})):
        r = call(payload); assert r.status_code == 401 and r.data["code"] == "invalid_token", label
    print("7 tampered / foreign / expired / empty / missing -> 401    OK")

    assert call(b"not json").status_code == 400
    print("8 malformed body -> 400                                    OK")
print("ALL 8 LICENSE-BY-ACCOUNT CHECKS PASSED (real views.py, Django + ORM stubbed)")
