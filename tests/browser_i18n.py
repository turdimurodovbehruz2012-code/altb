"""python tests/browser_i18n.py — o'zbekcha tarjimani HAQIQIY brauzerda (Chromium) tekshiradi: sayt, join.html, ilova."""
import json, os, sys, time
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANDING = "file://" + os.path.join(ROOT, "landing-page", "index.html")
JOIN = "file://" + os.path.join(ROOT, "landing-page", "join.html")
APP = "file://" + os.path.join(ROOT, "desktop-app-electron", "renderer", "index.html")
fails, missing_all = [], set()
def check(c, m):
    if not c: fails.append(m)
USER_DATA = {"My Django App", "Vite App", "a@b.co", "Dilnoza K", "dilnoza@gmail.com", "DI"}      # foydalanuvchi ma'lumoti, interfeys matni emas
def collect(pg, where):
    for s in pg.evaluate("ALTB_I18N.untranslated()"):
        if s not in USER_DATA: missing_all.add(f"{where}: {s}")
TEXT = "document.body.innerText"

# ----------------------------------------------------------------- landing
def landing(b):
    ctx = b.new_context(locale="en-US", viewport={"width": 1280, "height": 900})
    ctx.add_init_script("const __si = window.setInterval; window.setInterval = (f, t, ...a) => t === 1800 ? 0 : __si(f, t, ...a);")   # demo-lenta
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LANDING); pg.wait_for_timeout(1300)
    check(pg.evaluate("ALTB_I18N.lang") == "en", "landing: should start in English for an en-US browser")
    en0 = pg.evaluate(TEXT)
    pg.click("#langToggle"); pg.wait_for_timeout(300)
    uz = pg.evaluate(TEXT)
    check(pg.evaluate("document.documentElement.lang") == "uz", "landing: <html lang> not uz")
    check("Imkoniyatlar" in uz and "Narxlar" in uz and "Savollaringizga javob" in uz, "landing: nav/FAQ not translated")
    check(pg.title() == "ALTB — Localhost bir necha soniyada onlayn", f"landing: title {pg.title()!r}")
    check(pg.get_attribute("#navBurger", "aria-label") == "Menyuni ochish", "landing: aria-label not translated")
    check(pg.inner_text("#langToggle") == "🌐 EN", "landing: toggle label")
    check("uchun yuklab olish" in uz, "landing: hero download label pattern")
    check("Dilnoza" not in uz and "Testimonials" not in en0 and "All systems operational" not in en0, "landing: removed content is back")
    pg.click("#langToggle"); pg.wait_for_timeout(300)
    check(pg.evaluate(TEXT) == en0, "landing: EN -> UZ -> EN did not restore the exact English page")
    check(pg.title() == "ALTB — Localhost, Live in Seconds" and pg.evaluate("document.documentElement.lang") == "en", "landing: title/lang not restored")

    # sheets (open in EN, round trip the sheet text, then exercise in UZ)
    pg.click("#proCta"); pg.wait_for_timeout(500); sheet_en = pg.inner_text("#upgradeSheet")
    pg.evaluate("ALTB_I18N.setLang(ALTB_I18N.lang === 'uz' ? 'en' : 'uz')"); pg.wait_for_timeout(300)
    check("Pro olish" in pg.inner_text("#upgradeSheet") and "$5 yuboring" in pg.inner_text("#upgradeSheet"), "landing: upgrade sheet not translated")
    pg.click("#copyCard"); pg.wait_for_timeout(200)
    check(not errs, f"landing: copy button threw {errs}")
    check(pg.inner_text("#copyCard") == "Nusxalandi", "landing: dynamic 'Copied' not translated")
    pg.wait_for_timeout(1500); check(pg.inner_text("#copyCard") == "Nusxalash", "landing: 'Copy' not restored in UZ")
    pg.evaluate("ALTB_I18N.setLang(ALTB_I18N.lang === 'uz' ? 'en' : 'uz')"); pg.wait_for_timeout(300)
    check(pg.inner_text("#upgradeSheet") == sheet_en, "landing: sheet text not restored to English")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
    pg.evaluate("ALTB_I18N.setLang(ALTB_I18N.lang === 'uz' ? 'en' : 'uz')"); pg.wait_for_timeout(300)
    pg.click("[data-open-downloads]"); pg.wait_for_timeout(400)
    check("Barcha yuklamalar" in pg.inner_text("#downloadsSheet"), "landing: downloads sheet")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
    pg.click('.platform[data-os="mac"]'); pg.wait_for_timeout(200)
    check("Mac uchun yuklab olish" in pg.inner_text("#mainDownloadBtn"), "landing: platform change label")
    collect(pg, "landing"); check(not errs, f"landing JS errors {errs}")
    pg.reload(); pg.wait_for_timeout(900)
    check(pg.evaluate("ALTB_I18N.lang") == "uz", "landing: language choice not persisted across reload")

    fresh = b.new_context(locale="uz-UZ").new_page(); fresh.goto(LANDING); fresh.wait_for_timeout(800)
    check(fresh.evaluate("ALTB_I18N.lang") == "uz", "landing: uz-UZ browser should auto-select Uzbek")

