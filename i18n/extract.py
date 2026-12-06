"""python i18n/extract.py FILE.html  — HTML'dagi ko'rinadigan matnlarni (va placeholder/title/aria-label) chiqaradi."""
import re, sys
from html.parser import HTMLParser

SKIP = {"script", "style", "code", "pre", "textarea", "noscript"}
ATTRS = ("placeholder", "title", "aria-label", "alt")

class P(HTMLParser):
    def __init__(s): super().__init__(convert_charrefs=True); s.stack, s.out = [], []
    def handle_starttag(s, tag, attrs):
        if tag not in ("br", "meta", "link", "input", "img", "path", "circle", "rect", "polyline", "line", "stop"): s.stack.append(tag)
        for k, v in attrs:
            if k in ATTRS and v and re.search(r"[A-Za-z]{2}", v): s.out.append(norm(v))
    def handle_endtag(s, tag):
        if tag in s.stack:
            while s.stack and s.stack.pop() != tag: pass
    def handle_data(s, d):
        if any(t in SKIP for t in s.stack): return
        t = norm(d)
        if t and re.search(r"[A-Za-z]{2}", t): s.out.append(t)

def norm(t): return re.sub(r"\s+", " ", t).strip()

def extract(path):
    p = P(); p.feed(open(path, encoding="utf-8").read())
    seen, res = set(), []
    for t in p.out:
        if t not in seen: seen.add(t); res.append(t)
    return res

if __name__ == "__main__":
    for i, t in enumerate(extract(sys.argv[1])): print(f"{i:>3}| {t}")
