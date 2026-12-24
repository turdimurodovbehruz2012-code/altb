// node altb-relay/tests/relay.test.js — relay'ni soxta backend va soxta ilova bilan sinaydi
const http = require("http");
const assert = require("assert");
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const WebSocket = require("ws");
const { createRelay } = require("../server");

const listen = (srv) => new Promise((r) => srv.listen(0, "127.0.0.1", () => r(srv.address().port)));
let passed = 0;
const ok = (cond, label) => { assert.ok(cond, label); passed++; console.log("  ok  " + label); };

const released = [];
const abuseReports = [];
const relayNonces = new Set();
let abuseStatus = 200;
let blocklist = [];
const backend = http.createServer((req, res) => {
  let body = "";
  req.on("data", (c) => (body += c));
  req.on("end", () => {
    const send = (s, d) => { res.writeHead(s, { "Content-Type": "application/json" }); res.end(JSON.stringify(d)); };
    if (req.url === "/api/abuse/report/") {
      abuseReports.push({ ...JSON.parse(body), ip: req.headers["x-forwarded-for"] });
      return abuseStatus === 200 ? send(200, { ok: true }) : send(abuseStatus, { error: "Too many reports from this network. Try again later." });
    }
    if (req.headers["x-relay-key"] !== "k") return send(403, { error: "Forbidden" });
    // Relay har bir backend chaqiruvini HMAC bilan imzolashi shart (replay/mitM himoyasi).
    const ts = req.headers["x-altb-timestamp"];
    const sig = req.headers["x-altb-signature"];
    const nonce = req.headers["x-altb-nonce"];
    assert.ok(ts && sig && nonce, "relay HMAC sarlavhalari mavjud (timestamp, nonce, signature)");
    assert.ok(Math.abs(Date.now() / 1000 - Number(ts)) <= 300, "HMAC vaqti yangi");
    assert.ok(!relayNonces.has(nonce), "har backend chaqiruvida yangi nonce (replay oldini olish)");
    relayNonces.add(nonce);
    const expected = crypto.createHmac("sha256", "k")
      .update(`${ts}.${nonce}.${req.method}.${req.url}.${body}`, "utf8").digest("hex");
    assert.strictEqual(sig, expected, "HMAC imzosi nonce/method/path/body bilan mos");
    if (req.url === "/api/tunnel/blocklist/") return send(200, { names: blocklist });
    if (req.url === "/api/tunnel/release/") { released.push(JSON.parse(body)); return send(200, { ok: true }); }
    const d = JSON.parse(body);
    if (d.token !== "good") return send(401, { error: "Please sign in", code: "invalid_token" });
    if (d.name === "ali") return send(409, { error: "taken", code: "taken", suggestions: ["ali-2", "ali-uz"] });
    return send(200, { ok: true, name: d.name || "sunny-fox-11", kind: "altb", plan: "free", email: "u@x.uz", trial_ends_at: "2026-12-12T00:00:00Z" });
  });
});

function connect(port, register, { echo = true } = {}) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(`ws://127.0.0.1:${port}/connect`);
    ws.on("open", () => ws.send(JSON.stringify({ type: "register", ...register })));
    ws.on("message", (raw) => {
      const msg = JSON.parse(raw);
      if (msg.type === "registered" || msg.type === "register-error") resolve({ ws, msg });
      if (msg.type === "http-request" && echo) {
        ws.send(JSON.stringify({ type: "http-response", requestId: msg.requestId, status: 200,
          headers: { "content-type": "text/plain", "transfer-encoding": "chunked" },
          body: Buffer.from(`hello ${msg.path} ${msg.headers["x-forwarded-proto"]}`).toString("base64") }));
      }
    });
    ws.on("error", reject);
  });
}

// Maxsus javob yuboradigan ilova (javob sarlavhalarini sinash uchun).
function connectRaw(port, register, responder) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(`ws://127.0.0.1:${port}/connect`);
    ws.on("open", () => ws.send(JSON.stringify({ type: "register", ...register })));
    ws.on("message", (raw) => {
      const msg = JSON.parse(raw);
      if (msg.type === "registered" || msg.type === "register-error") resolve({ ws, msg });
      if (msg.type === "http-request" && responder) {
        ws.send(JSON.stringify(responder(msg)));
      }
    });
    ws.on("error", reject);
  });
}

function get(port, host, path = "/") {
  return new Promise((resolve, reject) => {
    http.get({ host: "127.0.0.1", port, path, headers: { Host: host } }, (res) => {
      let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => resolve({ status: res.statusCode, headers: res.headers, body: b }));
    }).on("error", reject);
  });
}

