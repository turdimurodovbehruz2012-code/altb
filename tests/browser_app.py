"""python tests/browser_app.py — desktop ilova ekrani + admin panel (Electron API soxta)."""
import os
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = "file://" + os.path.join(ROOT, "desktop-app-electron", "renderer", "index.html")

STUB = """
window.__ctl = Object.assign({ sendDelay: 0, verifyReject: false, acct: null,
  sync: { synced: true, changed: false, plan: "free" }, license: { plan: "free", tunnelLimit: 1 } }, window.__init || {});
window.electronAPI = new Proxy({}, { get: (t, p) => {
  if (String(p).startsWith('on')) return () => {};
  return async (...a) => {
    switch (p) {
      case 'getAccount': return window.__ctl.acct;
      case 'sendLoginCode': await new Promise(r => setTimeout(r, window.__ctl.sendDelay)); return { ok: true };
      case 'verifyLoginCode':
        if (window.__ctl.verifyReject) throw new Error('boom');
        window.__ctl.acct = { email: a[0], name: '' }; return { ok: true, email: a[0] };
      case 'getReferralStatus': return { ok: true, code: 'ABC123', redeemed_count: 1, needed_for_next_reward: 3, remaining_for_next_reward: 2 };
      case 'getLicenseStatus': return window.__ctl.license;
      case 'syncLicense': return window.__ctl.sync;
      case 'getRelayConfig': return { relayUrl: 'ws://x', relayDomain: 'altb.dev' };
      case 'scanLocalPorts': return [];
      case 'getRecentTunnels': return [];
      case 'listTunnels': return [];
      case 'getOnboardingSeen': return true;
      case 'getLogFileSize': return { exists: false, sizeKb: 0 };
      case 'getAppVersion': return '1.0.0';
      default: return null;
    }
  };
}});
"""
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1040, "height": 780})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(STUB); pg.goto(APP); pg.wait_for_timeout(1200)
    vis = lambda s: pg.evaluate(f"!document.querySelector('{s}').hidden")

    pg.evaluate("window.__ctl.sendDelay = 4600")
    pg.fill("#loginEmailInput", "behruz@example.com"); pg.click("#sendCodeBtn"); pg.wait_for_timeout(4300)
    assert vis("#slowNote") and pg.is_disabled("#sendCodeBtn")
    print("1 app: slow server -> 'waking up' note while waiting      OK")
    pg.wait_for_timeout(700)
    assert vis("#emailStep2") and not vis("#slowNote")
    print("2 app: reply arrives -> code step, note gone              OK")

    pg.evaluate("window.__ctl.verifyReject = true")
    pg.fill("#loginCodeInput", "123456"); pg.click("#verifyCodeBtn"); pg.wait_for_timeout(400)
    assert "boom" in pg.inner_text("#loginError") and not pg.is_disabled("#verifyCodeBtn")
    print("3 app: IPC failure -> error shown, button NOT stuck       OK")

    pg.evaluate("window.__ctl.verifyReject = false")
    pg.evaluate("window.__ctl.sync = { synced: true, changed: true, plan: 'pro' }")
    pg.evaluate("window.__ctl.license = { plan: 'pro', tunnelLimit: 4, key: 'K', expiresAt: new Date(Date.now()+864e6).toISOString() }")
    pg.click("#verifyCodeBtn"); pg.wait_for_timeout(700)
    assert vis("#appShell")
    print("4 app: retry works, app opens                             OK")
    assert vis("#notice") and "Pro is active on your account" in pg.inner_text("#notice")
    assert pg.text_content("#planLabel") == "Pro plan" and pg.text_content("#planBadge") == "PRO"
    print("4b admin granted Pro to this email -> Pro on, with notice  OK")

    pg.click('.sb-item[data-view="settings"]'); pg.wait_for_timeout(500)
    pg.click("#loadInviteBtn"); pg.wait_for_timeout(500)
    assert pg.input_value("#inviteLinkInput") == "https://steady-gnome-747a0f.netlify.app/join.html?ref=ABC123"
    assert "1 / 3" in pg.inner_text("#inviteProgressLabel")
    print("5 app: invite link points at join.html (no more 404)      OK")
    assert not errs, errs


    import json as _j
    def fresh(init):
        q = b.new_page(viewport={"width": 1040, "height": 780}); e = []
        q.on("pageerror", lambda x: e.append(str(x)))
        q.add_init_script("window.__init = " + _j.dumps(init)); q.add_init_script(STUB); q.goto(APP); q.wait_for_timeout(900)
        return q, e
    qv = lambda q, s: q.evaluate(f"!document.querySelector('{s}').hidden")

    q, e = fresh({"acct": {"email": "old@x.co", "name": ""}, "sync": {"synced": False, "reauth": True}})
    assert qv(q, "#loginScreen") and not qv(q, "#appShell") and "session expired" in q.inner_text("#loginError")
    print("7 returning user, expired session -> back to sign-in        OK")

    q, e = fresh({"acct": {"email": "old@x.co", "name": ""}, "sync": {"synced": False, "offline": True}})
    assert qv(q, "#appShell") and not qv(q, "#loginScreen")
    assert not qv(q, "#notice") and not e
    print("8 returning user, server unreachable -> app opens, no error OK")
    b.close()
print("ALL APP CHECKS PASSED (sign-in gate, Pro by account, invite link, expired session, offline)")
