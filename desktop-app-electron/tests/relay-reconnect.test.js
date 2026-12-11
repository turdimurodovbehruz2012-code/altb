// node desktop-app-electron/tests/relay-reconnect.test.js
// Relay uzilib qolsa (Render bepul uxlaydi) ilova o'zi qayta ulanishini sinaydi.
const fs = require("fs"), path = require("path"), assert = require("assert");
const WebSocket = require("ws");
const { WebSocketServer } = WebSocket;

const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const start = src.indexOf("function startRelayTunnel(");
const end = src.indexOf("// IPC xatoda faqat matn o'tadi", start);
assert(start >= 0 && end > start, "startRelayTunnel not found");
const fnSrc = src.slice(start, end);

const events = [];
const runningTunnels = new Map();
const mainWindow = { isDestroyed: () => false, webContents: { send: (ch, p) => events.push({ ch, p }) } };
const store = { get: (k, d) => (k === "accountToken" ? "test-token" : d) };
let relayPort = 0;
const relayUrl = () => `ws://127.0.0.1:${relayPort}`;
const relayDomainDefault = () => "altb.test";
const relayError = (msg) => new Error("ALTB_RELAY_ERROR::" + JSON.stringify(msg));

const startRelayTunnel = new Function(
  "WebSocket", "store", "runningTunnels", "mainWindow", "refreshTrayMenu", "http", "Buffer",
  "relayUrl", "relayDomainDefault", "relayError",
  fnSrc + "\nreturn startRelayTunnel;"
)(WebSocket, store, runningTunnels, mainWindow, () => {}, require("http"), Buffer,
  relayUrl, relayDomainDefault, relayError);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitFor(fn, ms) {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) { if (fn()) return true; await sleep(50); }
  return false;
}

(async () => {
  const sockets = [];
  let connections = 0;
  const wss = new WebSocketServer({ port: 0 });
  await new Promise((r) => wss.on("listening", r));
  relayPort = wss.address().port;

  wss.on("connection", (socket) => {
    connections += 1;
    sockets.push(socket);
    socket.on("message", (raw) => {
      let msg; try { msg = JSON.parse(raw.toString()); } catch (e) { return; }
      if (msg.type === "register") {
        if (msg.subdomain === "badname") {
          socket.send(JSON.stringify({ type: "register-error", code: "invalid_token", error: "Sign in again." }));
          return;
        }
        socket.send(JSON.stringify({ type: "registering" }));
        setTimeout(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: "registered", subdomain: msg.subdomain || "auto", domain: "altb.test", plan: "free" }));
          }
        }, 40);
      } else if (msg.type === "ping") {
        socket.send(JSON.stringify({ type: "pong" }));
      }
    });
  });

  const result = await startRelayTunnel(9999, "t-reconnect", "reconnect-test", "", "altb.test");
  assert.strictEqual(result.url, "https://reconnect-test.altb.test");
  assert.strictEqual(runningTunnels.size, 1);
  assert.strictEqual(connections, 1);
  console.log("1 initial registration + public URL                       OK");

  sockets[0].terminate(); // tarmoq uzildi
  assert(await waitFor(() => events.some((e) => e.ch === "relay-reconnecting"), 5000), "no relay-reconnecting event");
  assert(await waitFor(() => events.some((e) => e.ch === "relay-reconnected"), 8000), "no relay-reconnected event");
  assert.strictEqual(connections, 2);
  assert.strictEqual(runningTunnels.get("t-reconnect").url, "https://reconnect-test.altb.test");
  console.log("2 dropped socket -> automatic reconnect + event          OK");

  runningTunnels.get("t-reconnect").proc.kill();
  const afterStop = connections;
  await sleep(1800);
  assert.strictEqual(connections, afterStop, "reconnected after user stopped the tunnel");
  console.log("3 stopped tunnel does not reconnect                      OK");

  let badError = null;
  try { await startRelayTunnel(9998, "t-bad", "badname", "", "altb.test"); }
  catch (e) { badError = e; }
  assert(badError && /invalid_token/.test(badError.message), "fatal register-error must reject");
  assert(!runningTunnels.has("t-bad"));
  const afterBad = connections;
  await sleep(1800);
  assert.strictEqual(connections, afterBad, "retried a fatal register-error");
  console.log("4 fatal register-error stops retrying                    OK");

  for (const s of sockets) { try { s.terminate(); } catch (e) {} }
  wss.close();
  console.log("ALL 4 RELAY RECONNECT CHECKS PASSED (real main.js function)");
  process.exit(0);
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