function getWithHeaders(port, host, path, extra) {
  return new Promise((resolve, reject) => {
    http.get({ host: "127.0.0.1", port, path, headers: { Host: host, ...extra } }, (res) => {
      let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => resolve({ status: res.statusCode, headers: res.headers, body: b }));
    }).on("error", reject);
  });
}

function postForm(port, host, path, fields) {
  const body = new URLSearchParams(fields).toString();
  return new Promise((resolve, reject) => {
    const req = http.request({ host: "127.0.0.1", port, path, method: "POST",
      headers: { Host: host, "Content-Type": "application/x-www-form-urlencoded", "Content-Length": Buffer.byteLength(body) } }, (res) => {
      let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => resolve({ status: res.statusCode, headers: res.headers, body: b }));
    });
    req.on("error", reject);
    req.end(body);
  });
}

(async () => {
  const bport = await listen(backend);
  const relay = createRelay({ backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev", maxRequestsPerMinute: 5, blocklistIntervalMs: 999999 });
  const port = await listen(relay.server);

  let r = await connect(port, { subdomain: "behruz" });
  ok(r.msg.type === "register-error" && r.msg.code === "invalid_token", "tokensiz ulanish rad etiladi (login majburiy)");
  r.ws.close();

  r = await connect(port, { token: "good", subdomain: "ali" });
  ok(r.msg.code === "taken" && r.msg.suggestions.join() === "ali-2,ali-uz", "band nom -> takliflar ilovaga yetib boradi");
  r.ws.close();

  const a = await connect(port, { token: "good", subdomain: "behruz" });
  ok(a.msg.type === "registered" && a.msg.subdomain === "behruz" && a.msg.trialEndsAt, "ruxsat berilgan nom bog'lanadi, sinov muddati qaytadi");

  const dup = await connect(port, { token: "good", subdomain: "behruz" });
  ok(dup.msg.code === "in_use", "bir nom ikki oynada ochilmaydi");
  dup.ws.close();

  const res = await get(port, "behruz.altb.dev:443", "/api/x?y=1");
  ok(res.status === 200 && res.body === "hello /api/x?y=1 https", "so'rov ilovaga yetadi va javob qaytadi");
  ok(res.headers["x-altb-report-abuse"], "javobda shikoyat havolasi bor");
  ok(res.headers["x-altb-report-abuse"] === "https://behruz.altb.dev/__altb/abuse", "shikoyat havolasi aynan shu tunnel manzilini ko'rsatadi");
  ok(!res.headers["transfer-encoding"] && res.headers["content-length"] === String(res.body.length), "hop-by-hop sarlavhalar tozalanadi, content-length to'g'ri");
  ok(res.headers["x-robots-tag"] === "noindex, nofollow, noarchive", "tunnel javobi noindex (indeks qilmasin)");
  ok(res.headers["cache-control"] === "no-store" && res.headers["x-content-type-options"] === "nosniff", "tunnel javobida xavfsizlik sarlavhalari bor");

  const abuse = await get(port, "behruz.altb.dev", "/__altb/abuse");
  ok(abuse.status === 200 && /Report abuse/.test(abuse.body) && abuse.body.includes("behruz.altb.dev"), "har tunnel o'z shikoyat sahifasini beradi");
  ok(abuse.headers["content-security-policy"] && abuse.headers["x-robots-tag"] === "noindex, nofollow, noarchive" && abuse.headers["x-content-type-options"] === "nosniff", "shikoyat sahifasi CSP + noindex bilan beriladi");
  ok(!/hello \/__altb/.test(abuse.body), "shikoyat sahifasi ilovaga yuborilmaydi, relay o'zi beradi");

  const offlineAbuse = await get(port, "offline.altb.dev", "/__altb/abuse");
  ok(offlineAbuse.status === 200 && offlineAbuse.body.includes("offline.altb.dev"), "tunnel o'chiq bo'lsa ham shikoyat sahifasi ochiladi");

  const sent = await postForm(port, "behruz.altb.dev", "/__altb/abuse", { reason: "phishing", details: "fake login page", contact_email: "me@example.com" });
  ok(sent.status === 200 && /Thank you/.test(sent.body), "shikoyat backend'ga yuboriladi va minnatdorchilik ko'rsatiladi");
  ok(abuseReports.length === 1 && abuseReports[0].url === "https://behruz.altb.dev/" && abuseReports[0].reason === "phishing", "backend'ga tunnel manzili va sabab yetib boradi");
  ok(abuseReports[0].ip === "127.0.0.1", "tashrif buyuruvchi IP'si backend'ga uzatiladi");

  abuseStatus = 429;
  const flooded = await postForm(port, "behruz.altb.dev", "/__altb/abuse", { reason: "spam" });
  ok(flooded.status === 429 && /Too many reports/.test(flooded.body), "backend limiti sahifada tushunarli ko'rsatiladi");
  abuseStatus = 200;

  // Cloudflare Worker Host header'ni o'zgartira olmaydi, shuning uchun asl host X-Altb-Host da keladi.
  const viaEdge = await new Promise((resolve, reject) => {
    http.get({ host: "127.0.0.1", port, path: "/edge", headers: { Host: "altb-relay.onrender.com", "X-Altb-Host": "behruz.altb.dev" } }, (res) => {
      let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => resolve({ status: res.statusCode, body: b }));
    }).on("error", reject);
  });
  ok(viaEdge.status === 200 && viaEdge.body === "hello /edge https", "X-Altb-Host orqali wildcard edge routing ishlaydi");

  // Ijarachilararo yo'naltirish (cross-tenant): tunnel hostiga kelgan so'rovda
  // qo'shimcha X-Forwarded-Host boshqa tunnelga o'tishga yordam bermasligi shart.
  const spoof = await getWithHeaders(port, "behruz.altb.dev", "/spoof", { "X-Forwarded-Host": "other.altb.dev" });
  ok(spoof.status === 200 && spoof.body.includes("hello /spoof"), "spoofed X-Forwarded-Host boshqa tunnelga yo'naltira olmaydi");

  // Noto'g'ri/katta register maydonlari backend'ga umuman yuborilmaydi.
  const badReg = await connect(port, { token: "good", subdomain: "bad name!" });
  ok(badReg.msg.code === "invalid_input", "noto'g'ri nom belgilari rad etiladi");
  badReg.ws.close();
  const bigReg = await connect(port, { token: "x".repeat(5000), subdomain: "bigreg" });
  ok(bigReg.msg.code === "invalid_input", "juda katta token rad etiladi");
  bigReg.ws.close();

  // Javob sarlavhalari: har xil registrdagi hop-by-hop tozalanadi, relay sarlavhalari spoof qilinmaydi.
  const mixed = await connectRaw(port, { token: "good", subdomain: "mixedcase" }, (m) => ({
    type: "http-response", requestId: m.requestId, status: 200,
    headers: {
      "Content-Type": "text/plain", "Transfer-Encoding": "chunked",
      "Connection": "keep-alive", "X-Altb-Report-Abuse": "https://evil.example/",
      "X-Evil\r\nInjected": "1",
    },
    body: Buffer.from("mixed-ok").toString("base64"),
  }));
  ok(mixed.msg.type === "registered", "aralash javob sinovi uchun tunnel ochildi");
  const mixedRes = await get(port, "mixedcase.altb.dev", "/");
  ok(mixedRes.status === 200 && mixedRes.body === "mixed-ok", "tozalangan javob yetib boradi");
  ok(!mixedRes.headers["transfer-encoding"], "har xil registrdagi Transfer-Encoding o'chiriladi");
  ok(!/evil\.example/.test(JSON.stringify(mixedRes.headers)), "tunnel relay xavfsizlik sarlavhasini soxtalashtira olmaydi");
  mixed.ws.close();

  // Noto'g'ri javob obyekti xavfsiz 504 qaytaradi, server ishdan chiqmaydi.
  const invalid = await connectRaw(port, { token: "good", subdomain: "invalidresp" }, (m) => ({
    type: "http-response", requestId: m.requestId, status: "not-a-status", headers: {}, body: "!!!",
  }));
  ok(invalid.msg.type === "registered", "noto'g'ri javob sinovi uchun tunnel ochildi");
  const invalidRes = await get(port, "invalidresp.altb.dev", "/");
  ok(invalidRes.status === 504, "noto'g'ri javob obyekti -> 504 (server o'chmaydi)");
  invalid.ws.close();

  const pong = await new Promise((resolve, reject) => {
    const ws = new WebSocket(`ws://127.0.0.1:${port}/connect`);
    ws.on("open", () => ws.send(JSON.stringify({ type: "ping" })));
    ws.on("message", (raw) => { const m = JSON.parse(raw); if (m.type === "pong") { ws.close(); resolve(true); } });
    ws.on("error", reject);
    setTimeout(() => reject(new Error("pong timeout")), 3000);
  }).catch(() => false);
  ok(pong === true, "ping -> pong (bulutdagi relay uxlab qolmaydi)");

  ok((await get(port, "nobody.altb.dev")).status === 404, "noma'lum nom -> 404");
  ok((await get(port, "a.b.altb.dev")).status === 404, "ichki subdomen (a.b.altb.dev) -> 404");

  for (let i = 0; i < 4; i++) await get(port, "behruz.altb.dev");
  const limited = await get(port, "behruz.altb.dev");
  ok(limited.status === 429, "daqiqalik so'rov limiti -> 429");

  blocklist = ["behruz"];
  const closed = new Promise((resolve) => a.ws.on("close", (code) => resolve(code)));
  await relay.refreshBlocklist();
  ok((await closed) === 4003, "admin to'xtatgan nom darhol uziladi");
  ok((await get(port, "behruz.altb.dev")).status === 451, "to'xtatilgan nom -> 451");
  await new Promise((r) => setTimeout(r, 100));
  ok(released.some((x) => x.name === "behruz" && x.requests === 5), "uzilganda backend'ga release + so'rovlar soni yuboriladi");

  const misconf = createRelay({ backendApi: "", relayKey: "", allowAnon: false, blocklistIntervalMs: 999999 });
  const mport = await listen(misconf.server);
  r = await connect(mport, { token: "good", subdomain: "x1" });
  ok(r.msg.code === "relay_misconfigured", "backend sozlanmagan relay hech kimni kiritmaydi (fail-closed)");
  r.ws.close();

  // ORIGIN_SECRET: Cloudflare orqali kelgan so'rov o'tadi, to'g'ridan-to'g'ri origin'ga bypass rad etiladi.
  const guarded = createRelay({ backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev", originSecret: "s3cr3t", blocklistIntervalMs: 999999 });
  const gport = await listen(guarded.server);
  const noSecret = await get(gport, "nobody.altb.dev", "/");
  ok(noSecret.status === 403 && noSecret.headers["x-robots-tag"] === "noindex, nofollow", "origin secret bo'lmasa so'rov rad etiladi + noindex");
  const healthNoSecret = await get(gport, "nobody.altb.dev", "/_health");
  ok(healthNoSecret.status === 200 && healthNoSecret.body === "ok", "Render health check _health origin secretsiz ham o'tadi");
  const healthJson = await get(gport, "nobody.altb.dev", "/_health?json=1");
  const hj = JSON.parse(healthJson.body);
  ok(healthJson.status === 200 && String(healthJson.headers["content-type"]).includes("application/json")
    && hj.ok === true && hj.active_tunnels === 0 && hj.max_tunnels > 0 && hj.uptime_s >= 0,
    "health ?json=1 returns sanitized status metrics without origin secret");
  const withSecret = await new Promise((resolve, reject) => {
    http.get({ host: "127.0.0.1", port: gport, path: "/", headers: { Host: "nobody.altb.dev", "X-Altb-Origin": "s3cr3t" } }, (res) => {
      let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => resolve({ status: res.statusCode, body: b }));
    }).on("error", reject);
  });
  ok(withSecret.status === 404, "to'g'ri origin secret bilan so'rov relay'ga yetadi (keyin normal 404)");
  // App connects directly to onrender.com, Cloudflare cannot inject the header
  // there: /connect must still open when ORIGIN_SECRET is configured.
  const appWs = await new Promise((resolve) => {
    const ws = new WebSocket(`ws://127.0.0.1:${gport}/connect`);
    ws.on("open", () => { ws.close(); resolve("open"); });
    ws.on("error", () => resolve("error"));
    ws.on("unexpected-response", (_req, res) => resolve(res.statusCode));
  });
  ok(appWs === "open", "app /connect stays reachable without Cloudflare origin header");

  // No-Cloudflare local WAF: client-supplied CF/XFF headers must not bypass limits.
  const localGuard = createRelay({
    backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev",
    blocklistIntervalMs: 999999, trustProxy: false, trustCloudflare: false,
    maxIpRequestsPer10Min: 2, ipRiskBlockScore: 60,
  });
  const lport = await listen(localGuard.server);
  const s1 = await getWithHeaders(lport, "behruz.altb.dev", "/__altb/abuse", { "cf-connecting-ip": "1.1.1.1", "x-forwarded-for": "1.1.1.1" });
  const s2 = await getWithHeaders(lport, "behruz.altb.dev", "/__altb/abuse", { "cf-connecting-ip": "2.2.2.2", "x-forwarded-for": "2.2.2.2" });
  const s3 = await getWithHeaders(lport, "behruz.altb.dev", "/__altb/abuse", { "cf-connecting-ip": "3.3.3.3", "x-forwarded-for": "3.3.3.3" });
  ok(s1.status === 200 && s2.status === 200 && s3.status === 429, "spoofed CF/XFF headers cannot bypass local IP rate limit");

  const scanGuard = createRelay({
    backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev",
    blocklistIntervalMs: 999999, trustProxy: false, trustCloudflare: false, ipRiskBlockScore: 8,
  });
  const splort = await listen(scanGuard.server);
  const scan = await getWithHeaders(splort, "behruz.altb.dev", "/.env?x=1", {});
  ok(scan.status === 404 && scan.headers["x-robots-tag"] === "noindex, nofollow", "scanner path returns generic 404 with noindex");
  const scored = await getWithHeaders(splort, "behruz.altb.dev", "/", {});
  ok(scored.status === 429 && scored.headers["retry-after"] === "600", "risk score temporarily blocks abusive IP");

  // Bot UA va hujum patternlari: Cloudflare'siz ham aniqlanadi.
  const uaGuard = createRelay({
    backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev",
    blocklistIntervalMs: 999999, trustProxy: false, trustCloudflare: false,
  });
  const uplort = await listen(uaGuard.server);
  const badUa = await getWithHeaders(uplort, "behruz.altb.dev", "/", { "user-agent": "sqlmap/1.8" });
  ok(badUa.status === 429 && badUa.headers["retry-after"] === "600", "malicious scanner UA blocked immediately");
  const attack = await getWithHeaders(uplort, "behruz.altb.dev", "/?q=1%27%20OR%201%3D1", {});
  ok(attack.status === 404 && attack.headers["x-robots-tag"] === "noindex, nofollow", "SQLi-like query returns generic 404");
  ok(attack.headers["referrer-policy"] === "no-referrer" && attack.headers["x-frame-options"] === "DENY", "plain responses carry extra security headers");

  // Downloaded-app local attacks: browser cross-site WS, connection flood, domain enumeration.
  const localAttack = createRelay({
    backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev",
    blocklistIntervalMs: 999999, trustProxy: false, trustCloudflare: false,
    maxWsPerIp: 1, domainChecksPer10Min: 2,
    allowedWsOrigins: ["altb-project.vercel.app"],
  });
  const aport = await listen(localAttack.server);
  const wsResult = (headers) => new Promise((resolve) => {
    const ws = new WebSocket(`ws://127.0.0.1:${aport}/connect`, { headers });
    ws.on("open", () => { ws.close(); resolve("open"); });
    ws.on("error", () => resolve("error"));
    ws.on("unexpected-response", (_req, res) => resolve(res.statusCode));
  });
  ok(await wsResult({ Origin: "https://evil.example.com" }) === 403, "cross-site browser WS origin rejected");
  ok(await wsResult({ Origin: "null" }) === 403, "null origin (sandbox/data sahifa) ham rad etiladi");
  ok(await wsResult({ Origin: "https://altb-project.vercel.app" }) === "open", "allowed browser WS origin accepted");

  const dc1 = await getWithHeaders(aport, "behruz.altb.dev", "/_domain-check?domain=behruz.altb.dev", {});
  const dc2 = await getWithHeaders(aport, "behruz.altb.dev", "/_domain-check?domain=behruz.altb.dev", {});
  const dc3 = await getWithHeaders(aport, "behruz.altb.dev", "/_domain-check?domain=behruz.altb.dev", {});
  ok(dc1.status === 403 && dc2.status === 403 && dc3.status === 429, "domain-check enumeration limited per IP");

  const connGuard = createRelay({
    backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev",
    blocklistIntervalMs: 999999, trustProxy: false, trustCloudflare: false, maxWsPerIp: 1,
  });
  const cport = await listen(connGuard.server);
  const hold = new WebSocket(`ws://127.0.0.1:${cport}/connect`);
  await new Promise((resolve) => { hold.on("open", resolve); hold.on("error", resolve); });
  const second = await new Promise((resolve) => {
    const ws = new WebSocket(`ws://127.0.0.1:${cport}/connect`);
    ws.on("open", () => { ws.close(); resolve("open"); });
    ws.on("error", () => resolve("error"));
    ws.on("unexpected-response", (_req, res) => resolve(res.statusCode));
  });
  ok(second === 429, "per-IP WebSocket connection limit enforced");
  hold.close();

  // Request-smuggling / host-header himoyasi (real server.js funksiyasi).
  const src = fs.readFileSync(path.join(__dirname, "..", "server.js"), "utf8");
  const from = src.indexOf("// --- request-smuggling defenses ---");
  const to = src.indexOf("function createRelay(");
  assert.ok(from >= 0 && to > from, "smuggling helper topilmadi");
  const framing = new Function(src.slice(from, to) + "\nreturn hasAmbiguousFraming;")();
  const mk = (pairs) => ({ rawHeaders: pairs });
  ok(framing(mk(["host", "ali.altb.dev", "content-length", "12"])) === false, "normal framing accepted");
  ok(framing(mk(["content-length", "12", "content-length", "12"])) === true, "duplicate Content-Length rejected");
  ok(framing(mk(["content-length", "12", "transfer-encoding", "chunked"])) === true, "CL+TE smuggling rejected");
  ok(framing(mk(["host", "good.dev\r\nX-Evil: 1"])) === true, "CRLF in header rejected");
  ok(framing(mk(["host", "evil.com/path?x=1"])) === true, "malformed Host rejected");
  ok(framing(mk(["host", "a".repeat(254)])) === true, "oversized Host rejected");

  // Boshqa WS ijarachisi requestId'ni bilib qolsa ham javobni soxtalashtira olmaydi.
  const hijack = createRelay({
    backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev",
    blocklistIntervalMs: 999999, trustProxy: false, trustCloudflare: false,
  });
  const hport = await listen(hijack.server);
  let victimReqId = null;
  const victim = await connectRaw(hport, { token: "good", subdomain: "victim" }, (m) => {
    victimReqId = m.requestId;
    return null;
  });
  const attacker = await connect(hport, { token: "good", subdomain: "attacker" });
  // JSON "null" / array WS payload must not crash the relay (msg.type TypeError DoS).
  attacker.ws.send("null");
  attacker.ws.send("[]");
  attacker.ws.send("123");
  await new Promise((r) => setTimeout(r, 60));
  const victimGet = get(hport, "victim.altb.dev", "/hijack");
  for (let i = 0; i < 40 && !victimReqId; i++) await new Promise((r) => setTimeout(r, 20));
  assert.ok(victimReqId, "victim tunnel request arrived");
  attacker.ws.send(JSON.stringify({
    type: "http-response", requestId: victimReqId, status: 200,
    headers: { "content-type": "text/plain" },
    body: Buffer.from("attacker-fake").toString("base64"),
  }));
  await new Promise((r) => setTimeout(r, 120));
  victim.ws.send(JSON.stringify({
    type: "http-response", requestId: victimReqId, status: 200,
    headers: { "content-type": "text/plain" },
    body: Buffer.from("victim-ok").toString("base64"),
  }));
  const hijackRes = await victimGet;
  ok(hijackRes.status === 200 && hijackRes.body === "victim-ok", "cross-WS http-response spoofing rejected (bound to requesting WS)");
  victim.ws.close(); attacker.ws.close();

  // Ro'yxatdan o'tmay ochiq qolgan WS va umumiy tunnel sig'imi cheklangan.
  const limits = createRelay({
    backendApi: `http://127.0.0.1:${bport}/api`, relayKey: "k", publicDomain: "altb.dev",
    blocklistIntervalMs: 999999, trustProxy: false, trustCloudflare: false,
    registerTimeoutMs: 120, maxActiveTunnels: 1,
  });
  const xport = await listen(limits.server);
  const idleCode = await new Promise((resolve) => {
    const idle = new WebSocket(`ws://127.0.0.1:${xport}/connect`);
    idle.on("close", (code) => resolve(code));
    idle.on("error", () => resolve("error"));
  });
  ok(idleCode === 4008, "unregistered WS idle timeout enforced (4008)");
  const cap1 = await connect(xport, { token: "good", subdomain: "capone" });
  ok(cap1.msg.type === "registered", "first tunnel opens within capacity");
  const cap2 = await connect(xport, { token: "good", subdomain: "captwo" });
  ok(cap2.msg.code === "capacity", "global active tunnel capacity enforced");
  cap1.ws.close(); cap2.ws.close();

  relay.close(); misconf.close(); guarded.close(); localGuard.close(); scanGuard.close(); uaGuard.close(); localAttack.close(); connGuard.close(); hijack.close(); limits.close(); backend.close();
  console.log(`\n${passed} ta tekshiruv o'tdi`);
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
