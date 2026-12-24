"""python tests/test_live_status.py — jonli xizmat holati proxy va sayt bog'lanishi."""
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fn = ROOT / "landing-page" / "api" / "status.js"
assert fn.exists(), "landing-page/api/status.js missing"

NODE_HARNESS = r"""
const assert = require("assert");
const path = process.argv[2];
const handler = require(path);

function makeRes() {
  return {
    code: 0, headers: {}, body: "",
    setHeader(k, v) { this.headers[k.toLowerCase()] = v; },
    status(code) { this.code = code; return this; },
    end(body) { this.body = body; },
  };
}

(async () => {
  const calls = [];
  let mode = "healthy";
  global.fetch = async (url) => {
    calls.push(url);
    if (mode === "down" && url.includes("relay")) throw new Error("ECONNREFUSED");
    if (mode === "badjson") return { ok: true, json: async () => { throw new Error("bad"); } };
    return {
      ok: true,
      json: async () => url.includes("relay")
        ? { ok: true, active_tunnels: 7, max_tunnels: 500, uptime_s: 123 }
        : { ok: true },
    };
  };

  // 1) Healthy: allowlisted URLs only, no secrets, cache headers
  let res = makeRes();
  await handler({ method: "GET" }, res);
  assert.strictEqual(res.code, 200);
  const d = JSON.parse(res.body);
  assert.strictEqual(d.backend, "operational");
  assert.strictEqual(d.relay, "operational");
  assert.strictEqual(d.active_tunnels, 7);
  assert.strictEqual(res.headers["cache-control"], "public, max-age=30, s-maxage=30");
  assert.deepStrictEqual(calls, [
    "https://altb-backend.onrender.com/api/health/",
    "https://altb-relay.onrender.com/_health?json=1",
  ]);
  console.log("1 status proxy allowlist + healthy payload OK");

  // 2) 30s cache: repeat call does not hit upstream
  const before = calls.length;
  res = makeRes();
  await handler({ method: "GET" }, res);
  assert.strictEqual(calls.length, before, "cached response must not re-probe");
  assert.strictEqual(JSON.parse(res.body).active_tunnels, 7);
  console.log("2 status proxy cache OK");

  // 3) Method guard
  res = makeRes();
  await handler({ method: "POST" }, res);
  assert.strictEqual(res.code, 405);
  console.log("3 status proxy method guard OK");

  // 4) Force cache expiry, relay down -> degraded (backend still up)
  const mod = require.cache[require.resolve(path)];
  // Wait-free: modify internal cache through fresh require after deleting cache entry.
  delete require.cache[require.resolve(path)];
  const handler2 = require(path);
  mode = "down";
  res = makeRes();
  await handler2({ method: "GET" }, res);
  const d2 = JSON.parse(res.body);
  assert.strictEqual(d2.backend, "operational");
  assert.strictEqual(d2.relay, "degraded");
  assert.strictEqual(d2.active_tunnels, null);
  console.log("4 status proxy degraded relay OK");

  // 5) Invalid JSON from upstream is treated as degraded, never crashes
  delete require.cache[require.resolve(path)];
  const handler3 = require(path);
  mode = "badjson";
  res = makeRes();
  await handler3({ method: "GET" }, res);
  assert.strictEqual(res.code, 200);
  assert.strictEqual(JSON.parse(res.body).relay, "degraded");
  console.log("5 status proxy malformed upstream OK");
})().catch((e) => { console.error(e); process.exit(1); });
"""

with tempfile.TemporaryDirectory() as td:
    script = Path(td) / "status_harness.js"
    script.write_text(NODE_HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(script), str(fn)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "5 status proxy malformed upstream OK" in r.stdout, r.stdout

site = (ROOT / "landing-page" / "index.html").read_text(encoding="utf-8")
for needle in [
    'id="statusPill"', 'id="statusDot"', 'id="statusLabel"', 'id="liveStatus"',
    'id="lsBackend"', 'id="lsRelay"', 'id="lsTunnels"',
    'fetch("/api/status"', "async function refreshServiceStatus()",
    "setInterval(refreshServiceStatus, 60000)",
]:
    assert needle in site, f"landing page missing {needle!r}"

d = json.loads((ROOT / "i18n" / "landing.json").read_text(encoding="utf-8"))["dict"]
for key in ["Live service status", "Backend", "Relay", "Active tunnels",
            "All systems go", "Service degraded", "Operational", "Degraded", "Active", "Unavailable"]:
    assert d.get(key, "").strip(), f"landing.json missing UZ translation for {key!r}"
print("6 landing status widget + UZ translations OK")
print("ALL LIVE STATUS CHECKS PASSED")
