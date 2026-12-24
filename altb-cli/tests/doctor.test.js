// altb-cli/tests/doctor.test.js — `altb doctor` health URL allowlist, probe va TCP tekshiruvi
const fs = require("fs"), path = require("path"), assert = require("assert"), net = require("net");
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

  console.log("ALL DOCTOR CHECKS PASSED");
})().catch((e) => { console.error(e); process.exit(1); });
