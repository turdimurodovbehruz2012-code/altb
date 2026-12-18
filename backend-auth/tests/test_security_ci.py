"""Xavfsizlik CI qatlami (secret scan, SBOM, CSP, dependency audit) joyida bo'lishi shart."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, ".github", "workflows")

required = [
    ".gitleaks.toml",
    ".github/workflows/secret-scan.yml",
    ".github/workflows/sbom.yml",
    ".github/workflows/dependency-audit.yml",
    ".github/workflows/csp-check.yml",
    "deploy/csp-hashes.py",
]
for rel in required:
    assert os.path.isfile(os.path.join(ROOT, rel)), "missing: " + rel
print("1 barcha xavfsizlik CI fayllari mavjud                       OK")

scan = open(os.path.join(W, "secret-scan.yml"), encoding="utf-8").read()
assert "fetch-depth: 0" in scan, "butun tarix skan qilinishi kerak"
assert "gitleaks" in scan
print("2 gitleaks butun git tarixini tekshiradi                     OK")

sbom = open(os.path.join(W, "sbom.yml"), encoding="utf-8").read()
assert "cyclonedx" in sbom.lower() and "upload-artifact" in sbom
print("3 SBOM (CycloneDX) release'da artifact sifatida yaratiladi   OK")

csp = open(os.path.join(ROOT, "landing-page", "vercel.json"), encoding="utf-8").read()
assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
print("4 website CSP script-src da unsafe-inline yo'q               OK")

ren = open(os.path.join(ROOT, "desktop-app-electron", "renderer", "index.html"), encoding="utf-8").read()
ren_src = ren.split("script-src")[1].split(";")[0]
assert "unsafe-inline" not in ren_src and "sha256-" in ren_src
print("5 renderer CSP script-src ham hash asosida                   OK")
