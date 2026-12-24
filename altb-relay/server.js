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
const net = require("net");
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

// --- request-smuggling defenses ---
// Node qisman rad etadi, lekin xost/CRLF va ziddiyatli framingni o'zimiz ham tekshiramiz.
function hasAmbiguousFraming(req) {
  const raw = Array.isArray(req.rawHeaders) ? req.rawHeaders : [];
  let cl = 0, te = 0;
  for (let i = 0; i + 1 < raw.length; i += 2) {
    const name = String(raw[i] || "").toLowerCase();
    const value = String(raw[i + 1] || "");
    if (/[\r\n]/.test(name) || /[\r\n]/.test(value)) return true;
    if (name === "content-length") cl++;
    else if (name === "transfer-encoding") te++;
    else if (name === "host" && (value.length > 253 || !/^[A-Za-z0-9._:\-\[\]]+$/.test(value))) return true;
  }
  return cl > 1 || te > 1 || (cl > 0 && te > 0);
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
    abuseUrl: opts.abuseUrl || process.env.ABUSE_URL || "",   // bo'sh bo'lsa har tunnel o'z /__altb/abuse sahifasini ko'rsatadi
    allowAnon: opts.allowAnon ?? process.env.ALLOW_ANON === "1",       // FAQAT lokal sinov uchun
    maxRequestsPerMinute: opts.maxRequestsPerMinute || Number(process.env.MAX_REQ_PER_MIN || 600),
    blocklistIntervalMs: opts.blocklistIntervalMs || 60000,
    // Ixtiyoriy: Cloudflare Transform Rule shu sarlavhani qo'shadi. O'rnatilsa,
    // origin'ga to'g'ridan-to'g'ri kelgan so'rovlar (Render URL'iga bypass) rad etiladi.
    // Render health check /_health bundan mustasno.
    originSecret: String(opts.originSecret || process.env.ORIGIN_SECRET || ""),
    // Relay'ning o'z hosti: forwarded Host sarlavhasiga faqat shu kirish nuqtasidan ishonamiz.
    relayHost: String(opts.relayHost || process.env.RELAY_HOST || process.env.RENDER_EXTERNAL_HOSTNAME || "")
      .trim().toLowerCase().replace(/:\d+$/, ""),
    // No Cloudflare here: never trust client-supplied CF/XFF headers by default.
    trustProxy: String(opts.trustProxy ?? process.env.TRUST_PROXY ?? (process.env.RENDER ? "1" : "0")).toLowerCase() === "1",
    trustCloudflare: String(opts.trustCloudflare || process.env.TRUST_CLOUDFLARE || "0").toLowerCase() === "1",
    maxIpRequestsPer10Min: Number(opts.maxIpRequestsPer10Min || process.env.MAX_IP_REQ_PER_10MIN || 400),
    ipRiskBlockScore: Number(opts.ipRiskBlockScore || process.env.IP_RISK_BLOCK_SCORE || 60),
    // Downloaded app runs on the attacker's own machine: limit what a single IP can do.
    maxWsPerIp: Number(opts.maxWsPerIp || process.env.MAX_WS_PER_IP || 15),
    wsMessagesPerMin: Number(opts.wsMessagesPerMin || process.env.WS_MSG_PER_MIN || 3000),
    registerTimeoutMs: Number(opts.registerTimeoutMs || process.env.WS_REGISTER_TIMEOUT_MS || 60000),
    maxActiveTunnels: Number(opts.maxActiveTunnels || process.env.MAX_ACTIVE_TUNNELS || 500),
    domainChecksPer10Min: Number(opts.domainChecksPer10Min || process.env.DOMAIN_CHECK_PER_10MIN || 60),
    // Browser-origin WebSocket hijacking: only these hosts may open /connect from a browser.
    // The desktop app connects with Node's ws (no Origin header) and stays allowed.
    allowedWsOrigins: String(opts.allowedWsOrigins || process.env.WS_ALLOWED_ORIGINS || "")
      .split(",").map((x) => x.trim().toLowerCase()).filter(Boolean),
  };

  const connections = new Map();     // nom -> { ws, connectedAt, email, requests, windowStart, windowCount }
