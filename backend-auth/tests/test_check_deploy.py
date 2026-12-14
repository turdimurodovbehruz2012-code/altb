import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
BACK = os.path.dirname(HERE)
SCRIPT = os.path.join(BACK, "check_deploy.py")

def run(cwd): return subprocess.run([sys.executable, os.path.join(cwd, "check_deploy.py")], capture_output=True, text=True)

# 1) the shipped tree is complete (manage.py + jprqbackend + migrations) -> must pass
r = subprocess.run([sys.executable, SCRIPT], capture_output=True, text=True)
assert r.returncode == 0, r.stdout
print("1 complete shipped tree -> passes                           OK")

# 2) a complete synthetic project passes
tmp = tempfile.mkdtemp()
try:
    b = os.path.join(tmp, "backend-auth"); os.makedirs(os.path.join(b, "jprqbackend")); os.makedirs(os.path.join(b, "accounts", "migrations"))
    shutil.copy(SCRIPT, b)
    open(os.path.join(tmp, "render.yaml"), "w").write("startCommand: gunicorn jprqbackend.wsgi:application\n")
    open(os.path.join(b, "manage.py"), "w").write("os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'jprqbackend.settings')\n")
    open(os.path.join(b, "jprqbackend", "settings.py"), "w").write("# >>> ALTB-PRODUCTION-BLOCK (Render) >>>\n")
    open(os.path.join(b, "requirements.txt"), "w").write("Django\n")
    open(os.path.join(b, "build.sh"), "w").write("#!/bin/sh\n")
    open(os.path.join(b, "accounts", "migrations", "0001_initial.py"), "w").write("License Referral ip_address Subdomain AbuseReport is_banned\n")
    r = run(b); assert r.returncode == 0, r.stdout
    print("2 complete project -> passes                                OK")

    # 3) missing settings block is caught
    open(os.path.join(b, "jprqbackend", "settings.py"), "w").write("# nothing\n")
    r = run(b); assert r.returncode == 1 and "render_settings" in r.stdout
    open(os.path.join(b, "jprqbackend", "settings.py"), "w").write("# ALTB-PRODUCTION-BLOCK\n")
    print("3 settings block missing -> caught                          OK")

    # 4) stale migrations (models newer than migrations) are caught
    open(os.path.join(b, "accounts", "migrations", "0001_initial.py"), "w").write("License\n")
    r = run(b); assert r.returncode == 1 and "Referral" in r.stdout and "ip_address" in r.stdout
    print("4 migrations missing Referral/ip_address -> caught          OK")

    # 4b) new subdomain/abuse tables must be migrated too
    open(os.path.join(b, "accounts", "migrations", "0001_initial.py"), "w").write("License Referral ip_address AbuseReport is_banned\n")
    r = run(b); assert r.returncode == 1 and "Subdomain" in r.stdout
    open(os.path.join(b, "accounts", "migrations", "0001_initial.py"), "w").write("License Referral ip_address Subdomain AbuseReport is_banned\n")
    print("4b migrations missing Subdomain -> caught                  OK")

    # 5) a tracked .env is caught (needs git)
    if shutil.which("git"):
        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
        open(os.path.join(b, ".env"), "w").write("X=1\n")
        subprocess.run(["git", "add", "-f", "backend-auth/.env"], cwd=tmp, check=True)
        r = run(b); assert r.returncode == 1 and ".env" in r.stdout
        print("5 .env tracked by git -> caught                             OK")
    else:
        print("5 skipped (git not available)")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("ALL CHECK_DEPLOY TESTS PASSED")
