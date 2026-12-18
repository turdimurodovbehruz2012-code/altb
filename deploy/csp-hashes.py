"""python deploy/csp-hashes.py [--check]

landing-page/*.html dagi inline script'larning SHA256 hashlarini hisoblab,
vercel.json CSP script-src'ga yozadi. `--check` faqat moslikni tekshiradi (CI).
Shunday qilib CSP dan 'unsafe-inline' olib tashlanadi va har o'zgarish
(CI tekshiruvi bilan) qayta hisoblanadi.
"""
import base64
import glob
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERCEL = os.path.join(ROOT, "landing-page", "vercel.json")
SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S | re.I)


def hashes():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "landing-page", "*.html"))):
        html = open(path, encoding="utf-8", newline="").read()
        for m in SCRIPT_RE.finditer(html):
            digest = hashlib.sha256(m.group(1).encode("utf-8")).digest()
            out.append("sha256-" + base64.b64encode(digest).decode("ascii"))
    return sorted(set(out))


def rendered(data):
    sources = " ".join("'" + h + "'" for h in hashes())
    for block in data.get("headers", []):
        for header in block.get("headers", []):
            if header.get("key", "").lower() == "content-security-policy":
                value = header["value"]
                new_src = "script-src 'self'" + (" " + sources if sources else "")
                header["value"] = re.sub(r"script-src [^;]*", new_src, value, count=1)
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main():
    original = open(VERCEL, encoding="utf-8", newline="").read()
    expected = rendered(json.loads(original))
    if "--check" in sys.argv:
        if original != expected:
            print("FAIL: CSP hashes are stale. Run: python deploy/csp-hashes.py")
            return 1
        print("CSP hashes match all inline scripts (%d)." % len(hashes()))
        return 0
    if original != expected:
        open(VERCEL, "w", encoding="utf-8", newline="").write(expected)
    print("CSP script-src updated with %d inline-script hashes." % len(hashes()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