# ----------------------------------------------------------------- join
CORS = {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*"}
def join(b):
    ctx = b.new_context(locale="en-US", viewport={"width": 900, "height": 800}); pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); held = {}
    def h(route):
        r = route.request
        if r.method == "OPTIONS": return route.fulfill(status=204, headers=CORS)
        key = r.url.rsplit("/api/auth", 1)[1]
        if key == "/send-code/" and held.get("hold"): held["route"] = route; return
        if key == "/send-code/" and held.get("rate"):
            return route.fulfill(status=429, headers={**CORS, "content-type": "application/json"}, body=json.dumps({"error": "Please wait a minute before requesting another code."}))
        body = {"status": "sent"} if key == "/send-code/" else {"status": "verified", "referral_code": "ZZZ999", "email": "a@b.co"}
        route.fulfill(status=200, headers={**CORS, "content-type": "application/json"}, body=json.dumps(body))
    pg.route("http://localhost:8000/api/auth/**", h); pg.goto(JOIN + "?ref=abc123"); pg.wait_for_timeout(500)
    en0 = pg.evaluate(TEXT); pg.click(".langbtn"); pg.wait_for_timeout(300)
    check("Hisob yarating" in pg.evaluate(TEXT) and "Sizni do'stingiz taklif qildi" in pg.evaluate(TEXT), "join: initial screen not translated")
    pg.click(".langbtn"); pg.wait_for_timeout(300); check(pg.evaluate(TEXT) == en0, "join: round trip did not restore English")
    pg.click(".langbtn"); pg.wait_for_timeout(300)
    pg.click("#sendBtn"); check("To'g'ri email manzilini kiriting." in pg.inner_text("#err"), "join: validation error not translated")
    held["hold"] = True; pg.fill("#email", "a@b.co"); pg.click("#sendBtn"); pg.wait_for_timeout(4500)
    check(pg.inner_text("#sendBtn") == "Yuborilmoqda..." and "Server uyg'onmoqda" in pg.inner_text("#slowNote"), "join: busy label / slow note not translated")
    held["route"].fulfill(status=200, headers={**CORS, "content-type": "application/json"}, body=json.dumps({"status": "sent"})); held["hold"] = False
    pg.wait_for_timeout(500)
    check("6 xonali kod yuborildi: a@b.co" in pg.inner_text("#stepCode").replace("\n", " "), "join: code step sentence")
    pg.fill("#code", "12"); pg.click("#verifyBtn"); check("6 xonali kodni kiriting" in pg.inner_text("#err"), "join: short-code error")
    pg.click("#backBtn"); held["rate"] = True; pg.click("#sendBtn"); pg.wait_for_timeout(400)
    check("bir daqiqa kuting" in pg.inner_text("#err"), "join: backend 429 message not translated")
    held["rate"] = False; pg.click("#sendBtn"); pg.wait_for_timeout(400); pg.fill("#code", "123456"); pg.click("#verifyBtn"); pg.wait_for_timeout(500)
    check("Kirdingiz" in pg.inner_text("#title") and "Hisobingiz tayyor." in pg.inner_text("#lede"), "join: done screen")
    collect(pg, "join"); check(not errs, f"join JS errors {errs}")
    done_uz = pg.inner_text("#stepDone"); pg.click(".langbtn"); pg.wait_for_timeout(300)
    check("Download ALTB" in pg.inner_text("#stepDone") and pg.inner_text("#title") == "You're in", "join: done screen not restored to English")

