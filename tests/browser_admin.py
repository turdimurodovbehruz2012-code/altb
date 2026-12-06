"""python tests/browser_admin.py — admin panel HAQIQIY brauzerda, orqasida HAQIQIY admin_api.py (Django/ORM soxta)."""
import json, os, sys, types, urllib.parse
from unittest import mock
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend-auth", "tests"))
from stub_django import load_views, settings, mail_outbox
views = load_views()
from accounts import admin_api as A
import fake_orm as F

HTML = open(os.path.join(ROOT, "backend-auth", "admin_panel", "index.html"), "rb").read()
URL = "http://admin.test/api/admin/"
ROUTES = {"/api/admin/overview/": A.overview, "/api/admin/users/": A.users_list, "/api/admin/licenses/": A.licenses_list,
          "/api/admin/licenses/grant/": A.grant, "/api/admin/licenses/extend/": A.extend, "/api/admin/licenses/revoke/": A.revoke,
          "/api/admin/licenses/restore/": A.restore, "/api/admin/reminders/": A.reminders}
STATE = {"offline": False}
fails, mark = [], [0]
def sec(msg):
    print(msg + ("OK" if len(fails) == mark[0] else "FAIL")); mark[0] = len(fails)
def check(c, m):
    if not c: fails.append(m)

class CI(dict):
    def get(self, k, d=None): return super().get(k.lower(), d)

def handler(route):
    r = route.request; u = urllib.parse.urlparse(r.url)
    if u.path == "/api/admin/": return route.fulfill(status=200, body=HTML, content_type="text/html; charset=utf-8")
    fn = ROUTES.get(u.path)
    if fn is None: return route.fulfill(status=404, body="{}")
    if STATE["offline"]: return route.abort()
    fake = types.SimpleNamespace(method=r.method, GET=dict(urllib.parse.parse_qsl(u.query)), body=r.post_data_buffer or b"",
                                 headers=CI({k.lower(): v for k, v in r.headers.items()}))
    resp = fn(fake); route.fulfill(status=resp.status_code, content_type="application/json", body=json.dumps(resp.data))

def seed():
    F.reset(); mail_outbox.clear(); L, U = F.Lic, F.U
    F.USERS += [U("a@x.co", 0), U("b@x.co", 0), U("c@x.co", 3), U("d@x.co", 13), U("e@x.co", 20), U('<img src=x onerror="window.__xss=1">@x.co', 1)]
    F.FakeLicense.DB += [L("a@x.co", "pro", 30, "Humo ***1234", ago=9), L("b@x.co", "pro", 5, "Free trial — no payment received", ago=8),
                         L("c@x.co", "team", 10, "Referral reward — 3 friends invited", ago=7), L("d@x.co", "pro", -1, "old", ago=6),
                         L("e@x.co", "pro", 20, "refunded", active=False, ago=5), L("f@x.co", "pro", 2, "Uzcard", ago=4),
                         L("<svg/onload=window.__xss=2>@x.co", "pro", 9, "<script>window.__xss=3</script>", ago=3),
                         L("r1@x.co", "pro", 3, "Click", ago=2), L("r2@x.co", "pro", 3, "Click", ago=1)]

