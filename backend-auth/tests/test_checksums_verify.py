"""Release checksum tekshiruvi: buzilgan fayl va xavfli manifest yo'li rad etiladi."""
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCRIPT = os.path.join(ROOT, "deploy", "verify-checksums.py")

passed = 0


def check(cond, label):
    global passed
    assert cond, label
    passed += 1
    print("  ok  " + label)


def run(manifest):
    return subprocess.run([sys.executable, SCRIPT, manifest, workdir],
                          capture_output=True, text=True).returncode


with tempfile.TemporaryDirectory() as workdir:
    target = os.path.join(workdir, "ALTB-Setup.exe")
    with open(target, "wb") as fh:
        fh.write(b"installer-bytes")
    digest = hashlib.sha256(b"installer-bytes").hexdigest()
    manifest = os.path.join(workdir, "SHA256SUMS.txt")

    with open(manifest, "w", encoding="ascii") as fh:
        fh.write(f"{digest}  ALTB-Setup.exe\n")
    check(run(manifest) == 0, "to'g'ri checksum tasdiqlanadi")

    with open(target, "ab") as fh:
        fh.write(b"tampered")
    check(run(manifest) == 1, "o'zgartirilgan fayl rad etiladi")

    with open(manifest, "w", encoding="ascii") as fh:
        fh.write(f"{digest}  ..\\outside.exe\n")
    check(run(manifest) == 1, "manifest ichidagi .. yo'li rad etiladi")

    with open(manifest, "w", encoding="ascii") as fh:
        fh.write("not-a-checksum  ALTB-Setup.exe\n")
    check(run(manifest) == 1, "noto'g'ri manifest satri rad etiladi")

print(f"\n{passed} ta checksum tekshiruvi o'tdi")