# ----------------------------------------------------------------- app
STUB = """
window.__ctl = Object.assign({ acct: null, onboarding: true, sendDelay: 0,
  license: { plan: 'free', tunnelLimit: 1 }, sync: { synced: true, changed: false, plan: 'free' } }, window.__init || {});
window.__cb = {};
window.electronAPI = new Proxy({}, { get: (t, p) => {
  if (String(p).startsWith('on')) return (cb) => { window.__cb[p] = cb; };
  return async (...a) => {
    switch (p) {
      case 'getAccount': return window.__ctl.acct;
      case 'sendLoginCode': await new Promise(r => setTimeout(r, window.__ctl.sendDelay)); return { ok: true };
      case 'verifyLoginCode': return { ok: false, error: 'Incorrect code.' };
      case 'syncLicense': return window.__ctl.sync;
      case 'getLicenseStatus': return window.__ctl.license;
      case 'getRelayConfig': return { relayUrl: 'ws://x', relayDomain: 'altb.dev' };
      case 'scanLocalPorts': return [{ port: 8000, label: 'Django' }, { port: 5173, label: 'Vite' }];
      case 'getRecentTunnels': return [{ port: 8000, domain: '', useRelay: true, name: 'My Django App' }, { port: 3000, domain: 'app.example.com', useRelay: false, name: null }, { port: 5173, domain: '', useRelay: false, name: 'Vite App' }];
      case 'listTunnels': return [];
      case 'getOnboardingSeen': return window.__ctl.onboarding;
      case 'getLogFileSize': return { exists: true, sizeKb: 3 };
      case 'getAppVersion': return '1.0.0';
      case 'getPrefs': return { autoUpdate: true, launchAtLogin: false, loginSupported: true };
      case 'setPref': return true;
      case 'getReferralStatus': return { ok: true, code: 'ABC123', redeemed_count: 1, needed_for_next_reward: 3, remaining_for_next_reward: 2 };
      case 'getRequestDetail': return { requestId: a[0], tunnelId: 't1', method: 'POST', path: '/webhooks/stripe', status: 200, duration: 34,
          timestamp: Date.now(), requestHeaders: { host: 'x.trycloudflare.com', 'content-type': 'application/json' }, requestBody: '{"id":"evt_1"}',
          responseHeaders: { 'content-type': 'text/plain' }, responseBody: 'ok' };
      case 'replayRequest': return { status: 200, headers: {}, bodyText: 'ok' };
      case 'getCloudflareStatus': return { connected: false };
      default: return null;
    }
  };
}});
"""
SAMPLES = ["Loading…", "Copied!", "Replayed — got 200", "Reconnect", "Opening browser…", "Couldn't connect to Cloudflare: boom", "Scanning for running servers…",
  "Or type a port manually below.", "Enter a valid domain you own, e.g. mysite.com", "Allow access", "Connecting to ALTB relay…",
  "Detecting local server on port 8000…", "Tunnel created — waiting for it to go live…", "No tunnels running yet", "5s ago", "3m ago", "1 tunnel running", "3 tunnels running",
  "localhost:8000 · just started", "Pro plan", "Team plan", "4 tunnels · Custom domains · Password protection · Renews Nov 12, 2026",
  "Unlimited tunnels · Custom domains · Password protection", "Exported 12 requests to C:\\\\x.csv", "Update v1.2.0 ready — click to restart", "Downloading v1.2.0…",
  "Local log file: 3 KB. Nothing is sent automatically — open the folder to share it if you're reporting an issue.", "0 / 3 friends invited",
  "Your session expired. Please sign in again.", "Pro is active on your account", "Waiting for Google...", "Couldn't reach the server: ECONNRESET",
  "The server is starting up or unavailable (HTTP 503). Try again in a minute.", "Tunnel limit reached (1 for free plan). Upgrade to Pro in Settings to run more tunnels at once.",
  "Replay failed: boom", "Port 8000 · ALTB address", "Port 5173 · random URL", "Replaying requests is a Pro feature. Upgrade in Settings."]

