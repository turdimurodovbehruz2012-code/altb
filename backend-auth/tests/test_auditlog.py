"""Xavfsizlik audit logi: maxfiy qiymatlar hech qachon chiqmasligi shart."""
import json
import os
import sys
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, BACKEND)

from stub_django import load_views  # noqa: E402

load_views()  # accounts paketini haqiqiy papkaga ulaydi
from accounts import auditlog  # noqa: E402


# 1 - maxfiy kalitlar neytrallashadi, oddiy maydonlar saqlanadi
fields = {
    "password": "hunter2", "code": "123456", "access_token": "ya29.secret",
    "api_key": "rk-live-xyz", "totp": "111111", "cookie": "sid=abc",
    "X-Signature": "deadbeef", "reason": "bad", "attempts": 3,
    "email": "user@example.com", "ip": "203.0.113.9",
}
safe = auditlog.redact(fields)
for key in ("password", "code", "access_token", "api_key", "totp", "cookie", "X-Signature"):
    assert safe[key] == "[REDACTED]", key
assert safe["reason"] == "bad" and safe["attempts"] == 3
assert safe["email"].startswith("h:") and safe["ip"].startswith("h:")
blob = json.dumps(safe)
for secret in ("hunter2", "123456", "ya29.secret", "rk-live-xyz", "user@example.com", "203.0.113.9"):
    assert secret not in blob, "leaked: " + secret
print("1 maxfiy kalitlar va PII logdan chiqmaydi                     OK")


# 2 - log_event JSON yozadi, ichida parol/kod yo'q
with mock.patch.object(auditlog.logger, "info") as info:
    rec = auditlog.log_event("admin_login_failed", password="hunter2", totp="123456", reason="bad")
assert rec is not None
msg = info.call_args[0][0]
data = json.loads(msg)
assert data["event"] == "admin_login_failed"
assert data["password"] == "[REDACTED]" and data["totp"] == "[REDACTED]"
assert "ts" in data and data["reason"] == "bad"
assert "hunter2" not in msg and "123456" not in msg
print("2 log_event strukturali JSON, maxfiysiz                       OK")


# 3 - so'rov dan faqat method/path/IP olinadi, query/header yo'q
class Req:
    method = "POST"
    path = "/api/auth/verify-code/"
    META = {"REMOTE_ADDR": "198.51.100.7", "HTTP_X_FORWARDED_FOR": "198.51.100.7, 10.0.0.1"}


rec = auditlog.log_event("verify_code_failed", request=Req(), code="999999")
assert rec["path"] == "/api/auth/verify-code/" and rec["method"] == "POST"
assert rec["ip"].startswith("h:") and rec["proxy_ip"].startswith("h:")
assert rec["code"] == "[REDACTED]"
assert "198.51.100.7" not in json.dumps(rec)
print("3 so'rovdan faqat xavfsiz maydonlar olinadi                   OK")


# 4 - logger ishlamasa ham xizmat to'xtamaydi (fail-open, xavfsiz yo'nalish)
with mock.patch.object(auditlog.logger, "info", side_effect=RuntimeError("logger down")):
    assert auditlog.log_event("anything") is None
print("4 audit log xatosi ilovani to'xtatmaydi                       OK")


# 5 - barcha sezgir oqimlarga audit chaqiruvi kiritilgan
for rel, needle in (
    ("views.py", "auditlog.log_event"),
    ("admin_api.py", "auditlog.log_event"),
    ("tunnels_api.py", "auditlog.log_event"),
):
    text = open(os.path.join(BACKEND, "accounts", rel), encoding="utf-8").read()
    assert needle in text, rel
settings_text = open(os.path.join(BACKEND, "jprqbackend", "settings.py"), encoding="utf-8").read()
assert '"security.audit"' in settings_text and '"propagate": False' in settings_text
print("5 audit barcha sezgir nuqtalarda sozlangan                    OK")


# 6 - hash zanjiri: yozuvlar ketma-ket bog'lanadi va tekshiriladi
lines = []
auditlog._CHAIN["seq"] = 0
auditlog._CHAIN["prev"] = ""


def capture(msg):
    lines.append(msg)


with mock.patch.object(auditlog.logger, "info", side_effect=capture):
    r1 = auditlog.log_event("chain_first", reason="a")
    r2 = auditlog.log_event("chain_second", reason="b")
assert r1["seq"] + 1 == r2["seq"] and r2["prev"] == r1["chain"]
ok, count, err = auditlog.verify_chain(lines)
assert ok and count == 2 and not err, err
print("6 audit hash zanjiri yaratiladi va tekshiriladi               OK")


# 7 - tahrirlash yoki oxirni qisqartirish aniqlanadi
tampered = json.loads(lines[-1])
tampered["reason"] = "attacker"
broken = lines[:-1] + [json.dumps(tampered, ensure_ascii=False, separators=(",", ":"))]
assert auditlog.verify_chain(broken)[0] is False, "o'zgartirilgan yozuv aniqlanishi shart"
assert auditlog.verify_chain(lines, expected_count=3)[0] is False, "qisqartirilganlog aniqlanishi shart"
print("7 audit log tahriri/qisqartirilishi aniqlanadi                OK")


