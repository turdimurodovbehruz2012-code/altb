"""python tests/test_claims_guard.py — mahsulotda YO'Q narsa haqida da'volar yoki ko'chirilgan iboralar qaytib kelmasligini kafolatlaydi."""
import glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = (glob.glob(os.path.join(ROOT, "landing-page", "*.html")) + glob.glob(os.path.join(ROOT, "landing-page", "legal", "*.html")) +
         [os.path.join(ROOT, "desktop-app-electron", "renderer", "index.html")] + glob.glob(os.path.join(ROOT, "i18n", "*.json")))
FORBIDDEN = {
  "auth-gated": "tunnellar sukut bo'yicha himoyalanmagan (parol faqat Pro, qo'lda)",
  "private by default": "tunnellar sukut bo'yicha ochiq",
  "rate limit": "tezlik cheklovi amalga oshirilmagan",
  "require auth token": "bunday sozlama yo'q edi",
  "role-based": "rollar mavjud emas", "sso on request": "SSO mavjud emas", "priority tunnel": "ustuvor tezlik yo'q",
  "all systems operational": "orqasida monitoring yo'q",
  "single binary": "CLI Node.js talab qiladi",
  "trusted by developers who ship": "haqiqiy foydalanuvchilar fikri yo'q",
  "dilnoza k.": "o'ylab topilgan fikr", "aziz r.": "o'ylab topilgan fikr", "malika t.": "o'ylab topilgan fikr",
  "gets localhost online instantly": "jprq.io'dan ko'chirilgan ibora", "every request in view": "jprq.io'dan ko'chirilgan ibora",
  "no network ritual": "jprq.io'dan ko'chirilgan ibora", "ship a product": "jprq.io'dan ko'chirilgan ibora",
}
bad = []
for f in FILES:
    text = re.sub(r"<!-- ALTB-I18N-START -->.*?<!-- ALTB-I18N-END -->", "", open(f, encoding="utf-8").read(), flags=re.S) if f.endswith(".html") else open(f, encoding="utf-8").read()
    low = text.lower()
    for term, why in FORBIDDEN.items():
        if term in low: bad.append(f"{os.path.relpath(f, ROOT)}: '{term}'  ({why})")
for b in bad: print("FAIL:", b)
print(f"\n{len(bad)} forbidden claim(s)" if bad else f"ALL CLAIMS CHECKS PASSED ({len(FILES)} files, {len(FORBIDDEN)} forbidden phrases)")
sys.exit(1 if bad else 0)
