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

# 1) Sayt JS'i sintaktik jihatdan to'g'ri (ilgari \" escape xatosi butun JS'ni buzgandi).
scripts = [
    m.group(2)
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", site, re.S | re.I)
    if "application/ld+json" not in m.group(1)
]
assert scripts, "no inline JS found on landing page"
node = shutil.which("node")
if node:
    with tempfile.TemporaryDirectory() as td:
        for i, body in enumerate(scripts):
            f = Path(td) / f"script_{i}.js"
            f.write_text(body, encoding="utf-8")
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
            assert r.returncode == 0, f"landing script {i}: {r.stderr.strip()}"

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
]:
    assert needle in app, f"renderer missing {needle!r}"

# 5) "No bodies stored" da'vosi default xatti-harakatga mos: opt-in flaglar.
assert 'process.env.ALTB_CAPTURE_BODIES === "1"' in main
assert 'process.env.ALTB_CAPTURE_SENSITIVE_HEADERS === "1"' in main

# 6) CSP hashlari Windows (CRLF) va Linux (LF) da bir xil.
csp_src = (ROOT / "deploy" / "csp-hashes.py").read_text(encoding="utf-8")
assert 'replace("\\r\\n", "\\n")' in csp_src, "CSP hashing must normalize CRLF"

# 7) Yangi matnlar UZ lug'atda bor.
for name, keys in [
    ("landing.json", ["No bodies stored", "Privacy by default", "Your traffic stays yours.",
                      "Visible in the inspector", "Never stored by default", "Latency"]),
    ("app.json", ["No bodies stored", "Bodies and sensitive headers are not stored by default",
                  "Latency", "Last 24 requests", "Recent response times"]),
]:
    d = json.loads((ROOT / "i18n" / name).read_text(encoding="utf-8"))["dict"]
    for k in keys:
        assert k in d and d[k].strip(), f"{name} missing UZ translation for {k!r}"

print("Privacy UI and CSP portability checks passed")
