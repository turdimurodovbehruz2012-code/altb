"""python i18n/build.py — engine.js + *.json lug'atlarini HTML fayllarga joylaydi (qayta ishga tushirish xavfsiz)."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGETS = {
    "landing-page/index.html": "landing.json",
    "landing-page/join.html": "join.json",
    "desktop-app-electron/renderer/index.html": "app.json",
}
START, END = "<!-- ALTB-I18N-START -->", "<!-- ALTB-I18N-END -->"

def block(json_name):
    data = json.load(open(os.path.join(ROOT, "i18n", json_name), encoding="utf-8"))
    engine = open(os.path.join(ROOT, "i18n", "engine.js"), encoding="utf-8").read()
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (f"{START}\n<script>window.ALTB_DICT={dump(data['dict'])};window.ALTB_KEEP={dump(data['keep'])};"
            f"window.ALTB_PATTERNS={dump(data['patterns'])};</script>\n<script>\n{engine}</script>\n{END}")

def build(check_only=False):
    stale = []
    for rel, js in TARGETS.items():
        path = os.path.join(ROOT, rel); html = open(path, encoding="utf-8").read()
        b = block(js)
        if START in html:
            new = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda m: b, html, count=1, flags=re.S)
        else:
            i = html.rindex("</body>"); new = html[:i] + b + "\n" + html[i:]
        if new != html:
            stale.append(rel)
            if not check_only: open(path, "w", encoding="utf-8").write(new)
    if stale and not check_only:
        # Inline script matni o'zgardi -> CSP hashlarini qayta hisoblaymiz.
        import subprocess
        subprocess.run([sys.executable, os.path.join(ROOT, "deploy", "csp-hashes.py")], check=False)
    return stale

if __name__ == "__main__":
    s = build(check_only="--check" in sys.argv)
    print(("STALE: " if "--check" in sys.argv else "updated: ") + (", ".join(s) if s else "nothing to do"))
    sys.exit(1 if ("--check" in sys.argv and s) else 0)
