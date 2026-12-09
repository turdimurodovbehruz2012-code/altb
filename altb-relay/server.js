/**
 * ALTB Relay Server — ngrok/jprq.io kabi markaziy tunnel serveri.
 * ---------------------------------------------------------------
 * Siz bitta domenga egasiz (masalan altb.dev). *.altb.dev shu serverga
 * yo'naltiriladi, har bir ALTB ilova shu serverga WebSocket orqali ulanadi.
 *
 * Oqim:
 *   1. Ilova ulanadi va { type:"register", token, subdomain?, customDomain? } yuboradi
 *   2. Relay backend'dan so'raydi (POST /api/tunnel/claim/, X-Relay-Key):
 *        - foydalanuvchi tizimga kirganmi (imzolangan token)
 *        - bloklanmaganmi, 7 kunlik bepul muddat tugamaganmi (yoki Pro)
 *        - nom bo'shmi; band bo'lsa o'xshash bo'sh nomlar qaytadi
 *   3. Ruxsat bo'lsa nom shu WebSocket'ga bog'lanadi
 *   4. https://nom.altb.dev ga kelgan so'rov WebSocket orqali ilovaga, javob esa qaytib boradi
 *
 * Suiiste'molga qarshi: login majburiy, har tunnelga daqiqalik so'rov limiti,
 * har javobda shikoyat havolasi (X-ALTB-Report-Abuse), backend to'xtatgan/bloklagan
 * nomlar har 60 soniyada tekshirilib darhol uziladi.
 *
 * CHEKLOV: streaming emas — katta fayl, SSE, ichki WebSocket uchun mos emas.
 */

const http = require("http");
const crypto = require("crypto");
const { WebSocketServer } = require("ws");

const REQUEST_TIMEOUT_MS = 25000;
const MAX_BODY_BYTES = 10 * 1024 * 1024;
const BACKEND_TIMEOUT_MS = 75000;                 // bepul Render backend uyg'onishi ~60 s
const HOP_BY_HOP = ["connection", "keep-alive", "transfer-encoding", "upgrade", "proxy-connection", "te", "trailer", "content-length"];

