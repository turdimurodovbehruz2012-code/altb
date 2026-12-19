"""SHA256SUMS.txt manifestidagi release fayllarini tekshiradi.

    python deploy/verify-checksums.py SHA256SUMS.txt [fayllar-papogi]

Checksums.ps1 faqat manifest yaratadi; bu skript esa yuklab olingan faylning
ozgarib ketmaganligini tasdiqlaydi. Tarmoq so'rovi yo'q.
"""
import hashlib
import hmac
import os
import re
import sys

LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(manifest_path, base_dir):
    try:
        with open(manifest_path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError as exc:
        print(f"Manifest o'qilmadi: {exc}")
        return False

    checked = 0
    good = True
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = LINE_RE.match(line)
        if not match:
            print(f"Noto'g'ri manifest satri: {line[:120]}")
            good = False
            continue
        expected, name = match.group(1).lower(), match.group(2).strip()
        # Manifest ichidagi yo'l papogadan chiqib ketmasligi shart.
        parts = name.replace("\\", "/").split("/")
        if os.path.isabs(name) or any(p in ("", ".", "..") for p in parts[:-1]) or parts[-1] in ("", ".", ".."):
            print(f"Xavfli manifest yo'li: {name}")
            good = False
            continue
        path = os.path.join(base_dir, *parts)
        if not os.path.isfile(path):
            print(f"Fayl topilmadi: {name}")
            good = False
            continue
        actual = file_sha256(path)
        if not hmac.compare_digest(actual, expected):
            print(f"Checksum mos kelmadi: {name}")
            good = False
            continue
        checked += 1
        print(f"  ok  {name}")
    if not checked:
        good = False
        print("Hech qanday fayl tekshirilmadi.")
    print(f"{'OK' if good else 'FAIL'}: {checked} ta fayl tekshirildi.")
    return good


def main(argv):
    if not argv:
        print("Foydalanish: python deploy/verify-checksums.py SHA256SUMS.txt [papka]")
        return 2
    manifest = argv[0]
    base = argv[1] if len(argv) > 1 else os.path.dirname(os.path.abspath(manifest)) or "."
    return 0 if verify(manifest, base) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
