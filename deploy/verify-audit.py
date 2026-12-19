"""Xavfsizlik audit logining butunligini tekshiradi.

    python deploy/verify-audit.py [log-fayl] [--expect N]

Log fayl berilmasa, AUDIT_LOG_FILE muhit o'zgaruvchisidan olinadi.
--expect berilsa, log oxirining qisqartirilgani ham aniqlanadi (joriy
jarayondagi ``auditlog.audit_stats()['seq']`` qiymatini yozib qo'yish mumkin).
Zanjir kaliti: AUDIT_CHAIN_SECRET yoki backend SECRET_KEY — tekshiruvchi
muhitda ham xuddi shu kalit bo'lishi shart.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(os.path.dirname(HERE), "backend-auth")
sys.path.insert(0, BACKEND)

from accounts import auditlog  # noqa: E402


def main(argv):
    args = list(argv)
    expected = None
    if "--expect" in args:
        i = args.index("--expect")
        if i + 1 >= len(args):
            print("--expect uchun son kerak")
            return 2
        try:
            expected = int(args[i + 1])
        except ValueError:
            print("--expect faqat butun son bo'lishi mumkin")
            return 2
        del args[i:i + 2]
    path = (args[0] if args else os.environ.get("AUDIT_LOG_FILE", "")).strip()
    if not path:
        print("Foydalanish: python deploy/verify-audit.py <log-fayl> [--expect N]")
        return 2
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError as exc:
        print(f"Log o'qilmadi: {exc}")
        return 2

    ok, count, error = auditlog.verify_chain(lines, expected_count=expected)
    if ok:
        print(f"OK: {count} ta audit yozuvi tekshirildi, zanjir butun.")
        return 0
    print(f"FAIL: zanjir buzildi ({count} yozuv tekshirildi): {error}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
