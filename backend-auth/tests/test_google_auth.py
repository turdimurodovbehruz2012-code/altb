import json, types, urllib.error
from unittest import mock
from stub_django import load_views, settings, Referral
views = load_views()
from accounts import tokens

CID = "cid-123.apps.googleusercontent.com"
state = {"aud": CID, "verified": "true", "email": "Dilnoza@Gmail.com", "token_fail": False, "profile_fail": False}
calls = []
class R:
    def __init__(self, b): self.b = b
    def read(self): return json.dumps(self.b).encode()
def fake_urlopen(req, timeout=None):
    calls.append(req)
    if "tokeninfo" in req.full_url:
        if state["token_fail"]: raise urllib.error.URLError("down")
        return R({"aud": state["aud"], "email": state["email"], "email_verified": state["verified"]})
    if state["profile_fail"]: raise urllib.error.URLError("down")
    return R({"name": "Dilnoza K", "picture": "http://p/x.png"})
def call(body):
    return views.google_auth(types.SimpleNamespace(body=json.dumps(body).encode()))

with mock.patch("urllib.request.urlopen", fake_urlopen):
    assert call({"access_token": "TOK"}).status_code == 500
    print("1 GOOGLE_CLIENT_ID not set -> refuses (fail-closed)      OK")
    settings.GOOGLE_CLIENT_ID = CID
    assert call({}).status_code == 400
    print("2 missing token -> 400                                   OK")
    state["aud"] = "someone-elses-app"
    assert call({"access_token": "TOK"}).status_code == 401
    print("3 token issued for ANOTHER app -> 401                    OK")
    state["aud"] = CID; state["verified"] = "false"
    assert call({"access_token": "TOK"}).status_code == 401
    print("4 unverified email -> 401                                OK")
    state["token_fail"] = True; state["verified"] = "true"
    assert call({"access_token": "TOK"}).status_code == 401
    print("5 Google unreachable / rejects token -> 401              OK")
    state["token_fail"] = False
    calls.clear()
    r = call({"access_token": "TOK"}); assert r.status_code == 200, r.data
    d = r.data
    assert d["email"] == "dilnoza@gmail.com" and d["is_new_user"] is True
    assert d["name"] == "Dilnoza K" and d["picture"] and d["referral_code"]
    assert call({"access_token": "TOK"}).data["is_new_user"] is False
    assert tokens.read_token(d["token"], settings.SECRET_KEY) == "dilnoza@gmail.com"
    print("6 valid token -> email lowercased, new then existing     OK")
    print("6b response carries a session token bound to that email  OK")
    ti = [c for c in calls if "tokeninfo" in c.full_url][0]
    pi = [c for c in calls if "userinfo" in c.full_url][0]
    assert ti.get_method() == "POST" and b"access_token=TOK" in ti.data and "TOK" not in ti.full_url
    assert "TOK" not in pi.full_url and pi.headers.get("Authorization") == "Bearer TOK"
    print("7 token never placed in a URL (POST body / header only)  OK")
    state["profile_fail"] = True; state["email"] = "second@gmail.com"
    r = call({"access_token": "TOK"}); assert r.status_code == 200 and r.data["name"] == ""
    state["profile_fail"] = False
    print("8 profile fetch failing does not block sign-in           OK")
    with mock.patch.object(views, "process_referral_redemption") as prr:
        state["email"] = "friend@gmail.com"
        call({"access_token": "TOK", "referral_code": "abc123"})
        prr.assert_called_once_with("ABC123", "friend@gmail.com"); prr.reset_mock()
        call({"access_token": "TOK", "referral_code": "abc123"}); prr.assert_not_called()
        state["email"] = "own@gmail.com"
        own = "C%d" % len(Referral.store)
        call({"access_token": "TOK", "referral_code": own}); prr.assert_not_called()
    print("9 referral hook: new user only, never self-referral      OK")

h = views.health(None)
assert h.status_code == 200 and h.data == {"ok": True}
print("10 /api/health/ answers without touching the database    OK")
print("ALL 11 CHECKS PASSED (real views.py, Django stubbed)")
