"""Admin API sinovlari uchun ORM o'rnini bosuvchi minimal soxta. Shu to'plamdan tashqaridagi so'rovlar NotImplementedError beradi."""
import types
from datetime import datetime, timedelta, timezone as tz

NOW = datetime(2026, 10, 24, 12, 0, tzinfo=tz.utc)
D = lambda **k: timedelta(**k)
CLOCK = types.SimpleNamespace(now=lambda: NOW)

# ---- minimal ORM stand-in. Anything outside this subset raises, so the views cannot drift into untested queries
class QS(list):
    def all(self): return QS(self)
    def filter(self, **kw):
        out = QS()
        for o in self:
            ok = True
            for k, v in kw.items():
                field, _, op = k.partition("__"); cur = getattr(o, field)
                if op == "iexact": ok = ok and str(cur).lower() == str(v).lower()
                elif op == "": ok = ok and cur == v
                else: raise NotImplementedError(k)
            if ok: out.append(o)
        return out
    def order_by(self, f): return QS(sorted(self, key=lambda o: getattr(o, f.lstrip("-")), reverse=f.startswith("-")))
    def count(self): return len(self)
    def __getitem__(self, i): r = list.__getitem__(self, i); return QS(r) if isinstance(i, slice) else r
class Mgr:
    def __init__(self, rows, exc=None): self.rows, self.exc = rows, exc
    def all(self): return QS(self.rows)
    def filter(self, **kw): return QS(self.rows).filter(**kw)
    def count(self): return len(self.rows)
    def get(self, **kw):
        m = QS(self.rows).filter(**kw)
        if not m: raise self.exc()
        return m[0]
class Lic:
    n = 0
    def __init__(s, email, plan, days, note="", active=True, device=None, ago=0):
        Lic.n += 1; s.key = f"ALTB-T{Lic.n:03d}"; s.email, s.plan, s.is_active = email, plan, active
        s.expires_at, s.created_at = NOW + D(days=days), NOW - D(days=ago)
        s.activated_device_id, s.payment_note, s.saved = device, note, []
    def save(s, update_fields=None): s.saved.append(update_fields)
class FakeLicense:
    DoesNotExist = type("DoesNotExist", (Exception,), {}); DB = []
    @classmethod
    def create_license(cls, email, plan="pro", days=30, payment_note=""):
        l = Lic(email, plan, days, payment_note); cls.DB.append(l); return l
FakeLicense.objects = Mgr(FakeLicense.DB, FakeLicense.DoesNotExist)
USERS = []; FakeUserModel = types.SimpleNamespace(objects=Mgr(USERS))
REFS = [1, 2, 3, 4]; FakeReferred = types.SimpleNamespace(objects=Mgr(REFS))
U = lambda email, days_ago: types.SimpleNamespace(email=email, date_joined=NOW - D(days=days_ago))


def reset():
    FakeLicense.DB.clear(); USERS.clear()