# 8 - kalit noodatiy bo'lsa ham, maxfiy ko'rinishdagi qiymat yashiriladi
odd = auditlog.redact({"note": "here: ya29.abcDEF123456789, ghp_" + "A" * 30})
assert odd["note"] == "[REDACTED]" and "ya29." not in json.dumps(odd)
print("8 noodatiy kalitdagi secret ham logdan chiqmaydi             OK")


# 9 - yozilmay qolgan voqea hisoblanadi (kuzatuv uchun)
before_drop = auditlog.audit_stats()["dropped"]
with mock.patch.object(auditlog.logger, "info", side_effect=RuntimeError("down")):
    assert auditlog.log_event("dropped_probe") is None
assert auditlog.audit_stats()["dropped"] == before_drop + 1
print("9 yozilmay qolgan voqealar soni kuzatiladi                    OK")


# 10 - deploy/verify-audit.py haqiqiy faylni tekshiradi va tahrirni ushlaydi
import subprocess  # noqa: E402
import tempfile  # noqa: E402

verify_script = os.path.join(os.path.dirname(BACKEND), "deploy", "verify-audit.py")
verify_env = dict(os.environ, AUDIT_CHAIN_SECRET="verify-test")
with mock.patch.dict(os.environ, {"AUDIT_CHAIN_SECRET": "verify-test"}):
    auditlog._CHAIN["seq"] = 0
    auditlog._CHAIN["prev"] = ""
    emitted = []
    with mock.patch.object(auditlog.logger, "info", side_effect=emitted.append):
        auditlog.log_event("verify_probe", reason="ok")
    fd, log_path = tempfile.mkstemp(suffix=".log")
    os.close(fd)
    try:
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write(emitted[-1] + "\n")
        good = subprocess.run([sys.executable, verify_script, log_path, "--expect", "1"],
                              env=verify_env, capture_output=True, text=True)
        assert good.returncode == 0, good.stdout + good.stderr
        bad = json.loads(emitted[-1])
        bad["reason"] = "tampered"
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(bad, ensure_ascii=False, separators=(",", ":")) + "\n")
        tampered = subprocess.run([sys.executable, verify_script, log_path],
                                  env=verify_env, capture_output=True, text=True)
        assert tampered.returncode == 1, tampered.stdout + tampered.stderr
    finally:
        os.unlink(log_path)
print("10 verify-audit.py zanjirni tasdiqlaydi va tahrirni ushlaydi  OK")

# 11 - critical hodisalar darhol ogohlantirish, oyna ichida deduplikatsiya
with mock.patch.dict(os.environ, {"AUDIT_ALERT_WINDOW": "300"}):
    auditlog._ALERT_STATE.clear()
    auditlog._ALERT_RING.clear()
    emitted = []
    with mock.patch.object(auditlog.logger, "info", side_effect=emitted.append):
        a1 = auditlog.log_event("admin_totp_replayed", request=Req(), secret="totp-secret-xyz")
        a2 = auditlog.log_event("admin_totp_replayed", request=Req())
        a3 = auditlog.log_event("admin_totp_replayed", request=Req())
    assert a1.get("alert") is True and a1["severity"] == "critical"
    assert not a2.get("alert") and not a3.get("alert")
    assert len(auditlog.recent_alerts()) == 1
    assert "totp-secret-xyz" not in json.dumps(auditlog.recent_alerts())
print("11 critical ogohlantirish va deduplikatsiya ishlaydi                OK")


# 12 - takroriy muvaffaqiyatsiz login chegaradan keyin ogohlantiradi
with mock.patch.dict(os.environ, {"AUDIT_ALERT_WINDOW": "300"}):
    auditlog._CHAIN["seq"] = 0
    auditlog._CHAIN["prev"] = ""
    auditlog._ALERT_STATE.clear()
    auditlog._ALERT_RING.clear()
    emitted = []
    with mock.patch.object(auditlog.logger, "info", side_effect=emitted.append):
        recs = [auditlog.log_event("admin_login_failed", request=Req(), fails=i) for i in (1, 2, 3, 4)]
    hits = [r for r in recs if r.get("alert")]
    assert len(hits) == 1 and hits[0]["severity"] == "medium" and hits[0]["alert_count"] == 3
    # Ogohlantirish maydonlari qo'shilgan bo'lsa ham hash zanjiri buzilmaydi.
    ok, count, err = auditlog.verify_chain(emitted)
    assert ok and count == 4 and not err, err
print("12 eskalatsiya va ogohlantirish bilan hash zanjiri butun            OK")


# 13 - admin endpoint faqat admin kaliti/sessiyasi bilan ochiladi
admin_text = open(os.path.join(BACKEND, "accounts", "admin_api.py"), encoding="utf-8").read()
urls_text = open(os.path.join(BACKEND, "accounts", "urls.py"), encoding="utf-8").read()
panel_text = open(os.path.join(BACKEND, "admin_panel", "index.html"), encoding="utf-8").read()
assert "@admin_endpoint(\"GET\")\ndef security_alerts(request):" in admin_text
assert "path(\"admin/security-alerts/\", admin_api.security_alerts" in urls_text
assert 'data-route="security"' in panel_text and 'api("/security-alerts/")' in panel_text
assert "auditlog.recent_alerts()" in admin_text
print("13 admin security-alerts endpointi va panel bog'langan              OK")

auditlog._ALERT_STATE.clear()
auditlog._ALERT_RING.clear()
print("ALL 13 AUDIT CHECKS PASSED")
