"""python backend-auth/tests/run_all.py"""
import glob, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); failed = 0
for t in sorted(glob.glob(os.path.join(here, "test_*.py"))):
    print("=== " + os.path.basename(t))
    r = subprocess.run([sys.executable, t], cwd=here)
    failed += r.returncode != 0
print("\n" + ("ALL TEST FILES PASSED" if not failed else f"{failed} TEST FILE(S) FAILED")); sys.exit(1 if failed else 0)
