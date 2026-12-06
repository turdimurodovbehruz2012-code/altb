"""
Admin panelni soxta ma'lumot bilan lokal ko'rish (haqiqiy Django + vaqtinchalik SQLite).
  python backend-auth/tests/dev_admin_server.py   ->  http://localhost:8765/api/admin/   kalit: admin-key
"""
import os
import sys
import tempfile
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import django
from django.conf import settings

settings.configure(
    DEBUG=True, SECRET_KEY="dev", RELAY_API_KEY="relay-key", ADMIN_API_KEY="admin-key", ALTB_PUBLIC_DOMAIN="altb.dev",
    ALLOWED_HOSTS=["*"], ROOT_URLCONF=__name__,
    INSTALLED_APPS=["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "accounts"],
    MIDDLEWARE=["django.contrib.sessions.middleware.SessionMiddleware"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.path.join(tempfile.mkdtemp(), "dev.sqlite3")}},
    USE_TZ=True, DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
)
django.setup()
from django.urls import include, path  # noqa: E402
urlpatterns = [path("api/", include("accounts.urls"))]

from django.core.management import call_command  # noqa: E402
from django.utils import timezone  # noqa: E402
from accounts.models import AbuseReport, License, Subdomain, TunnelAccount  # noqa: E402

call_command("migrate", run_syncdb=True, verbosity=0)
now = timezone.now()
TunnelAccount.objects.create(email="dilnoza@mail.uz", trial_started_at=now - timedelta(days=2))
TunnelAccount.objects.create(email="sardor@gmail.com", trial_started_at=now - timedelta(days=9))
TunnelAccount.objects.create(email="spam@temp.io", trial_started_at=now - timedelta(days=1), is_banned=True, ban_reason="phishing")
License.create_license("behruz@altb.dev", plan="pro", days=25)
Subdomain.objects.create(name="dilnoza47", owner_email="dilnoza@mail.uz", is_online=True, requests_total=1284)
Subdomain.objects.create(name="sardor-api", owner_email="sardor@gmail.com", last_seen_at=now - timedelta(days=3), requests_total=77)
Subdomain.objects.create(name="behruz", owner_email="behruz@altb.dev", is_online=True, requests_total=9031)
Subdomain.objects.create(name="app.behruz.uz", kind="custom", owner_email="behruz@altb.dev", requests_total=12)
Subdomain.objects.create(name="free-gift-uz", owner_email="spam@temp.io", is_suspended=True, suspend_reason="Auto: 3+ abuse reports in 24h")
for i in range(3):
    AbuseReport.objects.create(url="https://free-gift-uz.altb.dev/humo", subdomain="free-gift-uz", reason="phishing",
                               details="Asks for card number and SMS code", ip_address=f"10.0.0.{i}")

if __name__ == "__main__":
    call_command("runserver", "0.0.0.0:8765", use_reloader=False)
