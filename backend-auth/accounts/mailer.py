"""Email yuborish qatlami.

Render Free SMTP portlarini (25/465/587) bloklaydi, shu sabab HTTPS API
provayderlari qo'llab-quvvatlanadi: Brevo, Resend, SendGrid. Hech biri
sozlanmagan bo'lsa, Django SMTP (lokal/paid muhit) ishlatiladi.

Muhim: `send_mail` nomi saqlanadi — testlar va admin kod `accounts.views`
hamda `accounts.admin_api` dagi `send_mail`ni patch qiladi.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings
from django.core.mail import send_mail as _django_send_mail

logger = logging.getLogger(__name__)

TIMEOUT = 12


def provider():
    """Qaysi transport ishlatilishini qaytaradi: brevo|resend|sendgrid|smtp|''."""
    name = (getattr(settings, "EMAIL_PROVIDER", "") or "").strip().lower()
    if name:
        return name
    if getattr(settings, "BREVO_API_KEY", ""):
        return "brevo"
    if getattr(settings, "RESEND_API_KEY", ""):
        return "resend"
    if getattr(settings, "SENDGRID_API_KEY", ""):
        return "sendgrid"
    if getattr(settings, "EMAIL_HOST_USER", ""):
        return "smtp"
    return ""


def configured():
    return bool(provider())


def _post_json(url, payload, headers):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")[:400]
        except Exception:
            pass
        raise RuntimeError(f"email API HTTP {exc.code}: {body}") from exc
    except Exception as exc:  # tarmoq/timeout
        raise RuntimeError(f"email API error: {exc}") from exc


def _send_api(prov, subject, message, recipient_list, html_message=None):
    recipients = [str(e) for e in recipient_list if e]

    if prov == "brevo":
        sender_email = getattr(settings, "BREVO_SENDER_EMAIL", "")
        if not sender_email:
            raise RuntimeError("BREVO_SENDER_EMAIL is not set")
        payload = {
            "sender": {
                "name": getattr(settings, "BREVO_SENDER_NAME", "ALTB"),
                "email": sender_email,
            },
            "to": [{"email": e} for e in recipients],
            "subject": subject,
            "textContent": message,
        }
        if html_message:
            payload["htmlContent"] = html_message
        status, _ = _post_json(
            "https://api.brevo.com/v3/smtp/email",
            payload,
            {"api-key": getattr(settings, "BREVO_API_KEY", "")},
        )
        return status

    if prov == "resend":
        sender = getattr(settings, "RESEND_FROM", "") or getattr(settings, "DEFAULT_FROM_EMAIL", "")
        if not sender:
            raise RuntimeError("RESEND_FROM is not set")
        payload = {"from": sender, "to": recipients, "subject": subject, "text": message}
        if html_message:
            payload["html"] = html_message
        status, _ = _post_json(
            "https://api.resend.com/emails",
            payload,
            {"Authorization": f"Bearer {getattr(settings, 'RESEND_API_KEY', '')}"},
        )
        return status

    if prov == "sendgrid":
        sender = getattr(settings, "SENDGRID_FROM", "") or getattr(settings, "DEFAULT_FROM_EMAIL", "")
        if not sender:
            raise RuntimeError("SENDGRID_FROM is not set")
        payload = {
            "personalizations": [{"to": [{"email": e} for e in recipients]}],
            "from": {"email": sender},
            "subject": subject,
            "content": [{"type": "text/plain", "value": message}],
        }
        status, _ = _post_json(
            "https://api.sendgrid.com/v3/mail/send",
            payload,
            {"Authorization": f"Bearer {getattr(settings, 'SENDGRID_API_KEY', '')}"},
        )
        return status

    raise RuntimeError(f"Unknown email provider: {prov}")


def send_mail(subject, message, from_email, recipient_list, fail_silently=False,
              html_message=None):
    """Django `send_mail` bilan bir xil imzo; transport env orqali tanlanadi."""
    prov = provider()
    if prov in ("brevo", "resend", "sendgrid"):
        try:
            return _send_api(prov, subject, message, recipient_list, html_message)
        except Exception:
            if fail_silently:
                logger.warning("email API failure (silent): %s", prov, exc_info=True)
                return 0
            raise
    kwargs = {"fail_silently": fail_silently}
    if html_message:
        kwargs["html_message"] = html_message
    return _django_send_mail(
        subject,
        message,
        from_email,
        recipient_list,
        **kwargs,
    )
