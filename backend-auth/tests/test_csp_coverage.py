"""CSP hash qamrovi: landing-page ning barcha subpapkalari ham tekshirilishi shart."""
import base64
import glob
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
ROOT = os.path.dirname(BACKEND)

SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S | re.I)
TOOL = os.path.join(ROOT, "deploy", "csp-hashes.py")
VERCEL = os.path.join(ROOT, "landing-page", "vercel.json")

passed = 0


def check(cond, label):
    global passed
    assert cond, label
    passed += 1
    print("  ok  " + label)


tool_src = open(TOOL, encoding="utf-8").read()
check('"**"' in tool_src and "recursive=True" in tool_src, "CSP hash skaneri subpapkalarni ham qamrab oladi")
check('replace("\\r\\n", "\\n")' in tool_src, "CSP hash Windows/Linux satr yakuniga bog'liq emas")

config = json.load(open(VERCEL, encoding="utf-8"))
csp = ""
for block in config.get("headers", []):
    for header in block.get("headers", []):
        if header.get("key", "").lower() == "content-security-policy":
            csp += " " + str(header.get("value", ""))
declared = set(re.findall(r"sha256-[A-Za-z0-9+/=]+", csp))
script_match = re.search(r"script-src ([^;]*)", csp)
script_src = script_match.group(1) if script_match else ""
check(bool(script_match) and "unsafe-inline" not in script_src and "unsafe-eval" not in script_src,
      "script-src faqat o'z manba + hash, unsafe yo'q")
check("frame-ancestors 'none'" in csp and "object-src 'none'" in csp,
      "frame-ancestors/object-src qat'iy cheklangan")

html_files = sorted(glob.glob(os.path.join(ROOT, "landing-page", "**", "*.html"), recursive=True))
check(len(html_files) >= 7, f"barcha HTML fayllar topildi ({len(html_files)})")
missing = []
for path in html_files:
    html = open(path, encoding="utf-8", newline="").read()
    for m in SCRIPT_RE.finditer(html):
        content = m.group(1).replace("\r\n", "\n").encode("utf-8")
        digest = hashlib.sha256(content).digest()
        h = "sha256-" + base64.b64encode(digest).decode("ascii")
        if h not in declared:
            missing.append((os.path.relpath(path, ROOT), h))
check(not missing, f"har bir inline script CSP hash'ida bor (yetishmaydi: {missing})")

for directive in ("default-src 'self'", "base-uri 'self'", "upgrade-insecure-requests"):
    check(directive in csp, f"CSP: {directive}")

print(f"\n{passed} ta CSP qamrov tekshiruvi o'tdi")