// Render Blueprint `fromService.property: host` faqat hostname beradi (sxema yo'q).
// Shu sababli https:// va /api ni o'zimiz qo'shamiz.
function normalizeBackendUrl(raw) {
  let v = String(raw || "").trim().replace(/\/+$/, "");
  if (!v) return "";
  if (!/^https?:\/\//i.test(v)) v = "https://" + v;
  if (!/\/api$/i.test(v)) v += "/api";
  return v;
}

function createRelay(opts = {}) {
  const baseDomain = (opts.publicDomain || process.env.PUBLIC_DOMAIN || "altb.bbroot.com").toLowerCase();
  const extraDomains = String(opts.publicDomains || process.env.PUBLIC_DOMAINS || "")
    .split(",").map((d) => d.trim().toLowerCase()).filter(Boolean);
  const publicDomains = [baseDomain, ...extraDomains.filter((d) => d !== baseDomain)];
  const cfg = {
    publicDomain: baseDomain,
    publicDomains,
    backendApi: normalizeBackendUrl(opts.backendApi || process.env.BACKEND_API),
    relayKey: opts.relayKey || process.env.RELAY_API_KEY || "",
    abuseUrl: opts.abuseUrl || process.env.ABUSE_URL || "https://jprq-frontend.vercel.app/abuse.html",
    allowAnon: opts.allowAnon ?? process.env.ALLOW_ANON === "1",       // FAQAT lokal sinov uchun
    maxRequestsPerMinute: opts.maxRequestsPerMinute || Number(process.env.MAX_REQ_PER_MIN || 600),
    blocklistIntervalMs: opts.blocklistIntervalMs || 60000,
  };

  const connections = new Map();     // nom -> { ws, connectedAt, email, requests, windowStart, windowCount }
  const pendingRequests = new Map(); // requestId -> { resolve, reject, timeout }
  let blocked = new Set();

  async function backend(path, { method = "GET", body } = {}) {
    const res = await fetch(cfg.backendApi + path, {
      method,
      headers: { "X-Relay-Key": cfg.relayKey, ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    });
    let data = null;
    try { data = await res.json(); } catch (e) { /* HTML 503 va h.k. */ }
    return { status: res.status, data };
  }

  async function claim(msg, ip) {
    if (!cfg.backendApi || !cfg.relayKey) {
      if (!cfg.allowAnon) return { error: "This relay isn't connected to the ALTB backend yet.", code: "relay_misconfigured" };
      const name = (msg.customDomain || msg.subdomain || "").trim().toLowerCase() || "dev-" + crypto.randomBytes(3).toString("hex");
      return { ok: true, name, kind: msg.customDomain ? "custom" : "altb", email: "anonymous", plan: "dev" };
    }
    if (!msg.token) return { error: "Sign in to ALTB to get a free ALTB address.", code: "invalid_token" };
    try {
      const { status, data } = await backend("/tunnel/claim/", {
        method: "POST",
        body: { token: msg.token, name: msg.subdomain || "", custom_domain: msg.customDomain || "", domain: msg.domain || "", ip },
      });
      if (status === 200 && data && data.ok) return data;
      if (data && data.code) return data;
      return { error: `ALTB backend error (${status}). Try again in a minute.`, code: "backend_error" };
    } catch (e) {
      return { error: "ALTB backend didn't respond. It may be waking up — try again in a minute.", code: "backend_unreachable" };
    }
  }

  function release(name, entry) {
    if (!cfg.backendApi || !cfg.relayKey) return;
    backend("/tunnel/release/", { method: "POST", body: { name, requests: entry.requests } }).catch(() => {});
  }

  async function refreshBlocklist() {
    if (!cfg.backendApi || !cfg.relayKey) return;
    try {
      const { status, data } = await backend("/tunnel/blocklist/");
      if (status !== 200 || !data || !Array.isArray(data.names)) return;
      blocked = new Set(data.names.map((n) => String(n).toLowerCase()));
      for (const [name, entry] of connections) {
        if (blocked.has(name)) {
          try { entry.ws.send(JSON.stringify({ type: "suspended", error: "This address was suspended for violating the ALTB acceptable use policy." })); } catch (e) {}
          entry.ws.close(4003, "suspended");
        }
      }
    } catch (e) { /* keyingi safar */ }
  }

  function keyFromHost(hostHeader) {
    const host = String(hostHeader || "").toLowerCase().replace(/:\d+$/, "");
    for (const pd of cfg.publicDomains) {
      const suffix = "." + pd;
      if (host.endsWith(suffix)) {
        const label = host.slice(0, -suffix.length);
        return label.includes(".") ? null : label;
      }
    }
    return host || null;
  }

  function readBody(req) {
    return new Promise((resolve, reject) => {
      const chunks = [];
      let size = 0;
      req.on("data", (chunk) => {
        size += chunk.length;
        if (size > MAX_BODY_BYTES) { reject(new Error("too large")); req.destroy(); return; }
        chunks.push(chunk);
      });
      req.on("end", () => resolve(Buffer.concat(chunks)));
      req.on("error", reject);
    });
  }

  function clientIp(req) {
    const cf = String(req.headers["cf-connecting-ip"] || "").trim();
    if (cf) return cf;
    // X-Forwarded-For zanjirining OXIRGI qiymati — proxy qo'shgan, ishonchli.
    const parts = String(req.headers["x-forwarded-for"] || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    return parts.length ? parts[parts.length - 1] : req.socket.remoteAddress || "";
  }

  function plain(res, status, text) {
    res.writeHead(status, { "Content-Type": "text/plain; charset=utf-8", "X-ALTB-Report-Abuse": cfg.abuseUrl });
    res.end(text);
  }

  const server = http.createServer(async (req, res) => {
    if (req.url === "/_health") return plain(res, 200, "ok");

    // Caddy on-demand TLS shu yerdan so'raydi: "domain=X uchun sertifikat beraymi?"
    if (req.url.startsWith("/_domain-check")) {
      const domain = (new URL(req.url, "http://x").searchParams.get("domain") || "").toLowerCase();
      return plain(res, connections.has(domain) && !blocked.has(domain) ? 200 : 403, connections.has(domain) ? "ok" : "unknown domain");
    }

    // Cloudflare Worker orqali kelganda Host header relay hostiga o'zgaradi.
    // Shuning uchun asl host X-Altb-Host / X-Forwarded-Host da keladi.
    const key = keyFromHost(req.headers["x-altb-host"] || req.headers["x-forwarded-host"] || req.headers.host);
    if (key && blocked.has(key)) return plain(res, 451, "This address was suspended for violating the ALTB acceptable use policy.");
    const conn = key ? connections.get(key) : null;
    if (!conn) return plain(res, 404, `No active tunnel for "${key || ""}". Is the ALTB app running?\n\nReport abuse: ${cfg.abuseUrl}`);

    const now = Date.now();
    if (now - conn.windowStart >= 60000) { conn.windowStart = now; conn.windowCount = 0; }
    if (++conn.windowCount > cfg.maxRequestsPerMinute) {
      res.setHeader("Retry-After", "60");
      return plain(res, 429, "Too many requests to this tunnel. Try again in a minute.");
    }
    conn.requests++;

    let bodyBuffer;
    try { bodyBuffer = await readBody(req); } catch (err) { return plain(res, 413, "Request body too large."); }

    const requestId = crypto.randomUUID();
    const headers = { ...req.headers, "x-forwarded-for": clientIp(req), "x-forwarded-proto": "https" };
    const responsePromise = new Promise((resolve, reject) => {
      const timeout = setTimeout(() => { pendingRequests.delete(requestId); reject(new Error("Timed out waiting for the local server.")); }, REQUEST_TIMEOUT_MS);
      pendingRequests.set(requestId, { resolve, reject, timeout });
    });

    try {
      conn.ws.send(JSON.stringify({ type: "http-request", requestId, method: req.method, path: req.url, headers, body: bodyBuffer.toString("base64") }));
      const response = await responsePromise;
      const out = { ...(response.headers || {}) };
      for (const h of HOP_BY_HOP) delete out[h];
      const buf = Buffer.from(response.body || "", "base64");
      out["content-length"] = buf.length;
      out["x-altb-report-abuse"] = cfg.abuseUrl;
      res.writeHead(Number(response.status) || 502, out);
      res.end(buf);
    } catch (err) {
      plain(res, 504, "Tunnel error: " + err.message);
    }
  });

  const wss = new WebSocketServer({ server, path: "/connect", maxPayload: MAX_BODY_BYTES * 2 });

  wss.on("connection", (ws, req) => {
    let boundName = null;
    let registering = false;
    ws.isAlive = true;
    ws.on("pong", () => { ws.isAlive = true; });
    const ip = clientIp(req);

    ws.on("message", async (raw) => {
      let msg;
      try { msg = JSON.parse(raw.toString()); } catch (e) { return; }

      if (msg.type === "ping") {
        // Render bepul xizmati 15 daqiqa trafiksiz uxlaydi, Cloudflare esa bo'sh
        // WebSocket'ni 100 soniyada uzadi. Ilova har 25 s da ping yuboradi.
        try { ws.send(JSON.stringify({ type: "pong", t: Date.now() })); } catch (e) {}
        return;
      }

      if (msg.type === "register") {
        if (boundName || registering) return;
        registering = true;
        ws.send(JSON.stringify({ type: "registering" }));
        const result = await claim(msg, ip);
        registering = false;
        if (ws.readyState !== ws.OPEN) return;
        if (!result.ok) {
          ws.send(JSON.stringify({ type: "register-error", error: result.error, code: result.code, suggestions: result.suggestions || [], trialEndsAt: result.trial_ends_at || null }));
          return;
        }
        const name = String(result.name).toLowerCase();
        if (connections.has(name) || blocked.has(name)) {
          ws.send(JSON.stringify({ type: "register-error", error: blocked.has(name) ? "This address is suspended." : "This address is already open in another ALTB window.", code: blocked.has(name) ? "suspended" : "in_use", suggestions: [] }));
          return;
        }
        boundName = name;
        connections.set(name, { ws, connectedAt: Date.now(), email: result.email, requests: 0, windowStart: Date.now(), windowCount: 0 });
        ws.send(JSON.stringify({
          type: "registered", subdomain: name, isCustomDomain: result.kind === "custom",
          domain: result.domain || "", url: result.url || "",
          plan: result.plan || "free", trialEndsAt: result.trial_ends_at || null,
        }));
        console.log(`[connect] ${name} ${result.email} (${connections.size} active)`);
        return;
      }

      if (msg.type === "http-response") {
        const pending = pendingRequests.get(msg.requestId);
        if (pending) {
          clearTimeout(pending.timeout);
          pendingRequests.delete(msg.requestId);
          pending.resolve(msg);
        }
      }
    });

    const cleanup = () => {
      if (!boundName) return;
      const entry = connections.get(boundName);
      if (entry && entry.ws === ws) {
        connections.delete(boundName);
        release(boundName, entry);
        console.log(`[disconnect] ${boundName} (${connections.size} active)`);
      }
      boundName = null;
    };
    ws.on("close", cleanup);
    ws.on("error", cleanup);
  });

  const heartbeat = setInterval(() => {
    for (const ws of wss.clients) {
      if (!ws.isAlive) { ws.terminate(); continue; }
      ws.isAlive = false;
      try { ws.ping(); } catch (e) {}
    }
  }, 30000);
  const blocklistTimer = setInterval(refreshBlocklist, cfg.blocklistIntervalMs);
  refreshBlocklist();

  server.on("close", () => { clearInterval(heartbeat); clearInterval(blocklistTimer); });
  return { server, wss, connections, refreshBlocklist, close: () => { for (const ws of wss.clients) ws.terminate(); wss.close(); server.close(); } };
}

module.exports = { createRelay };

if (require.main === module) {
  const PORT = process.env.PORT || 4000;
  const relay = createRelay();
  relay.server.listen(PORT, () => {
    console.log(`ALTB relay listening on port ${PORT}`);
    if (!process.env.BACKEND_API || !process.env.RELAY_API_KEY) {
      console.warn(process.env.ALLOW_ANON === "1"
        ? "WARNING: ALLOW_ANON=1 — anyone can open tunnels. Use only for local testing."
        : "WARNING: BACKEND_API / RELAY_API_KEY not set — every tunnel will be refused.");
    }
  });
}
