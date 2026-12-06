import json, types
from unittest import mock
from stub_django import load_views
views = load_views()

class Lic:
    def __init__(s, key, dev): s.key, s.activated_device_id, s.saved = key, dev, None
    def save(s, update_fields=None): s.saved = update_fields
DB = {}
class NotFound(Exception): pass
class FakeLicense:
    DoesNotExist = NotFound
    class objects:
        @staticmethod
        def get(key):
            if key not in DB: raise NotFound()
            return DB[key]
def call(body):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return views.license_deactivate(types.SimpleNamespace(body=raw))

with mock.patch.object(views, "License", FakeLicense):
    assert call({"key": "nope", "device_id": "d1"}).status_code == 404
    print("1 unknown key -> 404                                       OK")

    DB["K-1"] = Lic("K-1", "device-A")
    r = call({"key": "k-1", "device_id": "device-B"})
    assert r.status_code == 403 and DB["K-1"].activated_device_id == "device-A"
    print("2 another device cannot release it (stays bound)           OK")

    r = call({"key": "k-1", "device_id": "device-A"})
    assert r.status_code == 200 and r.data == {"ok": True}
    assert DB["K-1"].activated_device_id is None and DB["K-1"].saved == ["activated_device_id"]
    print("3 the bound device releases it (key lowercased input ok)   OK")

    assert call({"key": "K-1", "device_id": "device-Z"}).status_code == 200
    print("4 already-unbound key -> idempotent 200                    OK")

    assert call(b"nope").status_code == 400
    print("5 malformed body -> 400                                    OK")
print("ALL 5 DEACTIVATE CHECKS PASSED (real views.py, Django + ORM stubbed)")
