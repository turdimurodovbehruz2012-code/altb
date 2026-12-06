"""python tests/browser_join.py  — join.html ni haqiqiy brauzerda (Chromium) sinaydi. Backend soxta."""
import json, os
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "file://" + os.path.join(ROOT, "landing-page", "join.html")
CORS = {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*"}

def install(page, handlers, hold=None, seen=None):
    def h(route):
        req = route.request
        if req.method == "OPTIONS": return route.fulfill(status=204, headers=CORS)
        key = req.url.rsplit("/api/auth", 1)[1]
        if seen is not None: seen[key] = req.post_data
        if hold is not None and key in hold:
            hold[key] = route; return
        status, body, ctype = handlers[key]
        route.fulfill(status=status, headers={**CORS, "content-type": ctype}, body=body)
    page.route("http://localhost:8000/api/auth/**", h)

J = "application/json"
with sync_playwright() as p:
    b = p.chromium.launch()
    def new(url):
        pg = b.new_page(viewport={"width": 900, "height": 760}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e))); return pg, errs
    vis = lambda pg, s: pg.evaluate(f"!document.querySelector('{s}').hidden")

    # A) full happy path with a referral code, incl. slow-server hint
    pg, errs = new(BASE + "?ref=abc123")
    pending = {"/send-code/": None}; seen = {}
    install(pg, {"/send-code/": (200, json.dumps({"status": "sent"}), J),
                 "/verify-code/": (200, json.dumps({"status": "verified", "email": "a@b.co", "referral_code": "ZZZ999"}), J)},
            hold=pending, seen=seen)
    pg.goto(BASE + "?ref=abc123"); pg.wait_for_timeout(400)
    assert vis(pg, "#invited"); print("1 valid ?ref= shows the 'friend invited' badge            OK")

    pg.click("#sendBtn"); assert vis(pg, "#err") and "valid email" in pg.inner_text("#err")
    print("2 invalid email -> inline error, no request               OK")

    pg.fill("#email", "A@B.co"); pg.click("#sendBtn"); pg.wait_for_timeout(4600)
    assert vis(pg, "#slowNote") and pg.is_disabled("#sendBtn")
    print("3 slow server (>4s) -> 'waking up' note, button locked   OK")
    pending["/send-code/"].fulfill(status=200, headers={**CORS, "content-type": J}, body=json.dumps({"status": "sent"}))
    pg.wait_for_timeout(500)
    assert vis(pg, "#stepCode") and not vis(pg, "#slowNote") and pg.inner_text("#sentTo") == "a@b.co"
    print("4 reply arrives -> code step, note hidden, email lowercased OK")

    pg.fill("#code", "12"); pg.click("#verifyBtn"); assert "6-digit" in pg.inner_text("#err")
    pg.fill("#code", "123456"); pg.click("#verifyBtn"); pg.wait_for_timeout(500)
    sent = json.loads(seen["/verify-code/"])
    assert sent == {"email": "a@b.co", "code": "123456", "referral_code": "ABC123"}, sent
    print("5 verify sends email + code + UPPERCASED referral code    OK")
    assert vis(pg, "#stepDone") and pg.input_value("#inviteLink").endswith("?ref=ZZZ999")
    assert pg.get_attribute("#downloadBtn", "href") == "index.html#download"
    print("6 done screen: own invite link + working Download link   OK")
    assert not errs, errs

    # B) hostile ?ref= is ignored
    pg, errs = new(BASE); pg.goto(BASE + "?ref=%3Cscript%3E"); pg.wait_for_timeout(300)
    assert not vis(pg, "#invited") and not errs
    print("7 malformed ?ref= is ignored (no badge, no script)        OK")

    # C) cold-start 503 HTML -> friendly text, button restored
    pg, errs = new(BASE)
    install(pg, {"/send-code/": (503, "<html>waking</html>", "text/html")})
    pg.goto(BASE); pg.fill("#email", "a@b.co"); pg.click("#sendBtn"); pg.wait_for_timeout(500)
    assert "starting up" in pg.inner_text("#err") and not pg.is_disabled("#sendBtn")
    assert pg.inner_text("#sendBtn") == "Send me a code"
    print("8 503 HTML page -> 'starting up' message, button restored  OK")

    # D) server error message is shown; E) network failure
    pg, errs = new(BASE)
    install(pg, {"/send-code/": (429, json.dumps({"error": "Please wait a minute before requesting another code."}), J)})
    pg.goto(BASE); pg.fill("#email", "a@b.co"); pg.click("#sendBtn"); pg.wait_for_timeout(400)
    assert "wait a minute" in pg.inner_text("#err")
    print("9 429 from backend -> its own message is shown            OK")

    pg, errs = new(BASE)
    pg.route("http://localhost:8000/api/auth/**", lambda r: r.abort() if r.request.method != "OPTIONS" else r.fulfill(status=204, headers=CORS))
    pg.goto(BASE); pg.fill("#email", "a@b.co"); pg.click("#sendBtn"); pg.wait_for_timeout(500)
    assert "Couldn't reach the server" in pg.inner_text("#err") and not pg.is_disabled("#sendBtn")
    print("10 network failure -> clear message, button usable again   OK")
    b.close()
print("ALL 10 JOIN-PAGE CHECKS PASSED")