const startedAt = Date.now();
  const pendingRequests = new Map(); // requestId -> { resolve, reject, timeout }
  const ipHits = new Map();
  const SCANNER_PATHS = [
    "/.env", "/.git", "/wp-login.php", "/wp-admin", "/xmlrpc.php",
    "/phpinfo.php", "/phpmyadmin", "/cgi-bin/", "/actuator", "/shell",
    "/config.json", "/admin.php", "/setup.php", "/.aws",
  ];
  const MALICIOUS_UA_RE = /(sqlmap|nikto|nmap|masscan|acunetix|nessus|burp|zgrab|scrapy|dirbuster)/i;
  const BOT_UA_RE = /(python-requests|curl|wget|go-http-client|httpie|scanner|crawler|spider)/i;
  const ATTACK_RE = /(union\s+select|or\s+1\s*=\s*1|<script|document\.cookie|\.\.\/|%2e%2e%2f|xp_cmdshell|sleep\s*\(|benchmark\s*\(|etc\/passwd|win\.ini)/i;
  let blocked = new Set();

  // --- host ishonchliligi va javob tozalash qo'shimcha himoyalari ---
  function isPublicHost(host) {
    const h = String(host || "").trim().toLowerCase().replace(/:\d+$/, "");
    return cfg.publicDomains.some((pd) => h === pd || h.endsWith("." + pd));
  }

  function publicHostFor(req) {
    const direct = String(req.headers.host || "").trim().toLowerCase().replace(/:\d+$/, "");
    const forwarded = String(req.headers["x-altb-host"] || req.headers["x-forwarded-host"] || "")
      .trim().toLowerCase().replace(/:\d+$/, "");
    // X-Forwarded-Host faqat relay/proxy hostiga kelgan so'rovda ishonchli.
    // Agar so'rov allaqachon tunnel hostiga kelgan bo'lsa, qo'shimcha sarlavha
    // bilan boshqa ijarachining tunneliga yo'naltirishga urinish rad etiladi.
    if (forwarded && !isPublicHost(direct) && isPublicHost(forwarded)) return forwarded;
    return direct;
  }

  function secretsEqual(a, b) {
    const x = Buffer.from(String(a || ""), "utf8");
    const y = Buffer.from(String(b || ""), "utf8");
    return x.length === y.length && crypto.timingSafeEqual(x, y);
  }

  const HEADER_NAME_RE = /^[!#$%&'*+.^_`|~0-9A-Za-z]+$/;
  const UPSTREAM_BLOCKED_HEADERS = new Set([
    ...HOP_BY_HOP.map((h) => h.toLowerCase()),
    "proxy-authenticate", "proxy-authorization", "x-altb-origin",
    "x-altb-signature", "x-altb-timestamp", "x-altb-nonce", "x-altb-report-abuse",
  ]);

  function sanitizeUpstreamHeaders(input) {
    const out = {};
    if (!input || typeof input !== "object" || Array.isArray(input)) return out;
    for (const [key, value] of Object.entries(input)) {
      const name = String(key || "").trim().toLowerCase();
      if (!HEADER_NAME_RE.test(name) || UPSTREAM_BLOCKED_HEADERS.has(name)) continue;
      // CRLF va ortiqcha uzunlik: sarlavha orqali javob bo'linishining oldini oladi.
      out[name] = String(value == null ? "" : value).replace(/[\r\n]+/g, " ").slice(0, 4096);
    }
    return out;
  }

  function validTunnelResponse(msg) {
    if (!msg || typeof msg !== "object" || Array.isArray(msg)) return false;
    const status = Number(msg.status);
    if (!Number.isInteger(status) || status < 100 || status > 599) return false;
    if (typeof msg.body !== "string" || msg.body.length > MAX_BODY_BYTES * 2) return false;
    return /^[A-Za-z0-9+/=\s]*$/.test(msg.body);
  }

  const REGISTER_NAME_RE = /^[a-z0-9._-]{1,253}$/i;
  function validRegisterFields(msg) {
    const str = (v) => (typeof v === "string" ? v : "");
    if (str(msg.token).length > 4096) return false;
    for (const field of ["subdomain", "customDomain", "domain"]) {
      const value = str(msg[field]);
      if (value && (value.length > 253 || !REGISTER_NAME_RE.test(value))) return false;
    }
    return true;
  }

  async function backend(path, { method = "GET", body } = {}) {
    const headers = { "X-Relay-Key": cfg.relayKey, ...(body ? { "Content-Type": "application/json" } : {}) };
    if (cfg.originSecret) headers["X-Altb-Origin"] = cfg.originSecret;
    const payload = body ? JSON.stringify(body) : "";
    if (cfg.relayKey) {
      // normalizeBackendUrl har doim '/api' bilan tugaydi -> Django request.path '/api/...' ko'radi.
      const signedPath = "/api" + path;
      const ts = String(Math.floor(Date.now() / 1000));
      // Har so'rov uchun alohida nonce: backend uni bir marta ishlatilishini tekshiradi,
      // shu sababli eski imzolangan so'rovni qayta yuborish (replay) rad etiladi.
      const nonce = crypto.randomUUID();
      const mac = crypto.createHmac("sha256", cfg.relayKey)
        .update(`${ts}.${nonce}.${method}.${signedPath}.${payload}`, "utf8").digest("hex");
      headers["X-Altb-Timestamp"] = ts;
      headers["X-Altb-Nonce"] = nonce;
      headers["X-Altb-Signature"] = mac;
    }
    const res = await fetch(cfg.backendApi + path, {
      method,
      headers,
      body: payload || undefined,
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

  function decodeSafe(value) {
    try { return decodeURIComponent(String(value)); } catch (e) { return String(value); }
  }

  function clientIp(req) {
    let ip = String((req.socket && req.socket.remoteAddress) || "");
    if (cfg.trustProxy) {
      const parts = String(req.headers["x-forwarded-for"] || "")
        .split(",").map((x) => x.trim()).filter(Boolean);
      if (parts.length) ip = parts[parts.length - 1];
    }
    if (cfg.trustCloudflare) {
      const cf = String(req.headers["cf-connecting-ip"] || "").trim();
      if (cf) ip = cf;
    }
    ip = ip.replace(/^::ffff:/, "");
    if (ip === "::1") ip = "127.0.0.1";
    return net.isIP(ip) ? ip : "unknown";
  }

  function ipRecord(ip) {
    const now = Date.now();
    let r = ipHits.get(ip);
    if (!r || now - r.start > 600000) {
      r = { start: now, count: 0, score: 0, regs: 0, abuse: 0, ws: 0, dc: 0, blockedUntil: 0 };
      ipHits.set(ip, r);
    }
    if (ipHits.size > 5000) {
      for (const [k, v] of ipHits) if (now - v.start > 1800000) ipHits.delete(k);
    }
    return r;
  }

  function riskNote(ip, points) {
    const r = ipRecord(ip);
    r.score += points;
    if (r.score >= cfg.ipRiskBlockScore) r.blockedUntil = Date.now() + 600000;
  }

  // Local WAF-like guard: no Cloudflare needed. Returns false when blocked.
  function ipGuard(req, res) {
    const ip = clientIp(req);
    const r = ipRecord(ip);
    const now = Date.now();
    if (r.blockedUntil > now) {
      res.setHeader("Retry-After", "600");
      plain(res, 429, "Too many suspicious requests. Try again later.", abuseUrlFor(req));
      return false;
    }
    r.count++;
    if (r.count > cfg.maxIpRequestsPer10Min) {
      riskNote(ip, 10);
      res.setHeader("Retry-After", "600");
      plain(res, 429, "Too many requests. Try again later.", abuseUrlFor(req));
      return false;
    }
    const path = String(req.url || "").split("?")[0].toLowerCase();
    if (SCANNER_PATHS.some((p) => path === p || path.startsWith(p))) {
      riskNote(ip, 8);
      plain(res, 404, "Not found", abuseUrlFor(req));
      return false;
    }
    const ua = String(req.headers["user-agent"] || "");
    if (MALICIOUS_UA_RE.test(ua)) {
      riskNote(ip, 20);
      res.setHeader("Retry-After", "600");
      plain(res, 429, "Automated scanning is not allowed. Try again later.", abuseUrlFor(req));
      return false;
    }
    if (ua && BOT_UA_RE.test(ua)) riskNote(ip, 4);
    if (ATTACK_RE.test(decodeSafe(req.url))) {
      riskNote(ip, 12);
      plain(res, 404, "Not found", abuseUrlFor(req));
      return false;
    }
    return true;
  }

  // --- shikoyat sahifasi: har tunnel o'zining /__altb/abuse manziliga ega -------
  const ABUSE_PATH = "/__altb/abuse";
  const ABUSE_REASONS = [
    ["phishing", "Phishing / fake login"],
    ["malware", "Malware"],
    ["scam", "Scam / fraud"],
    ["illegal", "Illegal content"],
    ["copyright", "Copyright"],
    ["spam", "Spam"],
    ["other", "Other"],
  ];

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
    ));
  }

  function hostFor(req) {
    return publicHostFor(req);
  }

  function siteUrlFor(req) {
    const host = hostFor(req).replace(/:(80|443)$/, "");   // standart portlar manzilda ko'rinmaydi
    if (!host) return "";
    const local = /^(localhost|127\.\d+\.\d+\.\d+|\[::1\])(:\d+)?$/.test(host);
    return `${local ? "http" : "https"}://${host}/`;
  }

  function abuseUrlFor(req) {
    return cfg.abuseUrl || (siteUrlFor(req) ? siteUrlFor(req) + "__altb/abuse" : "");
  }

  function plain(res, status, text, abuse) {
    const body = String(text || "");
    const link = abuse === undefined ? "" : abuse;
    res.writeHead(status, {
      "Content-Type": "text/plain; charset=utf-8",
      "Content-Length": Buffer.byteLength(body),
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      "X-Robots-Tag": "noindex, nofollow",
      "Referrer-Policy": "no-referrer",
      "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
      "X-Frame-Options": "DENY",
      "Cross-Origin-Opener-Policy": "same-origin",
      "X-ALTB-Report-Abuse": link,
    });
    res.end(body);
  }

  function abusePage(name, message) {
    const options = ABUSE_REASONS.map(([v, label]) => `<option value="${v}">${label}</option>`).join("");
    const notice = message
      ? `<div class="card ${message.ok ? "ok" : "err"}" role="status">${esc(message.text)}</div>`
      : "";
    return `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>Report abuse — ${esc(name)}</title>
<style>
:root{color-scheme:dark}
body{margin:0;background:#0b0f14;color:#e8edf5;font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:560px;margin:0 auto;padding:40px 20px}
h1{font-size:22px;margin:0 0 6px}
p{color:#9fb0c5}
.card{background:#131b26;border:1px solid #223044;border-radius:14px;padding:20px;margin-top:18px}
.ok{border-color:#237a4b;background:#0f2a1e;color:#bff5d4}
.err{border-color:#7a2d2d;background:#2a1212;color:#ffc9c9}
label{display:block;font-weight:600;margin:14px 0 6px;font-size:14px}
select,textarea,input{width:100%;box-sizing:border-box;background:#0e1520;color:#e8edf5;border:1px solid #2a3a52;border-radius:9px;padding:10px 12px;font:inherit}
textarea{min-height:110px;resize:vertical}
button{margin-top:16px;width:100%;border:0;border-radius:9px;padding:12px;background:#3b82f6;color:#fff;font:inherit;font-weight:700;cursor:pointer}
button:hover{background:#2f6fd8}
.note{font-size:13px;color:#8a9bb0}
a{color:#7ab0ff}
</style></head><body><main>
<h1>Report abuse</h1>
<p>This page is hosted by ALTB, not by the site owner. Report <strong>${esc(name)}</strong> if it hosts phishing, malware, scams, illegal content or spam.</p>
${notice}
<form class="card" method="post" action="${ABUSE_PATH}">
<label for="reason">What is the problem?</label>
<select id="reason" name="reason">${options}</select>
<label for="details">What did you see? (optional)</label>
<textarea id="details" name="details" maxlength="2000" placeholder="Describe the page, link or message…"></textarea>
<label for="contact">Your email (optional, if we may follow up)</label>
<input id="contact" name="contact_email" type="email" maxlength="254" autocomplete="email">
<button type="submit">Send report</button>
<p class="note">Your report and IP address are stored only to review it. Never include passwords or personal data.</p>
</form>
<p class="note"><a href="/">Back to ${esc(name)}</a> · <a href="https://altb-project.vercel.app/legal/terms.html">Acceptable use</a></p>
</main></body></html>`;
  }

  function sendAbusePage(res, status, name, message) {
    const html = abusePage(name, message);
    res.writeHead(status, {
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
      "X-Frame-Options": "DENY",
      "Referrer-Policy": "no-referrer",
      "X-Content-Type-Options": "nosniff",
      "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
      "X-Robots-Tag": "noindex, nofollow, noarchive",
      "Cache-Control": "no-store",
      "X-ALTB-Report-Abuse": abuseUrlFor({ headers: { host: name } }),
    });
    res.end(html);
  }

  function readSmallBody(req, limit = 16 * 1024) {
    return new Promise((resolve, reject) => {
      const chunks = [];
      let size = 0;
      req.on("data", (chunk) => {
        size += chunk.length;
        if (size > limit) { reject(new Error("too large")); req.destroy(); return; }
        chunks.push(chunk);
      });
      req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
      req.on("error", reject);
    });
  }

  async function handleAbuseReport(req, res, name) {
    const ip = clientIp(req);
    const rec = ipRecord(ip);
    if (rec.abuse >= 10) {
      res.setHeader("Retry-After", "600");
      return sendAbusePage(res, 429, name, { ok: false, text: "Too many reports from this network. Try again later." });
    }
    rec.abuse++;
    let form;
    try {
      form = new URLSearchParams(await readSmallBody(req));
    } catch (e) {
      return sendAbusePage(res, 413, name, { ok: false, text: "That report is too long. Please shorten it and try again." });
    }
    if (!cfg.backendApi) {
      return sendAbusePage(res, 503, name, { ok: false, text: "Reporting is temporarily unavailable. Please try again later." });
    }
    const payload = {
      url: siteUrlFor(req),
      reason: String(form.get("reason") || "other").slice(0, 40),
      details: String(form.get("details") || "").slice(0, 2000),
      contact_email: String(form.get("contact_email") || "").slice(0, 254),
    };
    try {
      const upstream = await fetch(cfg.backendApi + "/abuse/report/", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Forwarded-For": clientIp(req) },
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(20000),
      });
      const data = await upstream.json().catch(() => null);
      if (upstream.ok && data && data.ok) {
        return sendAbusePage(res, 200, name, { ok: true, text: "Thank you — your report was sent. We review every report." });
      }
      const reason = data && data.error ? String(data.error) : `The report could not be saved (HTTP ${upstream.status}).`;
      return sendAbusePage(res, upstream.status === 429 ? 429 : 400, name, { ok: false, text: reason });
    } catch (e) {
      return sendAbusePage(res, 503, name, { ok: false, text: "The ALTB backend didn't respond. Please try again in a minute." });
    }
  }

  // Origin-lock guards PUBLIC tunnel HTTP only. The desktop app opens /connect
  // directly at wss://altb-relay.onrender.com/connect (not through Cloudflare),
  // and Caddy asks /_domain-check from localhost. Blocking those would break
  // the app, so they stay reachable without the Cloudflare-injected header.
  const ORIGIN_EXEMPT_PATHS = new Set(["/_health", "/connect", "/_domain-check"]);
  function originAllowed(req) {
    if (!cfg.originSecret) return true;
    if (secretsEqual(req.headers["x-altb-origin"], cfg.originSecret)) return true;
    return ORIGIN_EXEMPT_PATHS.has(String(req.url || "").split("?")[0]);
  }

  const server = http.createServer(async (req, res) => {
    if (req.url === "/_health" || req.url.startsWith("/_health?")) {
      // Render health check oddiy "ok" kutadi; ?json=1 faqat status widget uchun.
      if (new URL(req.url, "http://x").searchParams.get("json") === "1") {
        const body = JSON.stringify({
          ok: true,
          active_tunnels: connections.size,
          max_tunnels: cfg.maxActiveTunnels,
          uptime_s: Math.floor((Date.now() - startedAt) / 1000),
        });
        res.writeHead(200, {
          "Content-Type": "application/json; charset=utf-8",
          "Content-Length": Buffer.byteLength(body),
          "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff",
          "X-Robots-Tag": "noindex, nofollow",
        });
        return res.end(body);
      }
      return plain(res, 200, "ok");
    }
    if (hasAmbiguousFraming(req)) return plain(res, 400, "Bad request", abuseUrlFor(req));
    if (!originAllowed(req)) {
      return plain(res, 403, "Forbidden");
    }
    if (!ipGuard(req, res)) return;

    // Caddy on-demand TLS shu yerdan so'raydi: "domain=X uchun sertifikat beraymi?"
    if (req.url.startsWith("/_domain-check")) {
      const dc = ipRecord(clientIp(req));
      if (++dc.dc > cfg.domainChecksPer10Min) {
        res.setHeader("Retry-After", "600");
        return plain(res, 429, "Too many requests. Try again later.", abuseUrlFor(req));
      }
      const domain = (new URL(req.url, "http://x").searchParams.get("domain") || "").toLowerCase();
      return plain(res, connections.has(domain) && !blocked.has(domain) ? 200 : 403, connections.has(domain) ? "ok" : "unknown domain");
    }

    // Shikoyat sahifasi tunnel ishlamasa ham ochiladi (relay o'zi beradi).
    const pathname = req.url.split("?")[0];
    if (pathname === ABUSE_PATH || pathname === ABUSE_PATH + "/") {
      const name = hostFor(req) || "this address";
      if (req.method === "POST") return handleAbuseReport(req, res, name);
      if (req.method !== "GET" && req.method !== "HEAD") return plain(res, 405, "Method not allowed", abuseUrlFor(req));
      return sendAbusePage(res, 200, name);
    }

    // Cloudflare Worker orqali kelganda Host header relay hostiga o'zgaradi.
    // Shuning uchun asl host X-Altb-Host / X-Forwarded-Host da keladi.
    // Faqat ishonchli manbadan kelgan host bo'yicha tunnel tanlanadi (ijarachilararo yo'naltirish oldini olish).
    const key = keyFromHost(hostFor(req));
    if (key && blocked.has(key)) return plain(res, 451, "This address was suspended for violating the ALTB acceptable use policy.", abuseUrlFor(req));
    const conn = key ? connections.get(key) : null;
    if (!conn) return plain(res, 404, `No active tunnel for "${key || ""}". Is the ALTB app running?\n\nReport abuse: ${abuseUrlFor(req)}`, abuseUrlFor(req));

    const now = Date.now();
    if (now - conn.windowStart >= 60000) { conn.windowStart = now; conn.windowCount = 0; }
    if (++conn.windowCount > cfg.maxRequestsPerMinute) {
      res.setHeader("Retry-After", "60");
      return plain(res, 429, "Too many requests to this tunnel. Try again in a minute.", abuseUrlFor(req));
    }
    conn.requests++;

    let bodyBuffer;
    try { bodyBuffer = await readBody(req); } catch (err) { return plain(res, 413, "Request body too large.", abuseUrlFor(req)); }

    const requestId = crypto.randomUUID();
    const headers = { ...req.headers, "x-forwarded-for": clientIp(req), "x-forwarded-proto": "https" };
    const responsePromise = new Promise((resolve, reject) => {
      const timeout = setTimeout(() => { pendingRequests.delete(requestId); reject(new Error("Timed out waiting for the local server.")); }, REQUEST_TIMEOUT_MS);
      pendingRequests.set(requestId, { ws: conn.ws, resolve, reject, timeout });
    });

    try {
      conn.ws.send(JSON.stringify({ type: "http-request", requestId, method: req.method, path: req.url, headers, body: bodyBuffer.toString("base64") }));
      const response = await responsePromise;
      if (!validTunnelResponse(response)) throw new Error("Local server returned an invalid response.");
      const out = sanitizeUpstreamHeaders(response.headers);
      const buf = Buffer.from(response.body, "base64");
      out["content-length"] = buf.length;
      out["cache-control"] = "no-store";
      out["x-content-type-options"] = "nosniff";
      out["x-robots-tag"] = "noindex, nofollow, noarchive";
      out["x-altb-report-abuse"] = abuseUrlFor(req);
      res.writeHead(Number(response.status) || 502, out);
      res.end(buf);
    } catch (err) {
      plain(res, 504, "Tunnel error: " + err.message, abuseUrlFor(req));
    }
  });

  const wss = new WebSocketServer({ noServer: true, maxPayload: MAX_BODY_BYTES * 2 });

  function rejectUpgrade(socket, status, text) {
    const body = String(text || "");
    try {
      socket.write(
        `HTTP/1.1 ${status} ${status === 403 ? "Forbidden" : "Bad Request"}\r\n` +
        "Content-Type: text/plain; charset=utf-8\r\n" +
        `Content-Length: ${Buffer.byteLength(body)}\r\n` +
        "Cache-Control: no-store\r\n" +
        "X-Robots-Tag: noindex, nofollow\r\n" +
        "Connection: close\r\n\r\n" + body
      );
    } catch (e) {}
    try { socket.destroy(); } catch (e) {}
  }

  server.on("upgrade", (req, socket, head) => {
    const pathname = String(req.url || "").split("?")[0];
    if (pathname !== "/connect") return rejectUpgrade(socket, 404, "Not found");
    // A malicious WEBSITE opened by the victim must not be able to open the
    // app's control channel via cross-site WebSocket hijacking.
    const origin = String(req.headers["origin"] || "").trim();
    // "null" origin (sandbox iframe / data: sahifa) ham cross-site hijacking vektori.
    if (origin === "null") return rejectUpgrade(socket, 403, "Forbidden");
    if (origin) {
      let allowed = false;
      try {
        const u = new URL(origin);
        allowed = u.protocol === "file:" || cfg.allowedWsOrigins.includes(u.host.toLowerCase());
      } catch (e) { allowed = false; }
      if (!allowed) return rejectUpgrade(socket, 403, "Forbidden");
    }
    const rip = ipRecord(clientIp(req));
    if (rip.blockedUntil > Date.now()) return rejectUpgrade(socket, 429, "Too many requests");
    if (rip.ws >= cfg.maxWsPerIp) return rejectUpgrade(socket, 429, "Too many connections");
    rip.ws++;
    // /connect is the app's own authenticated control channel (token + claim
    // limits); it is reached directly, so no Cloudflare origin header here.
    wss.handleUpgrade(req, socket, head, (ws) => {
      wss.emit("connection", ws, req);
    });
  });

  wss.on("connection", (ws, req) => {
    let boundName = null;
    let registering = false;
    let msgWindow = Date.now();
    let msgCount = 0;
    ws.isAlive = true;
    ws.on("pong", () => { ws.isAlive = true; });
    const ip = clientIp(req);
    const wsIpRec = ipRecord(ip);
    ws.on("close", () => { if (wsIpRec.ws > 0) wsIpRec.ws--; });
    // Ro'yxatdan o'tmay uzoq ochiq qolgan WS ulanishlari resursni to'ldirib qo'ymasligi shart.
    const registerTimer = cfg.registerTimeoutMs > 0 ? setTimeout(() => {
      if (!boundName) { try { ws.close(4008, "Registration timeout"); } catch (e) {} }
    }, cfg.registerTimeoutMs) : null;
    if (registerTimer && registerTimer.unref) registerTimer.unref();

    ws.on("message", async (raw) => {
      const t = Date.now();
      if (t - msgWindow >= 60000) { msgWindow = t; msgCount = 0; }
      if (++msgCount > cfg.wsMessagesPerMin) {
        try { ws.close(1008, "Too many messages"); } catch (e) {}
        return;
      }
      let msg;
      try { msg = JSON.parse(raw.toString()); } catch (e) { return; }
      // JSON.parse("null") -> null; msg.type would crash the relay process (DoS).
      if (!msg || typeof msg !== "object" || Array.isArray(msg)) return;

      if (msg.type === "ping") {
        // Render bepul xizmati 15 daqiqa trafiksiz uxlaydi, Cloudflare esa bo'sh
        // WebSocket'ni 100 soniyada uzadi. Ilova har 25 s da ping yuboradi.
        try { ws.send(JSON.stringify({ type: "pong", t: Date.now() })); } catch (e) {}
        return;
      }

      if (msg.type === "register") {
        if (boundName || registering) return;
        if (!validRegisterFields(msg)) {
          // Katta/kelishmovchilikdagi maydonlar backend'ga umuman yetib bormasligi shart.
          ws.send(JSON.stringify({ type: "register-error", error: "Invalid tunnel request.", code: "invalid_input", suggestions: [] }));
          return;
        }
        const regRec = ipRecord(ip);
        if (regRec.regs >= 30 || regRec.blockedUntil > Date.now()) {
          ws.send(JSON.stringify({ type: "register-error", error: "Too many tunnel registrations from this network.", code: "rate_limited", suggestions: [] }));
          return;
        }
        if (connections.size >= cfg.maxActiveTunnels) {
          ws.send(JSON.stringify({ type: "register-error", error: "Server is at capacity right now. Try again in a minute.", code: "capacity", suggestions: [] }));
          return;
        }
        regRec.regs++;
        registering = true;
        ws.send(JSON.stringify({ type: "registering" }));
        const result = await claim(msg, ip);
        registering = false;
        if (ws.readyState !== ws.OPEN) return;
        if (!result.ok) {
          if (result.code === "invalid_token") riskNote(ip, 3);
          ws.send(JSON.stringify({ type: "register-error", error: result.error, code: result.code, suggestions: result.suggestions || [], trialEndsAt: result.trial_ends_at || null }));
          return;
        }
        const name = String(result.name).toLowerCase();
        if (connections.has(name) || blocked.has(name)) {
          ws.send(JSON.stringify({ type: "register-error", error: blocked.has(name) ? "This address is suspended." : "This address is already open in another ALTB window.", code: blocked.has(name) ? "suspended" : "in_use", suggestions: [] }));
          return;
        }
        if (connections.size >= cfg.maxActiveTunnels) {
          backend("/tunnel/release/", { method: "POST", body: { name, requests: 0 } }).catch(() => {});
          ws.send(JSON.stringify({ type: "register-error", error: "Server is at capacity right now. Try again in a minute.", code: "capacity", suggestions: [] }));
          return;
        }
        if (registerTimer) clearTimeout(registerTimer);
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
        // Faqat shu so'rovni yuborgan WS javob qaytara oladi (boshqa
        // ijarachi requestId'ni bilib qolsa ham javobni soxtalashtira olmaydi).
        const pending = pendingRequests.get(msg.requestId);
        if (pending && pending.ws === ws) {
          clearTimeout(pending.timeout);
          pendingRequests.delete(msg.requestId);
          pending.resolve(msg);
        }
      }
    });

    const cleanup = () => {
      if (registerTimer) clearTimeout(registerTimer);
      for (const [id, pending] of pendingRequests) {
        if (pending.ws === ws) {
          clearTimeout(pending.timeout);
          pendingRequests.delete(id);
          pending.reject(new Error("Tunnel disconnected."));
        }
      }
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
