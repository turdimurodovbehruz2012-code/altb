"""python tests/test_privacy_ui.py — privacy UI va CSP hash mustaqilligi testlari."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
site = (ROOT / "landing-page" / "index.html").read_text(encoding="utf-8")
app = (ROOT / "desktop-app-electron" / "renderer" / "index.html").read_text(encoding="utf-8")
main = (ROOT / "desktop-app-electron" / "main.js").read_text(encoding="utf-8")

# 1) Sayt va ilova JS'i sintaktik jihatdan to'g'ri (ilgari \" escape xatosi butun JS'ni buzgandi).
node = shutil.which("node")
if node:
    with tempfile.TemporaryDirectory() as td:
        admin_panel = (ROOT / "backend-auth" / "admin_panel" / "index.html").read_text(encoding="utf-8")
        for label, html in [("landing", site), ("renderer", app), ("admin_panel", admin_panel)]:
            scripts = [
                m.group(2)
                for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S | re.I)
                if "application/ld+json" not in m.group(1)
            ]
            assert scripts, f"no inline JS found in {label}"
            for i, body in enumerate(scripts):
                f = Path(td) / f"{label}_{i}.js"
                f.write_text(body, encoding="utf-8")
                r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
                assert r.returncode == 0, f"{label} script {i}: {r.stderr.strip()}"

# 2) Saytdagi yangi "Privacy by default" dizayni va latency sparkline ulangan.
for needle in [
    'id="privacy"',
    "Privacy by default",
    "Your traffic stays yours.",
    "No bodies stored",
    "No tokens logged",
    "Visible in the inspector",
    "Never stored by default",
    'id="pmSparkline"',
    "function updateSparkline(ms)",
    "updateSparkline(ms);",
    'id="pmP95"',
    'data-pm-method="GET"',
    "function applyPmMethod(method)",
    'id="hardening"',
    "Hardened at every hop.",
    ".well-known/security.txt",
    'href="abuse.html"',
    'id="cli-walk"',
    "Three commands to a live link.",
    "function renderWalkStep(idx)",
    'id="walkCopyBtn"',
]:
    assert needle in site, f"landing page missing {needle!r}"

# 3) cp1251 mojibake qaytib kelmagan.
MOJIBAKE = ["\u0432\u0402", "\u0412\u00b7", "\u0440\u045f", "\u0432\u20ac", "\u0412\u00a9"]
for rel in ["landing-page/index.html", "landing-page/join.html", "landing-page/abuse.html",
            "i18n/landing.json", "i18n/join.json", "i18n/app.json"]:
    text = (ROOT / rel).read_text(encoding="utf-8")
    for bad in MOJIBAKE:
        assert bad not in text, f"{rel} contains mojibake {bad!r}"

# 4) Desktop ilovasida maxfiylik indikatori va real latency pulse ishlaydi.
for needle in [
    'class="req-privacy-pill"',
    'title="Bodies and sensitive headers are not stored by default"',
    "No bodies stored",
    'id="reqSpark"',
    "function updateReqSpark(duration)",
    "updateReqSpark(data.duration);",
    'id="reqP95"',
    'id="reqErrorsBtn"',
    "let reqErrorsOnly = false;",
    "(!reqErrorsOnly || Number(row.dataset.status) >= 400)",
    'id="securityStatusSection"',
    "Security status",
    "Basic Auth brute-force limit: 10 failed attempts per minute per IP",
    "function formatUptime(seconds)",
    "function startUptimeTicker()",
    'class="tunnel-uptime"',
    'id="reqBreakdown"',
    'data-rb="2"',
    "function visibleReqRows()",
    "function selectReqRow(index)",
    'e.key === "ArrowDown" || e.key === "ArrowUp"',
    "openRequestDetail(row.dataset.requestId)",
]:
    assert needle in app, f"renderer missing {needle!r}"

# 4b) CLI docs yangi `altb doctor` buyrug'ini qamrab oladi.
cli_docs = (ROOT / "landing-page" / "cli-docs.html").read_text(encoding="utf-8")
for needle in ['id="doctor"', "altb doctor [port]", "altb doctor 8000", "altb logout"]:
    assert needle in cli_docs, f"cli-docs.html missing {needle!r}"
assert " ? " not in cli_docs, "cli-docs.html contains broken arrow glyphs"

# 5) "No bodies stored" da'vosi default xatti-harakatga mos: opt-in flaglar.
assert 'process.env.ALTB_CAPTURE_BODIES === "1"' in main
assert 'process.env.ALTB_CAPTURE_SENSITIVE_HEADERS === "1"' in main

# 6) CSP hashlari Windows (CRLF) va Linux (LF) da bir xil.
csp_src = (ROOT / "deploy" / "csp-hashes.py").read_text(encoding="utf-8")
assert 'replace("\\r\\n", "\\n")' in csp_src, "CSP hashing must normalize CRLF"

# 7) Yangi matnlar UZ lug'atda bor.
for name, keys in [
    ("landing.json", ["No bodies stored", "Privacy by default", "Your traffic stays yours.",
                      "Visible in the inspector", "Never stored by default", "Latency",
                      "Built without Cloudflare", "Hardened at every hop.", "Signed relay auth",
                      "CSP hash-locked", "Audit hash-chain", "Abuse reporting", "Filter by method",
                      "Terminal walkthrough", "Three commands to a live link.", "CLI steps"]),
    ("app.json", ["No bodies stored", "Bodies and sensitive headers are not stored by default",
                  "Latency", "Last 24 requests", "Recent response times", "Security status",
                  "Request privacy", "Password-protected tunnels", "Encrypted relay",
                  "Show only 4xx and 5xx responses", "Status breakdown"]),
]:
    d = json.loads((ROOT / "i18n" / name).read_text(encoding="utf-8"))["dict"]
    for k in keys:
        assert k in d and d[k].strip(), f"{name} missing UZ translation for {k!r}"

print("Privacy UI and CSP portability checks passed")
