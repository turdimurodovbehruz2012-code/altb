"""
Django o'rnatilmagan muhitda views.py MANTIQINI ishga tushirish uchun yengil
soxta (stub). Haqiqiy views.py yuklanadi; faqat Django va baza soxta.
Diqqat: bu haqiqiy Django/DB sinovining o'rnini bosmaydi.
"""
import importlib, importlib.abc, importlib.machinery, os, sys, types
from unittest import mock

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class JsonResponse:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status
        self.headers = self.h = {}
    def __setitem__(self, k, v): self.headers[k] = v
    def has_header(self, name): return name in self.headers

class HttpResponse:
    def __init__(self, content=b"", content_type=None, status=200):
        self.content, self.status_code, self.headers = content, status, {"Content-Type": content_type}
    def __setitem__(self, k, v): self.headers[k] = v

class FakeTimezone:
    @staticmethod
    def now():
        import datetime as _d; return _d.datetime.now(_d.timezone.utc)

mail_outbox = []
def send_mail(subject, message, from_email, recipient_list, fail_silently=False):
    mail_outbox.append({"subject": subject, "message": message, "to": list(recipient_list)})

class FakeSettings:
    DEFAULT_FROM_EMAIL = "x@y.z"
    SECRET_KEY = "unit-test-secret-key"
settings = FakeSettings()

class FakeUser:
    db = {}
    class objects:
        @staticmethod
        def get_or_create(email, defaults):
            if email in FakeUser.db: return FakeUser.db[email], False
            u = types.SimpleNamespace(email=email, **defaults); FakeUser.db[email] = u
            return u, True
logins = []

class Referral:
    store = {}
    @classmethod
    def get_or_create_for_email(cls, email):
        if email not in cls.store:
            cls.store[email] = types.SimpleNamespace(code="C%d" % len(cls.store), owner_email=email)
        return cls.store[email]

class _FakeMod(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"): raise AttributeError(n)
        return mock.MagicMock()

_FAKES = {
    "django.http": dict(JsonResponse=JsonResponse, HttpResponse=HttpResponse),
    "django.utils": dict(timezone=FakeTimezone),
    "django.core.mail": dict(send_mail=send_mail),
    "django.conf": dict(settings=settings),
    "django.views.decorators.csrf": dict(csrf_exempt=lambda f: f),
    "django.views.decorators.http": dict(require_POST=lambda f: f),
    "django.contrib.auth": dict(get_user_model=lambda: FakeUser, login=lambda r, u: logins.append(u)),
}

class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path, target=None):
        if name == "django" or name.startswith("django."):
            return importlib.machinery.ModuleSpec(name, self, is_package=True)
    def create_module(self, spec):
        m = _FakeMod(spec.name); m.__path__ = []
        for k, v in _FAKES.get(spec.name, {}).items(): setattr(m, k, v)
        return m
    def exec_module(self, module): pass

def load_views():
    if "accounts.views" in sys.modules: return sys.modules["accounts.views"]
    sys.meta_path.insert(0, _Finder())
    pkg = types.ModuleType("accounts"); pkg.__path__ = [os.path.join(BACKEND, "accounts")]
    sys.modules["accounts"] = pkg
    models = types.ModuleType("accounts.models")
    for n in ("EmailVerificationCode", "License", "ReferredUser", "Subdomain", "TunnelAccount"): setattr(models, n, mock.MagicMock())
    models.Referral = Referral
    models.PLAN_NAME_LIMITS = {"free": 7, "pro": 5, "team": 20}
    models.MAX_BONUS_NAMES = 7
    sys.modules["accounts.models"] = models
    return importlib.import_module("accounts.views")
