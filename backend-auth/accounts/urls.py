"""
ALTB — Auth va Litsenziya URLs
Asosiy urls.py'ga qo'sh:

    from django.urls import path, include
    urlpatterns = [
        ...
        path("api/", include("accounts.urls")),
    ]

Diqqat: agar avval path("api/auth/", include("accounts.urls")) deb
qo'shgan bo'lsangiz, endi shuni path("api/", include("accounts.urls"))
ga almashtiring — chunki quyida yo'llar o'zi "auth/" va "license/"
prefiksini o'z ichiga oladi.
"""

from django.urls import path
from . import views, admin_api, tunnels_api

urlpatterns = [
    path("tunnel/claim/", tunnels_api.claim, name="tunnel-claim"),
    path("tunnel/release/", tunnels_api.release, name="tunnel-release"),
    path("tunnel/mine/", tunnels_api.mine, name="tunnel-mine"),
    path("tunnel/delete/", tunnels_api.delete_address, name="tunnel-delete"),
    path("tunnel/blocklist/", tunnels_api.blocklist, name="tunnel-blocklist"),
    path("abuse/report/", tunnels_api.report_abuse, name="abuse-report"),
    path("admin/tunnels/", tunnels_api.admin_tunnels, name="admin-tunnels"),
    path("admin/tunnels.csv", tunnels_api.admin_tunnels_csv, name="admin-tunnels-csv"),
    path("admin/tunnels/action/", tunnels_api.admin_tunnel_action, name="admin-tunnel-action"),
    path("admin/abuse/", tunnels_api.admin_abuse, name="admin-abuse"),
    path("admin/abuse.csv", tunnels_api.admin_abuse_csv, name="admin-abuse-csv"),
    path("admin/abuse/resolve/", tunnels_api.admin_abuse_resolve, name="admin-abuse-resolve"),
    path("health/", views.health, name="health"),
    path("auth/send-code/", views.send_code, name="send-code"),
    path("auth/verify-code/", views.verify_code, name="verify-code"),
    path("auth/google/", views.google_auth, name="google-auth"),
    path("auth/github/", views.github_auth, name="github-auth"),
    path("license/activate/", views.activate_license, name="license-activate"),
    path("license/mine/", views.license_mine, name="license-mine"),
    path("license/deactivate/", views.license_deactivate, name="license-deactivate"),
    path("license/status/", views.license_status, name="license-status"),
    path("license/generate/", views.generate_license, name="license-generate"),
    path("admin/", admin_api.panel, name="admin-panel"),
    path("admin/login/", admin_api.login, name="admin-login"),
    path("admin/overview/", admin_api.overview, name="admin-overview"),
    path("admin/security-alerts/", admin_api.security_alerts, name="admin-security-alerts"),
    path("admin/users/", admin_api.users_list, name="admin-users"),
    path("admin/users.csv", admin_api.users_csv, name="admin-users-csv"),
    path("admin/users/extra/", admin_api.users_extra, name="admin-users-extra"),
    path("admin/licenses/", admin_api.licenses_list, name="admin-licenses"),
    path("admin/licenses.csv", admin_api.licenses_csv, name="admin-licenses-csv"),
    path("admin/licenses/grant/", admin_api.grant, name="admin-grant"),
    path("admin/licenses/extend/", admin_api.extend, name="admin-extend"),
    path("admin/licenses/revoke/", admin_api.revoke, name="admin-revoke"),
    path("admin/licenses/restore/", admin_api.restore, name="admin-restore"),
    path("admin/reminders/", admin_api.reminders, name="admin-reminders"),
    path("referral/status/", views.referral_status, name="referral-status"),
]
