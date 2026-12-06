// node desktop-app-electron/tests/http.test.js   — main.js dagi HAQIQIY funksiyalarni sinaydi
const fs = require("fs"), path = require("path"), http = require("http"), https = require("https"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const grab = (sig) => { const s = src.indexOf(sig); assert(s >= 0, sig + " not found"); return src.slice(s, src.indexOf("\n}\n", s) + 3); };
const { apiBase, httpPostJson } = new Function("http", "https", "URL", "Buffer", "process", "store",
  src.match(/const DEFAULT_API_BASE = [^;]+;/)[0] + "\nlet remoteApiBase = null;\n" + grab("function apiBase()") + "\n" + grab("function httpPostJson(") + "\nreturn { apiBase, httpPostJson };"
)(http, https, URL, Buffer, process, { get: () => undefined });

(async () => {
  const server = http.createServer((req, res) => {
    let raw = ""; req.on("data", (d) => (raw += d)); req.on("end", () => {
      if (req.url === "/ok")      { res.writeHead(200, { "Content-Type": "application/json" }); res.end(JSON.stringify({ echo: JSON.parse(raw) })); }
      else if (req.url === "/bad"){ res.writeHead(400, { "Content-Type": "application/json" }); res.end(JSON.stringify({ error: "nope" })); }
      else if (req.url === "/503"){ res.writeHead(503, { "Content-Type": "text/html" }); res.end("<html>Service waking up</html>"); }
      else if (req.url === "/html200") { res.writeHead(200); res.end("<html>x</html>"); }
      /* "/hang": never answers */
    });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;

  let r = await httpPostJson(base + "/ok", { a: 1 });
  assert.deepStrictEqual(r, { status: 200, body: { echo: { a: 1 } } });
  console.log("1 normal JSON response                                  OK");

  r = await httpPostJson(base + "/bad", {});
  assert.strictEqual(r.status, 400); assert.strictEqual(r.body.error, "nope");
  console.log("2 4xx JSON is returned to the caller (not thrown)       OK");

  await assert.rejects(httpPostJson(base + "/503", {}), /HTTP 503.*Try again/);
  console.log("3 cold-start HTML 503 -> clear 'starting up' message    OK");

  await assert.rejects(httpPostJson(base + "/html200", {}), /Invalid server response/);
  console.log("4 non-JSON 200 -> 'Invalid server response'             OK");

  const t0 = Date.now();
  await assert.rejects(httpPostJson(base + "/hang", {}, 300), /took too long/);
  assert(Date.now() - t0 < 2000);
  console.log("5 silent server -> times out instead of hanging forever OK");

  const keep = process.env.ALTB_API_BASE; delete process.env.ALTB_API_BASE;
  const declaredDefault = src.match(/const DEFAULT_API_BASE = "([^"]+)";/);
  assert(declaredDefault, "DEFAULT_API_BASE not found");
  assert.strictEqual(apiBase(), declaredDefault[1]);
  process.env.ALTB_API_BASE = "https://x.onrender.com/api///";
  assert.strictEqual(apiBase(), "https://x.onrender.com/api");
  if (keep === undefined) delete process.env.ALTB_API_BASE; else process.env.ALTB_API_BASE = keep;
  console.log("6 apiBase(): default + env override + slash trimming    OK");

  server.close(); console.log("ALL 6 HTTP CHECKS PASSED (real main.js functions)");
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
