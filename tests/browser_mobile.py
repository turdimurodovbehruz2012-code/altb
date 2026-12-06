"""python tests/browser_mobile.py — saytni telefon va planshet kengligida o'lchaydi (Chromium)."""
import os, sys
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "landing-page") + os.sep
PAGES = ["index.html", "join.html", "cli-docs.html", "legal/terms.html", "legal/privacy.html"]
fails = []
def check(cond, msg):
    if not cond: fails.append(msg)

JS_OVERFLOW = """() => { const vw = document.documentElement.clientWidth, bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el); if (cs.position === 'fixed' || cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    if (r.right > vw + 1 || r.left < -1) { let p = el.parentElement, sc = false;
      while (p && p !== document.body) { if (['auto','scroll','hidden'].includes(getComputedStyle(p).overflowX)) { sc = true; break; } p = p.parentElement; }
      if (!sc) bad.push(el.tagName + '.' + String(el.className).split(' ')[0]); } }
  return { scrollW: document.documentElement.scrollWidth, vw, bad: bad.slice(0, 4) }; }"""
JS_TAP = """() => { const out = [];
  for (const el of document.querySelectorAll('a[href], button, summary')) {
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const par = el.parentElement, inline = cs.display === 'inline' && par && par.textContent.trim().length > el.textContent.trim().length + 3;
    if (inline) continue;                                       // proza ichidagi havolalar (WCAG istisnosi)
    if (r.height < 36) out.push((el.innerText || el.getAttribute('aria-label') || el.className || '?').trim().slice(0, 24) + ' h=' + Math.round(r.height)); }
  return out.slice(0, 6); }"""
JS_FONT = """() => { const out = []; for (const el of document.querySelectorAll('body *')) {
  if (![...el.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())) continue;
  const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
  if (parseFloat(cs.fontSize) < 11) out.push((el.className || el.tagName) + ' ' + cs.fontSize); } return out.slice(0, 4); }"""

with sync_playwright() as p:
    b = p.chromium.launch()
    TRANSLATED = ("index.html", "join.html")                       # o'zbekcha matn uzunroq: sig'ishini ham o'lchaymiz
    for w, h, lang in [(w, h, l) for (w, h) in ((360, 740), (390, 844), (768, 1024)) for l in ("en", "uz")]:
        for page in PAGES:
            if lang == "uz" and page not in TRANSLATED: continue
            ctx = b.new_context(viewport={"width": w, "height": h})
            if lang == "uz": ctx.add_init_script("localStorage.setItem('altb_lang','uz')")
            pg = ctx.new_page(); errs = []; page_label = page + ("  [uz]" if lang == "uz" else "")
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto("file://" + ROOT + page); pg.wait_for_timeout(1000)
            o = pg.evaluate(JS_OVERFLOW)
            check(o["scrollW"] <= o["vw"] and not o["bad"], f"{w}px {page_label}: horizontal overflow scrollW={o['scrollW']} {o['bad']}")
            check(not errs, f"{w}px {page_label}: JS errors {errs}")
            if w == 390:
                t = pg.evaluate(JS_TAP); check(not t, f"390px {page_label}: tap targets under 36px: {t}")
                f = pg.evaluate(JS_FONT); check(not f, f"390px {page_label}: text under 11px: {f}")
            pg.close()

    # join.html: iOS zooms the page when a focused input is under 16px
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.goto("file://" + ROOT + "join.html")
    small = pg.evaluate("[...document.querySelectorAll('input')].filter(i => parseFloat(getComputedStyle(i).fontSize) < 16).map(i => i.id)")
    check(not small, f"join.html inputs under 16px (iOS auto-zoom): {small}")

    # landing page behaviour on a phone
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.goto("file://" + ROOT + "index.html"); pg.wait_for_timeout(1200)
    h1 = pg.evaluate("(() => { const e = document.querySelector('.hero h1'); const r = e.getBoundingClientRect(); return { fs: parseFloat(getComputedStyle(e).fontSize), w: r.width }; })()")
    check(h1["fs"] <= 46 and h1["w"] <= 390 - 24, f"hero h1 too large for a phone: {h1}")
    cols = pg.evaluate("getComputedStyle(document.querySelector('.route')).gridTemplateColumns.split(' ').length")
    check(cols == 1, f"route should be a single column on a phone, got {cols}")
    check(pg.evaluate("getComputedStyle(document.querySelector('.wire svg')).display") == "none", "route wire svg should be hidden on a phone")

    # burger menu
    check(pg.is_visible("#navBurger"), "burger button not visible on a phone")
    pg.click("#navBurger"); pg.wait_for_timeout(400)
    link = pg.locator("a[href='#pricing']:visible").first
    check(link.count() == 1, "no visible #pricing link after opening the menu")
    if link.count():
        link.click(); pg.wait_for_timeout(1200)
        check(pg.evaluate("window.scrollY") > 1000, "menu link did not scroll to pricing")
        check(not pg.evaluate("document.querySelector('#navBurger').classList.contains('open') || (document.querySelector('.mobile-menu')||{classList:{contains:()=>false}}).classList.contains('open')"),
              "mobile menu stayed open after choosing a link")

    # sheets must fit a short phone screen
    pg2 = b.new_page(viewport={"width": 360, "height": 600}); pg2.goto("file://" + ROOT + "index.html"); pg2.wait_for_timeout(1000)
    pg2.click("#proCta"); pg2.wait_for_timeout(500)
    s = pg2.evaluate("(() => { const e = document.getElementById('upgradeSheet'); const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);"
                     " return { top: r.top, bottom: r.bottom, h: innerHeight, oy: cs.overflowY }; })()")
    fits = s["top"] >= 0 and s["bottom"] <= s["h"]
    check(fits or s["oy"] in ("auto", "scroll"), f"upgrade sheet does not fit a 600px-high phone and cannot scroll: {s}")
    b.close()

for f in fails: print("FAIL:", f)
print(f"\n{len(fails)} problem(s)" if fails else "ALL MOBILE CHECKS PASSED (5 pages x 3 widths, tap targets, fonts, iOS zoom, menu, sheet)")
sys.exit(1 if fails else 0)