def run(b):
    ctx = b.new_context(viewport={"width": 1280, "height": 900}); pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept()); pg.route("http://admin.test/**", handler)
    vis = lambda s: pg.evaluate(f"!document.querySelector('{s}').hidden")
    stat = lambda n: pg.text_content(f'[data-stat="{n}"]')
    def login(key="right-key"):
        pg.goto(URL); pg.wait_for_timeout(300); pg.fill("#keyInput", key); pg.click("#gateBtn"); pg.wait_for_timeout(600)

    pg.goto(URL); pg.wait_for_timeout(400)
    check(vis("#gate") and not vis("#shell"), "gate should be the first thing a visitor sees")
    login("wrong-key")
    check(vis("#gate") and "rejected" in pg.inner_text("#gateErr") and pg.evaluate("sessionStorage.getItem('altb_admin_key')") is None, "wrong key must stay on the gate")
    login("right-key")
    check(vis("#shell") and not vis("#gate") and pg.evaluate("sessionStorage.getItem('altb_admin_key')") == "right-key", "right key should open the panel")
    sec("1 gate: wrong key rejected, right key opens, key kept only in sessionStorage   ")

    # overview
    check((stat("Total users"), stat("New in 7 days"), stat("Active Pro"), stat("Active Team")) == ("6", "4", "6", "1"), f"overview stats {stat('Total users'), stat('New in 7 days'), stat('Active Pro'), stat('Active Team')}")
    check(pg.locator("#view svg.chart rect").count() == 14, "chart should have 14 bars")
    rows = pg.locator("#view table tbody tr"); check(rows.count() == 4 and "f@x.co" in rows.nth(0).inner_text(), f"expiring rows: {rows.count()}")
    sec("2 overview: real counts, 14-day chart, expiring list sorted  ")

    pg.locator("#view table tbody tr").nth(0).get_by_text("+30 days").click(); pg.wait_for_timeout(500)
    check("Extended by 30 days" in pg.inner_text(".toast") and "f@x.co" not in pg.inner_text("#view table"), "extend from overview")
    sec("3 extend from the overview list updates it  ")

    # reminders
    pg.select_option("#remDays", "3"); pg.click("#remPreview"); pg.wait_for_timeout(400)
    check("2 would be emailed: r1@x.co, r2@x.co" in pg.inner_text("#remOut"), "reminder preview: " + pg.inner_text("#remOut"))
    check(not mail_outbox, "preview must not send")
    pg.click("#remSend"); pg.wait_for_timeout(600)
    check("Sent 2" in pg.inner_text("#remOut") and sorted(m["to"][0] for m in mail_outbox) == ["r1@x.co", "r2@x.co"], "reminder send")
    pg.select_option("#remDays", "1"); pg.click("#remPreview"); pg.wait_for_timeout(300)
    check("Nobody expires then" in pg.inner_text("#remOut"), "reminder empty case")
    sec("4 reminders: preview sends nothing, send emails exactly the 2, empty case  ")

    # licenses
    pg.click('[data-route="licenses"]'); pg.wait_for_timeout(500)
    check(pg.locator("#view table tbody tr").count() == 9 and "7 active · 1 expired · 1 revoked" in pg.inner_text("#licCounts"), "licenses list: " + pg.inner_text("#licCounts"))
    pg.fill("#licQ", "a@x"); pg.wait_for_timeout(600); check(pg.locator("#view table tbody tr").count() == 1, "search a@x")
    pg.fill("#licQ", ""); pg.select_option("#licStatus", "revoked"); pg.wait_for_timeout(500)
    check(pg.locator("#view table tbody tr").count() == 1 and "e@x.co" in pg.inner_text("#view table"), "revoked filter"); pg.select_option("#licStatus", "all"); pg.wait_for_timeout(400)
    sec("5 licenses: counts, search, state filter  ")

    row = lambda e: pg.locator("#view table tbody tr", has_text=e)
    row("a@x.co").get_by_text("Revoke").click(); pg.wait_for_timeout(500)
    check("1 expired · 2 revoked" in pg.inner_text("#licCounts") and "revoked" in row("a@x.co").inner_text(), "revoke")
    row("a@x.co").get_by_text("Restore").click(); pg.wait_for_timeout(500); check("1 expired · 1 revoked" in pg.inner_text("#licCounts"), "restore")
    row("b@x.co").get_by_text("Extend").click(); pg.fill("#extDays", "0"); pg.locator(".modal .btn", has_text="Extend").click(); pg.wait_for_timeout(400)
    check(vis(".modal .err") and "1 to 366" in pg.inner_text(".modal"), "extend: invalid days should show the server's message and keep the modal open")
    pg.fill("#extDays", "10"); pg.locator(".modal .btn", has_text="Extend").click(); pg.wait_for_timeout(500)
    check("(15d left)" in row("b@x.co").inner_text(), "extend by 10: " + row("b@x.co").inner_text())
    row("a@x.co").get_by_text("Copy", exact=True).click(); pg.wait_for_timeout(200); check("Copied" in row("a@x.co").inner_text(), "copy key flash")
    sec("6 revoke, restore, extend (valid + invalid), copy key  ")

    # grant
    pg.click(".head .btn"); pg.locator(".modal .btn", has_text="Grant").click(); pg.wait_for_timeout(400)
    check("valid email" in pg.inner_text(".modal"), "grant: empty email")
    pg.fill("#gEmail", " New@Person.co "); pg.select_option("#gPlan", "team"); pg.fill("#gDays", "60"); pg.fill("#gNote", "Click 5 USD")
    pg.locator(".modal .btn", has_text="Grant").click(); pg.wait_for_timeout(600)
    check("TEAM for new@person.co" in pg.inner_text("#grantedText") and "(60 days)" in pg.inner_text("#grantedText"), "granted text: " + pg.inner_text("#grantedText"))
    key = pg.inner_text("#grantedKey"); check(key.startswith("ALTB-T"), "granted key")
    check(len(mail_outbox) == 3 and mail_outbox[-1]["to"] == ["new@person.co"] and key in mail_outbox[-1]["message"], "grant email: " + str(mail_outbox[-1:]))
    pg.click(".modal .btn >> text=Done"); pg.wait_for_timeout(400)
    check("new@person.co" in pg.inner_text("#view table"), "new license should appear in the list")
    pg.click(".head .btn"); pg.fill("#gEmail", "quiet@x.co"); pg.uncheck("#gNotify"); n0 = len(mail_outbox)
    pg.select_option("#gPlan", "team"); pg.fill("#gDays", "5"); pg.click("#gTrial")
    check(pg.input_value("#gPlan") == "pro" and pg.input_value("#gDays") == "30" and pg.input_value("#gNote").startswith("Free trial"), "free-trial preset")
    pg.locator(".modal .btn", has_text="Grant").click(); pg.wait_for_timeout(500)
    check(len(mail_outbox) == n0 and "No email was sent" in pg.inner_text(".modal"), "grant without notify must not email"); pg.keyboard.press("Escape")
    sec("7 grant: validation, normalised email, key shown, user emailed only when asked  ")

    # users
    pg.click('[data-route="users"]'); pg.wait_for_timeout(500)
    check("users" in pg.inner_text("#userCount"), "users count"); pg.fill("#userQ", "C@X"); pg.wait_for_timeout(600)
    check(pg.locator("#view table tbody tr").count() == 1 and "team" in pg.inner_text("#view table tbody tr"), "users search + plan")
    pg.get_by_text("Grant plan").click(); pg.wait_for_timeout(300); check(pg.input_value("#gEmail") == "c@x.co", "grant prefilled from a user row"); pg.keyboard.press("Escape")
    sec("8 users: search, best plan shown, grant prefilled from the row  ")

    # XSS: attacker-controlled emails and notes are rendered as inert text
    for v in ("overview", "licenses", "users"): pg.click(f'[data-route="{v}"]'); pg.wait_for_timeout(400)
    pg.click('[data-route="licenses"]'); pg.wait_for_timeout(400)
    check(pg.evaluate("window.__xss") is None, "XSS EXECUTED: " + str(pg.evaluate("window.__xss")))
    txt = pg.inner_text("#view"); check("<svg/onload=window.__xss=2>@x.co" in txt and "<script>window.__xss=3</script>" in pg.evaluate("[...document.querySelectorAll('td.note')].map(e => e.title).join('|')"), "hostile strings should be visible as text")
    sec("9 XSS: hostile email/note shown as plain text, nothing executed  ")

    # session behaviour
    pg.reload(); pg.wait_for_timeout(800); check(vis("#shell"), "reload keeps the session within the tab")
    settings.ADMIN_API_KEY = "rotated"; pg.click('[data-route="users"]'); pg.wait_for_timeout(500)
    check(vis("#gate") and "rejected" in pg.inner_text("#gateErr") and pg.evaluate("sessionStorage.getItem('altb_admin_key')") is None, "key rotated mid-session -> back to the gate")
    settings.ADMIN_API_KEY = "right-key"; login(); STATE["offline"] = True; pg.click('[data-route="licenses"]'); pg.wait_for_timeout(500)
    check("Couldn't reach the server" in pg.inner_text("#view"), "offline message"); STATE["offline"] = False
    pg.click("#signOut"); check(vis("#gate") and pg.evaluate("sessionStorage.getItem('altb_admin_key')") is None, "sign out")
    del settings.ADMIN_API_KEY; login(); check(vis("#gate") and "no ADMIN_API_KEY" in pg.inner_text("#gateErr"), "server without a key: " + pg.inner_text("#gateErr")); settings.ADMIN_API_KEY = "right-key"
    sec("10 session: reload keeps it, rotated key kicks out, offline message, sign out, unset key  ")

    f = ctx.new_page(); f.goto("file://" + os.path.join(ROOT, "backend-auth", "admin_panel", "index.html")); f.wait_for_timeout(300)
    check("Open this page from your backend" in f.inner_text("#gateErr") and f.is_disabled("#gateBtn"), "file:// guidance")
    check(not errs, f"JS errors: {errs}")

    # phone width: tables scroll inside their wrapper, the page itself does not
    m = b.new_context(viewport={"width": 390, "height": 844}).new_page(); me = []
    m.on("pageerror", lambda e: me.append(str(e))); m.route("http://admin.test/**", handler)
    m.goto(URL); m.fill("#keyInput", "right-key"); m.click("#gateBtn"); m.wait_for_timeout(700)
    for v in ("overview", "licenses", "users"):
        m.click(f'[data-route="{v}"]'); m.wait_for_timeout(450)
        w = m.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        check(w[0] <= w[1], f"phone: {v} overflows horizontally {w}")
    check(not me, f"phone JS errors {me}")
    sec("11 phone width: no page-level horizontal scroll on any view; file:// guidance  ")

with sync_playwright() as p:
    b = p.chromium.launch()
    settings.ADMIN_API_KEY = "right-key"
    with mock.patch.object(A, "timezone", F.CLOCK), mock.patch.object(A, "License", F.FakeLicense), \
         mock.patch.object(A, "get_user_model", lambda: F.FakeUserModel), mock.patch.object(A, "ReferredUser", F.FakeReferred):
        seed()
        try: run(b)
        except Exception as ex: fails.append(f"crashed: {type(ex).__name__}: {str(ex)[:400]}")
    b.close()
for f in fails: print("FAIL:", f)
print(f"\n{len(fails)} problem(s)" if fails else "ALL ADMIN PANEL CHECKS PASSED (real panel + real admin_api.py)")
sys.exit(1 if fails else 0)
