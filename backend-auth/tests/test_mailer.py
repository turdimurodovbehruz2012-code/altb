"""Email transport (Brevo/Resend/SendGrid HTTPS API + SMTP fallback) testlari."""
import json
import os
from unittest import mock

from stub_django import load_views, settings, mail_outbox

load_views()                      # accounts.mailer ni ham yuklaydi
from accounts import mailer       # noqa: E402


class Resp:
    def __init__(self, status=201, body=b'{"ok":true}'):
        self.status, self._body = status, body
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return self._body


sent = []


def fake_urlopen(req, timeout=None):
    sent.append({
        "url": req.full_url,
        "method": req.get_method(),
        "headers": dict(req.header_items()),
        "body": json.loads(req.data.decode("utf-8")),
    })
    if os.environ.get("MAILER_TEST_HTTP_ERROR"):
        import urllib.error
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {},
                                     __import__("io").BytesIO(b'{"message":"bad key"}'))
    return Resp()


def reset():
    sent.clear()
    mail_outbox.clear()
    for k in ("EMAIL_PROVIDER", "BREVO_API_KEY", "BREVO_SENDER_EMAIL", "BREVO_SENDER_NAME",
              "RESEND_API_KEY", "RESEND_FROM", "SENDGRID_API_KEY", "SENDGRID_FROM",
              "EMAIL_HOST_USER"):
        if hasattr(settings, k):
            setattr(settings, k, "")


def check(cond, msg):
    assert cond, msg
    print("OK:", msg)


reset()
check(mailer.provider() == "" and not mailer.configured(), "sozlanmagan -> provider bo'sh (fail-closed)")

settings.BREVO_API_KEY = "xkeysib-test"
settings.BREVO_SENDER_EMAIL = "altb@example.com"
check(mailer.provider() == "brevo" and mailer.configured(), "BREVO_API_KEY -> brevo avtomatik tanlanadi")

with mock.patch("urllib.request.urlopen", fake_urlopen):
    mailer.send_mail("Kod", "Kod: 123456", "ignored@x.uz", ["user@x.uz"])
    req = sent[-1]
    check(req["url"] == "https://api.brevo.com/v3/smtp/email" and req["method"] == "POST",
          "Brevo HTTPS endpoint va POST")
    check(req["body"]["sender"] == {"name": "ALTB", "email": "altb@example.com"},
          "Brevo sender nomi/emaili")
    check(req["body"]["to"] == [{"email": "user@x.uz"}], "Brevo qabul qiluvchi")
    check(req["body"]["subject"] == "Kod" and req["body"]["textContent"] == "Kod: 123456",
          "Brevo subject + matn")
    check(any(k.lower() == "api-key" and v == "xkeysib-test" for k, v in req["headers"].items()),
          "Brevo api-key header")

    settings.EMAIL_PROVIDER = "resend"
    settings.RESEND_API_KEY = "re_test"
    settings.RESEND_FROM = "ALTB <mail@example.com>"
    mailer.send_mail("S", "M", "x", ["a@x.uz"])
    req = sent[-1]
    check(req["url"] == "https://api.resend.com/emails" and req["body"]["from"] == "ALTB <mail@example.com>",
          "Resend endpoint + from")
    check(any(k.lower() == "authorization" and v == "Bearer re_test" for k, v in req["headers"].items()),
          "Resend Bearer token")

    settings.EMAIL_PROVIDER = "sendgrid"
    settings.SENDGRID_API_KEY = "SG.test"
    settings.SENDGRID_FROM = "mail@example.com"
    mailer.send_mail("S", "M", "x", ["a@x.uz"])
    req = sent[-1]
    check(req["url"] == "https://api.sendgrid.com/v3/mail/send"
          and req["body"]["personalizations"][0]["to"] == [{"email": "a@x.uz"}],
          "SendGrid endpoint + personalizations")

reset()
settings.EMAIL_PROVIDER = ""
settings.EMAIL_HOST_USER = "smtp@example.com"
check(mailer.provider() == "smtp", "EMAIL_HOST_USER -> smtp fallback")
with mock.patch("urllib.request.urlopen", fake_urlopen):
    mailer.send_mail("S", "M", "from@x.uz", ["a@x.uz"])
check(mail_outbox and mail_outbox[-1]["to"] == ["a@x.uz"] and not sent,
      "SMTP yo'li django send_mail'ga boradi (API chaqirilmaydi)")

reset()
settings.BREVO_API_KEY = "bad"
settings.BREVO_SENDER_EMAIL = "altb@example.com"
os.environ["MAILER_TEST_HTTP_ERROR"] = "1"
try:
    with mock.patch("urllib.request.urlopen", fake_urlopen):
        try:
            mailer.send_mail("S", "M", "x", ["a@x.uz"])
            raise AssertionError("xato ko'tarilishi kerak edi")
        except RuntimeError as exc:
            check("401" in str(exc) and "bad key" in str(exc), "HTTP xato -> RuntimeError (body bilan)")
        check(mailer.send_mail("S", "M", "x", ["a@x.uz"], fail_silently=True) == 0,
              "fail_silently=True -> xato yutiladi, 0 qaytadi")
finally:
    os.environ.pop("MAILER_TEST_HTTP_ERROR", None)

reset()
settings.EMAIL_PROVIDER = "brevo"
try:
    with mock.patch("urllib.request.urlopen", fake_urlopen):
        mailer.send_mail("S", "M", "x", ["a@x.uz"])
    raise AssertionError("sender yo'q bo'lsa xato kerak")
except RuntimeError as exc:
    check("BREVO_SENDER_EMAIL" in str(exc), "sender sozlanmasa aniq xato")

print("ALL 12 MAILER CHECKS PASSED")