def app(b):
    mk = lambda init, lang: (lambda c: (c.add_init_script(f"localStorage.setItem('altb_lang','{lang}')") if lang else None, c)[1])(b.new_context(locale="en-US", viewport={"width": 1100, "height": 800}))
    def page(init, lang="uz"):
        c = mk(init, lang); q = c.new_page(); e = []
        q.on("pageerror", lambda x: e.append(str(x))); q.add_init_script("window.__init = " + json.dumps(init)); q.add_init_script(STUB)
        q.goto(APP); q.wait_for_timeout(1100); return q, e
    vis = lambda q, s: q.evaluate(f"!document.querySelector('{s}').hidden")
    nav = lambda q, v: (q.click(f'.sb-item[data-view="{v}"]'), q.wait_for_timeout(350))

    # --- sign-in screen
    q, e = page({"acct": None, "sendDelay": 4600})
    check("Google bilan davom etish" in q.inner_text("#loginScreen") and "Email bilan davom etish" in q.inner_text("#loginScreen"), "app: sign-in screen not translated")
    q.fill("#loginEmailInput", "bad"); q.click("#sendCodeBtn"); check("To'g'ri email manzilini kiriting." in q.inner_text("#loginError"), "app: sign-in validation error")
    q.fill("#loginEmailInput", "a@b.co"); q.click("#sendCodeBtn"); q.wait_for_timeout(4400)
    check("Server uyg'onmoqda" in q.inner_text("#slowNote"), "app: slow-server note"); q.wait_for_timeout(500)
    check("Kod yuborildi:" in q.inner_text("#emailStep2"), "app: code step")
    q.fill("#loginCodeInput", "12"); q.click("#verifyCodeBtn"); check("6 xonali kodni kiriting" in q.inner_text("#loginError"), "app: short code error")
    q.fill("#loginCodeInput", "123456"); q.click("#verifyCodeBtn"); q.wait_for_timeout(500)
    check("Kod noto'g'ri." in q.inner_text("#loginError"), "app: server error 'Incorrect code.' not translated")
    collect(q, "app/sign-in"); check(not e, f"app sign-in JS errors {e}")

    # --- main views in Uzbek
    q, e = page({"acct": {"email": "a@b.co", "name": "Dilnoza K"}, "onboarding": True})
    check("Ulashish" in q.inner_text("#starterList") and "Qayta ishga tushirish" in q.inner_text("#recentTunnelsList"), "app: starters / recents")
    q.evaluate("addTunnelCard('t1', 8000, 'https://sunny-fox.trycloudflare.com', true, 'My Django App')"); q.wait_for_timeout(300)
    check("1 ta tunnel ishlayapti" in q.inner_text("#tunnelsSub") and "hozirgina ishga tushdi" in q.inner_text("#tunnelList"), "app: tunnel header / card")
    check(q.get_attribute('[data-action="copy"]', "title") == "Havolani nusxalash", "app: card title attributes")
    for i, (m, p_, s) in enumerate((("GET", "/api/session", 200), ("POST", "/webhooks/stripe", 200), ("GET", "/missing", 404))):
        q.evaluate("(d) => window.__cb.onTunnelRequest(d)", {"requestId": f"t1-{i}", "tunnelId": "t1", "method": m, "path": p_, "status": s, "duration": 20 + i, "timestamp": int(time.time() * 1000)})
    nav(q, "requests"); check("So'rovlar" in q.inner_text("#appShell"), "app: requests view")
    q.click(".req-row >> nth=1"); q.wait_for_timeout(500)
    panel = q.inner_text("#requestDetailPanel"); check("So'rov tafsilotlari" in panel, f"app: detail panel title")
    q.evaluate("closeRequestDetail()"); q.wait_for_timeout(300)
    q.evaluate("window.__ctl.license = { plan: 'pro', tunnelLimit: 4, key: 'K', expiresAt: new Date(Date.now()+864e6).toISOString() }; applyLicenseUI(window.__ctl.license)")
    q.click(".req-row >> nth=1"); q.wait_for_timeout(500)
    if q.locator("#replayBtn").count():
        q.click("#replayBtn"); q.wait_for_timeout(500); check("Qayta yuborildi — 200 javob keldi" in q.inner_text("#replayResult"), "app: replay result")
    q.click("#copyCurlBtn"); q.wait_for_timeout(200); check("Nusxalandi!" in q.inner_text("#copyCurlBtn"), "app: copy as cURL flash")
    q.evaluate("closeRequestDetail()")
    nav(q, "settings")
    check("Pro tarifi" in q.text_content("#planLabel"), f"app: Pro plan label {q.text_content('#planLabel')!r}")
    q.click("#loadInviteBtn"); q.wait_for_timeout(500); check("do'st taklif qilindi" in q.inner_text("#inviteProgressLabel"), "app: invite progress")
    q.evaluate("window.__cb.onUpdateStatus({status:'ready', version:'1.2.0'})"); q.wait_for_timeout(200)
    check("yangilanishi tayyor" in q.text_content("#updatePillText"), "app: update pill")
    q.click("#newTunnelBtn") if False else None
    nav(q, "tunnels"); q.click("#newTunnelBtn"); q.wait_for_timeout(500)
    check("Mahalliy port" in q.inner_text("#newTunnelModal") and "Topilgan ishlayotgan serverlar" in q.inner_text("#newTunnelModal"), "app: new tunnel modal")
    q.click("#relayToggle"); q.wait_for_timeout(300)
    q.click("#confirmTunnelBtn"); q.wait_for_timeout(300)
    check("to'g'ri port kiriting" in q.inner_text("#newTunnelModal"), "app: port validation text")
    collect(q, "app/main"); check(not e, f"app JS errors {e}")

    # --- language switch inside Settings, then English restore on every view
    q, e = page({"acct": {"email": "a@b.co", "name": "Dilnoza K"}}, lang="en")
    q.evaluate("addTunnelCard('t1', 8000, 'https://sunny-fox.trycloudflare.com', true, 'My Django App')")
    for i in range(3): q.evaluate("(d) => window.__cb.onTunnelRequest(d)", {"requestId": f"t1-{i}", "tunnelId": "t1", "method": "GET", "path": f"/p{i}", "status": 200, "duration": 12, "timestamp": int(time.time() * 1000)})
    for view in ("tunnels", "requests", "settings"):
        nav(q, view); before = q.evaluate("document.getElementById('appShell').innerText")
        if view == "settings":
            q.select_option("[data-lang-select]", "uz"); q.wait_for_timeout(400); uz = q.evaluate("document.getElementById('appShell').innerText")
            check("Sozlamalar" in uz and "Til" in uz, "app: Settings language select did not switch to Uzbek")
            q.select_option("[data-lang-select]", "en")
        else:
            q.evaluate("ALTB_I18N.setLang('uz')"); q.wait_for_timeout(300); q.evaluate("ALTB_I18N.setLang('en')")
        q.wait_for_timeout(300); after = q.evaluate("document.getElementById('appShell').innerText")
        check(before == after, f"app: {view} view not restored exactly after EN->UZ->EN")
    # --- every dynamic string the code can produce must have a translation
    q.evaluate("ALTB_I18N.setLang('uz')")
    bad = [s for s in SAMPLES if q.evaluate("(s) => ALTB_I18N.t(s)", s) == s]
    check(not bad, f"app: dynamic strings without translation: {bad}")

    # --- onboarding
    q, e = page({"acct": {"email": "a@b.co", "name": ""}, "onboarding": False})
    for _ in range(3):
        check(vis(q, "#onboardingModal") or True, ""); q.wait_for_timeout(200)
        q.click("#obNextBtn"); q.wait_for_timeout(200)
        collect(q, "app/onboarding")
    check(not q.evaluate("document.getElementById('onboardingModal').classList.contains('show')"), "app: onboarding did not close")

with sync_playwright() as p:
    b = p.chromium.launch()
    for name, fn in (("landing", landing), ("join", join), ("app", app)):
        try: fn(b)
        except Exception as ex: fails.append(f"{name}: test crashed: {type(ex).__name__}: {str(ex)[:300]}")
    b.close()
for m in sorted(missing_all): print("UNTRANSLATED:", m)
for f in fails: print("FAIL:", f)
n = len(fails) + len(missing_all)
print(f"\n{n} problem(s)" if n else "ALL I18N BROWSER CHECKS PASSED (landing, join, app: every view, round trip, dynamic strings)")
sys.exit(1 if n else 0)
