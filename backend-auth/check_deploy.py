#!/usr/bin/env python3
"""
Deploy'dan oldingi tekshiruv. Ishga tushirish:  python check_deploy.py
Django kerak emas. Nima yetishmayotganini aytadi.
"""
import glob, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
problems, warnings = [], []

def p(*parts): return os.path.join(HERE, *parts)
def read(path):
    with open(path, encoding="utf-8", errors="ignore") as f: return f.read()

# manage.py + project package
project = None
if not os.path.exists(p("manage.py")):
    problems.append("backend-auth/manage.py yo'q — Django loyihasi shu papkada bo'lishi kerak (render.yaml rootDir: backend-auth).")
else:
    m = re.search(r"DJANGO_SETTINGS_MODULE['\"]\s*,\s*['\"]([\w]+)\.settings", read(p("manage.py")))
    project = m.group(1) if m else None
    if not project:
        warnings.append("manage.py ichidan loyiha nomini aniqlab bo'lmadi.")

settings_path = p(project, "settings.py") if project else None
if project and not os.path.exists(settings_path):
    problems.append(f"{project}/settings.py topilmadi.")
elif settings_path:
    s = read(settings_path)
    if "ALTB-PRODUCTION-BLOCK" not in s:
        problems.append("settings.py oxiriga render_settings.py ichidagi blok qo'shilmagan.")

# render.yaml start command must match the project name
ry = os.path.join(ROOT, "render.yaml")
if not os.path.exists(ry):
    problems.append("render.yaml repozitoriy ildizida yo'q.")
elif project and f"{project}.wsgi" not in read(ry):
    problems.append(f"render.yaml startCommand '{project}.wsgi' ni ishlatishi kerak.")

if not os.path.exists(p("requirements.txt")): problems.append("requirements.txt yo'q.")
if not os.path.exists(p("build.sh")): problems.append("build.sh yo'q.")

# migrations must exist and cover the newer models
mig = sorted(glob.glob(p("accounts", "migrations", "0*.py")))
if not mig:
    problems.append("accounts/migrations/ bo'sh — `python manage.py makemigrations accounts` qiling va GitHub'ga yuklang.")
else:
    blob = "\n".join(read(f) for f in mig)
    for needle, why in (("Referral", "taklif tizimi"), ("ip_address", "spam himoyasi"), ("License", "litsenziya"),
                        ("Subdomain", "bepul manzillar"), ("AbuseReport", "shikoyatlar"), ("is_banned", "ban holati")):
        if not re.search(needle, blob):
            problems.append(f"migratsiyalarda '{needle}' ({why}) yo'q — `makemigrations accounts` qilib, yangi faylni yuklang.")

# .env must never be tracked
try:
    out = subprocess.run(["git", "ls-files"], cwd=HERE, capture_output=True, text=True, timeout=15)
    if out.returncode == 0:
        tracked = [l for l in out.stdout.splitlines() if re.search(r"(^|/)\.env$", l)]
        if tracked:
            problems.append(f"{tracked} git'da KUZATILMOQDA — `git rm --cached` qiling va parollarni almashtiring.")
    else:
        warnings.append("git repozitoriy topilmadi — .env tekshirilmadi.")
except Exception:
    warnings.append("git ishlamadi — .env tekshirilmadi.")

for w in warnings: print("OGOHLANTIRISH:", w)
for x in problems: print("MUAMMO:", x)
if problems:
    print(f"\n{len(problems)} ta muammo. Tuzatib qayta ishga tushiring."); sys.exit(1)
print("Hammasi joyida." if not warnings else "\nMuammo yo'q (ogohlantirishlarni ko'rib chiqing).")
