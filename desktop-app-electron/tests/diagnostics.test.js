// node desktop-app-electron/tests/diagnostics.test.js
// Diagnostika tekshiruvlari (main.js dagi HAQIQIY funksiyalar) — TCP, DNS, HTTPS, WebSocket.
const fs = require("fs"), path = require("path"), http = require("http"), net = require("net"), assert = require("assert");
const WebSocket = require("ws");
const { WebSocketServer } = WebSocket;

const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const start = src.indexOf("function diagTcp(");
const end = src.indexOf('handle("run-diagnostics"', start);
assert(start >= 0 && end > start, "diagnostics functions not found");
const fnSrc = src.slice(start, end);

const realDns = require("dns");
const fakeDns = {
  promises: {
    resolve4: async (host) => {
      if (host === "ok.test") return ["203.0.113.7"];
      throw Object.assign(new Error("queryA ENOTFOUND"), { code: "ENOTFOUND" });
    },
    resolveCname: async () => { throw Object.assign(new Error("queryCname ENODATA"), { code: "ENODATA" }); },
  },
};

const diag = new Function(
  "net", "dns", "fetch", "AbortSignal", "WebSocket",
  fnSrc + "\nreturn { diagTcp, diagDns, diagPublic, diagWs };"
)(net, fakeDns, fetch, AbortSignal, WebSocket);

(async () => {
  // 1. TCP: ochiq port
  const tcpServer = net.createServer((s) => s.end());
  await new Promise((r) => tcpServer.listen(0, "127.0.0.1", r));
  const openPort = tcpServer.address().port;
  const tcpOk = await diag.diagTcp("127.0.0.1", openPort);
  assert.strictEqual(tcpOk.ok, true);
  console.log("1 diagTcp: open port is detected                         OK");

  // 2. TCP: yopiq port
  const closed = await diag.diagTcp("127.0.0.1", 1);
  assert.strictEqual(closed.ok, false);
  assert(/Nothing is listening/.test(closed.error), closed.error);
  console.log("2 diagTcp: closed port gives a clear message             OK");
  tcpServer.close();

  // 3. DNS: topildi (stub) va topilmadi
  const dnsOk = await diag.diagDns("ok.test");
  assert.strictEqual(dnsOk.ok, true);
  assert(/203\.0\.113\.7/.test(dnsOk.detail), dnsOk.detail);
  const dnsFail = await diag.diagDns("missing.test");
  assert.strictEqual(dnsFail.ok, false);
  assert(/No A\/CNAME record/.test(dnsFail.detail), dnsFail.detail);
  console.log("3 diagDns: found and missing records handled             OK");

  // 4. HTTPS: mahalliy HTTP server (200) va yopiq port
  const web = http.createServer((req, res) => {
    if (req.url === "/boom") { res.writeHead(503, { "Content-Type": "text/plain" }); res.end("down"); return; }
    res.writeHead(200, { "Content-Type": "text/plain" }); res.end("ok");
  });
  await new Promise((r) => web.listen(0, "127.0.0.1", r));
  const webPort = web.address().port;
  const pubOk = await diag.diagPublic(`http://127.0.0.1:${webPort}/`, 5000);
  assert.strictEqual(pubOk.ok, true);
  assert.strictEqual(pubOk.status, 200);
  const pub503 = await diag.diagPublic(`http://127.0.0.1:${webPort}/boom`, 5000);
  assert.strictEqual(pub503.ok, false);
  assert.strictEqual(pub503.status, 503);
  const pubFail = await diag.diagPublic("http://127.0.0.1:1/", 3000);
  assert.strictEqual(pubFail.ok, false);
  console.log("4 diagPublic: 200, 503 and unreachable handled            OK");
  web.close();

  // 5. WebSocket: relay tirik / o'lik
  const wss = new WebSocketServer({ port: 0, host: "127.0.0.1" });
  await new Promise((r) => wss.on("listening", r));
  const wsPort = wss.address().port;
  const wsOk = await diag.diagWs(`ws://127.0.0.1:${wsPort}`, 5000);
  assert.strictEqual(wsOk.ok, true);
  await new Promise((r) => wss.close(r));
  const wsFail = await diag.diagWs(`ws://127.0.0.1:${wsPort}`, 4000);
  assert.strictEqual(wsFail.ok, false);
  console.log("5 diagWs: live relay and dead relay handled              OK");

  assert(realDns && realDns.promises, "real dns module present");
  console.log("ALL 5 DIAGNOSTICS CHECKS PASSED (real main.js functions)");
  process.exit(0);
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
