"""python tests/test_i18n_coverage.py — har bir ko'rinadigan matn tarjima qilingan (yoki ataylab qoldirilgan) bo'lishi shart."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "i18n")); import extract, build
problems = []
for rel, js in build.TARGETS.items():
    def hook(pairs):
        keys = [k for k, _ in pairs]; dup = sorted({k for k in keys if keys.count(k) > 1})
        if dup: problems.append(f"{js}: duplicate keys {dup[:3]}")
        return dict(pairs)
    data = json.load(open(os.path.join(ROOT, "i18n", js), encoding="utf-8"), object_pairs_hook=hook)
    d, keep = data["dict"], set(data["keep"]); pats = [(re.compile(a), b) for a, b in data["patterns"]]
    for en, uz in d.items():
        if not uz.strip(): problems.append(f"{js}: empty translation for {en!r}")
        if en != en.strip() or "  " in en: problems.append(f"{js}: key not normalised {en!r}")
    for p_, out in pats:
        for g in re.findall(r"\$(\d)", out):
            if int(g) > p_.groups: problems.append(f"{js}: pattern {p_.pattern!r} has no group ${g}")
    for s in extract.extract(os.path.join(ROOT, rel)):
        if s in d or s in keep or any(p_.match(s) for p_, _ in pats): continue
        problems.append(f"{rel}: NOT TRANSLATED: {s!r}")
stale = build.build(check_only=True)
if stale: problems.append(f"built HTML is stale, run i18n/build.py: {stale}")
for pr in problems: print("FAIL:", pr)
print(f"\n{len(problems)} problem(s)" if problems else "ALL I18N COVERAGE CHECKS PASSED (landing, join, app)")
sys.exit(1 if problems else 0)
