"""JSON kirish shakli: null/array/primitive payload'lar 500 emas, 400 qaytaradi."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, BACKEND)

from stub_django import load_views  # noqa: E402

load_views()
from accounts import auditlog  # noqa: E402

views = open(os.path.join(BACKEND, "accounts", "views.py"), encoding="utf-8").read()
admin_api = open(os.path.join(BACKEND, "accounts", "admin_api.py"), encoding="utf-8").read()

# Har bir json.loads(request.body) dan keyin dict tekshiruvi bor.
loads = views.count("data = json.loads(request.body)")
guards = views.count('if not isinstance(data, dict):\n        return _j({"error": "Invalid request"}, status=400)')
assert loads >= 10, "expected JSON body endpoints"
assert guards == loads, f"dict guard missing: {loads} loads, {guards} guards"
assert "return data if isinstance(data, dict) else None" in admin_api

# Audit zanjirida obyekt bo'lmagan JSON satri xatolik bilan rad etiladi.
ok, count, err = auditlog.verify_chain(["null\n"])
assert (ok, count) == (False, 0) and "non-object JSON" in err, (ok, count, err)
ok, count, err = auditlog.verify_chain(["[]\n"])
assert (ok, count) == (False, 0) and "non-object JSON" in err, (ok, count, err)

print("ALL JSON SHAPE CHECKS PASSED")
