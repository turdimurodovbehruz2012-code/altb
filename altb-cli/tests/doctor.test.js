// altb-cli/tests/doctor.test.js — `altb doctor` health URL allowlist, probe va TCP tekshiruvi
const fs = require("fs"), path = require("path"), assert = require("assert"), net = require("net");
const { spawnSync } = require("child_process");
const src = fs.readFileSync(path.join(__dirname, "..", "bin", "altb.js"), "utf8");

const from = src.indexOf("// --- DOCTOR HELPERS ---");
const to = src.indexOf("// --- END DOCTOR HELPERS ---");
assert(from >= 0 && to > from, "doctor helper block not found");
const h = new Function("net", src.slice(from, to) +
  "\nreturn { doctorHealthUrl, doctorProbe, doctorTcp };")(net);

(async () => {
  // 1) Default health URLs
  assert.strictEqual(h.doctorHealthUrl("backend", "wss://altb-relay.onrender.com/connect", ""),
    "https://altb-backend.onrender.com/api/health/");
  assert.strictEqual(h.doctorHealthUrl("relay", "wss://altb-relay.onrender.com/connect"),
    "https://altb-relay.onrender.com/_health");

  // 2) Allowlisted env overrides (local dev + /api suffix)
  assert.strictEqual(h.doctorHealthUrl("backend", "", "http://localhost:8000/api"),
    "http://localhost:8000/api/health/");
  assert.strictEqual(h.doctorHealthUrl("relay", "ws://127.0.0.1:8000/connect"),
    "http://127.0.0.1:8000/_health");
  // 3) SSRF: unknown hosts ignored, fall back to defaults
  assert.strictEqual(h.doctorHealthUrl("backend", "", "https://evil.example.com/api"),
    "https://altb-backend.onrender.com/api/health/");
  assert.strictEqual(h.doctorHealthUrl("relay", "wss://evil.example.com/connect"),
    "https://altb-relay.onrender.com/_health");
  assert.strictEqual(h.doctorHealthUrl("relay", "not-a-url"),
    "https://altb-relay.onrender.com/_health");
  console.log("1 doctor health URL allowlist OK");

  // 4) Probe: 200 OK, 500 FAIL, network error FAIL, redirect refused
  const fake = async (url) => {
    if (url.includes("ok")) return { ok: true, status: 200 };
    if (url.includes("redir")) throw new Error("unexpected redirect");
    if (url.includes("down")) throw new Error("ECONNREFUSED");
    return { ok: false, status: 503 };
  };
  assert.deepStrictEqual(await h.doctorProbe("https://ok", 100, fake), { ok: true, status: 200 });
  assert.deepStrictEqual(await h.doctorProbe("https://bad", 100, fake), { ok: false, status: 503 });
  assert.strictEqual((await h.doctorProbe("https://down", 100, fake)).ok, false);
  assert.strictEqual((await h.doctorProbe("https://redir", 100, fake)).ok, false);
  console.log("2 doctor HTTP probe OK");

  // 5) Real local TCP check: open listener -> true, closed port -> false
  const server = net.createServer();
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const port = server.address().port;
  assert.strictEqual(await h.doctorTcp(port, 1000), true, "listening port detected");
  await new Promise((r) => server.close(r));
  assert.strictEqual(await h.doctorTcp(port, 300), false, "closed port reported offline");
  console.log("3 doctor local TCP probe OK");

  // 6) Dispatch va config permission check mavjud
  assert(/command === "doctor"/.test(src));
  assert(/\(st\.mode & 0o077\) !== 0/.test(src), "POSIX config permission warning present");
  console.log("4 doctor CLI dispatch + config permission check OK");

  // 7) `altb status --json` — mashina o'qiy oladigan, xom token chiqarmaydi
  const cli = path.join(__dirname, "..", "bin", "altb.js");
  const st = spawnSync(process.execPath, [cli, "status", "--json"], { encoding: "utf8" });
  assert.strictEqual(st.status, 0, st.stderr);
  const status = JSON.parse(st.stdout.trim());
  assert.strictEqual(status.version, "1.1.0");
  assert.strictEqual(typeof status.config, "string");
  assert.strictEqual(typeof status.token_set, "boolean");
  assert(!("token" in status), "raw token must never appear in JSON output");
  assert(status.token_masked === null || status.token_masked.includes("..."));
  console.log("5 status --json contract OK");

  // 8) `runDoctor(..., true)` — JSON yagona satr, ok/checks va xom token yo'q
  const dfrom = src.indexOf("async function runDoctor(");
  const dto = src.indexOf("function printHelp()", dfrom);
  assert(dfrom >= 0 && dto > dfrom, "runDoctor block not found");
  const lines = [];
  const fakeConsole = { log: (s) => lines.push(String(s)) };
  const secret = "super-secret-token-123456";
  const fakeDeps = {
    VERSION: "1.1.0",
    DEFAULT_RELAY_URL: "wss://altb-relay.onrender.com/connect",
    getToken: () => secret,
    maskToken: () => "sup...3456",
    configPath: () => "/home/u/.altb-cli/config.json",
    fs: { statSync: () => ({ mode: 0o100600 }) },
    process: { platform: "linux", env: {} },
    isValidPort: (p) => /^\d+$/.test(p) && Number(p) > 0 && Number(p) <= 65535,
    doctorHealthUrl: (kind) => "https://" + kind + ".example.test/health",
    doctorProbe: async () => ({ ok: true, status: 200 }),
    doctorTcp: async () => true,
    console: fakeConsole,
  };
  const fn = new Function(...Object.keys(fakeDeps),
    src.slice(dfrom, dto) + "\nreturn runDoctor;")(...Object.values(fakeDeps));
  const code = await fn("8000", true);
  assert.strictEqual(code, 0);
  assert.strictEqual(lines.length, 1, "JSON mode must print exactly one line");
  const doc = JSON.parse(lines[0]);
  assert.strictEqual(doc.ok, true);
  assert.strictEqual(doc.checks.length, 3);
  assert.deepStrictEqual(doc.checks.map((c) => c.name), ["backend", "relay", "local"]);
  assert(!lines[0].includes(secret), "raw token leaked into doctor --json");
  console.log("6 doctor --json contract OK");

  console.log("ALL DOCTOR CHECKS PASSED");
})().catch((e) => { console.error(e); process.exit(1); });
