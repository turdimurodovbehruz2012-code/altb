"""python deploy/csp-hashes.py [--check]

Inline script'larning SHA256 hashlarini hisoblab ikki joyga yozadi:
  1) landing-page/vercel.json -> CSP script-src
  2) desktop-app-electron/renderer/index.html -> <meta http-equiv="Content-Security-Policy">

`--check` faqat moslikni tekshiradi (CI). Shunday qilib `unsafe-inline` olib
tashlanadi va har o'zgarish (i18n build yoki qo'lda) qayta hisoblanadi.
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
RENDERER = os.path.join(ROOT, "desktop-app-electron", "renderer", "index.html")
SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S | re.I)


def file_hashes(path):
    html = open(path, encoding="utf-8", newline="").read()
    out = []
    for m in SCRIPT_RE.finditer(html):
        # Windows (CRLF) va Linux/CI/Vercel (LF) bir xil hash hisoblaydi.
        content = m.group(1).replace("\r\n", "\n").encode("utf-8")
        digest = hashlib.sha256(content).digest()
        out.append("sha256-" + base64.b64encode(digest).decode("ascii"))
    return sorted(set(out))


def sources(hs):
    return " ".join("'" + h + "'" for h in hs)


def site_hashes():
    out = []
    # Barcha ichki papkalar (legal/, .well-known/ va boshqalar) ham qamrab olinishi shart:
    # aks holda subpapkaga qo'shilgan inline script CSP hash'iga kirmay qoladi.
    for path in sorted(glob.glob(os.path.join(ROOT, "landing-page", "**", "*.html"), recursive=True)):
        out.extend(file_hashes(path))
    return sorted(set(out))


def rendered_vercel(data):
    src = "script-src 'self'" + ((" " + sources(site_hashes())) if site_hashes() else "")
    for block in data.get("headers", []):
        for header in block.get("headers", []):
            if header.get("key", "").lower() == "content-security-policy":
                header["value"] = re.sub(r"script-src [^;]*", src, header["value"], count=1)
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def rendered_renderer(html):
    hs = file_hashes(RENDERER)
    src = "script-src 'self'" + ((" " + sources(hs)) if hs else "")
    return re.sub(r"script-src [^;]*", src, html, count=1)


def main():
    check = "--check" in sys.argv
    stale = []

    original = open(VERCEL, encoding="utf-8", newline="").read()
    expected = rendered_vercel(json.loads(original))
    if original != expected:
        stale.append("landing-page/vercel.json")
        if not check:
            open(VERCEL, "w", encoding="utf-8", newline="").write(expected)

    original = open(RENDERER, encoding="utf-8", newline="").read()
    expected = rendered_renderer(original)
    if original != expected:
        stale.append("desktop-app-electron/renderer/index.html")
        if not check:
            open(RENDERER, "w", encoding="utf-8", newline="").write(expected)

    if check:
        if stale:
            print("FAIL: CSP hashes are stale: " + ", ".join(stale))
            return 1
        print("CSP hashes match (%d site, %d renderer inline scripts)." %
              (len(site_hashes()), len(file_hashes(RENDERER))))
        return 0
    print("CSP script-src updated (%d site, %d renderer hashes)." %
          (len(site_hashes()), len(file_hashes(RENDERER))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
