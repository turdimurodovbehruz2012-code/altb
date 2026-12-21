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

# 6 CI action'lari SHA'ga pin qilingan (floating tag yo'q)
pins = {
    "actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683": "v4.2.2",
    "actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020": "v4.4.0",
    "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065": "v5.6.0",
    "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02": "v4.6.2",
    "gitleaks/gitleaks-action@ff98106e4c7b2bc287b24eaf42907196329070c7": "v2.3.9",
}
workflows = [f for f in os.listdir(W) if f.endswith((".yml", ".yaml"))]
assert workflows
for name in workflows:
    body = open(os.path.join(W, name), encoding="utf-8").read()
    for floating in ["actions/checkout@v4", "actions/setup-node@v4", "actions/setup-python@v5",
                     "actions/upload-artifact@v4", "gitleaks/gitleaks-action@v2"]:
        assert floating not in body, f"{name}: unfpinned {floating}"
for pin in pins:
    assert any(pin in open(os.path.join(W, n), encoding="utf-8").read() for n in workflows), "missing pin: " + pin
print("6 barcha CI action'lari commit SHA'ga pin qilingan             OK")

# 7 audit/SBOM tool versiyalari ham qulflangan
audit = open(os.path.join(W, "dependency-audit.yml"), encoding="utf-8").read()
assert "pip-audit==2.9.0" in audit
sbom = open(os.path.join(W, "sbom.yml"), encoding="utf-8").read()
assert "@cyclonedx/cyclonedx-npm@3.0.0" in sbom and "cyclonedx-bom==5.1.1" in sbom
print("7 audit va SBOM tool versiyalari pin qilingan                 OK")

# 8 Release checksum fayli avtomatik yaratiladi va yuklanadi
build = open(os.path.join(W, "build.yml"), encoding="utf-8").read()
assert "SHA256SUMS.txt" in build and "gh release upload" in build and "needs: build" in build
print("8 Release SHA256SUMS.txt avtomatik yuklanadi                  OK")
