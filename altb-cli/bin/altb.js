#!/usr/bin/env node
/**
 * ALTB CLI — GUI'siz, faqat terminal orqali ishlaydigan tunnel vositasi
 * ---------------------------------------------------------------------
 * Ishlatilishi:
 *   altb http 3000                      → tasodifiy URL bilan tunnel
 *   altb http 3000 --domain=my.app.dev  → o'z domeningiz bilan (avval "altb login" kerak)
 *   altb login                          → Cloudflare hisobingizga ulash (custom domain uchun)
 *   altb --version
 *   altb --help
 *
 * Bu — desktop ilovaning "yadrosi" bilan bir xil texnologiya (cloudflared),
 * lekin grafik interfeyssiz — serverlarda, CI/CD'da, yoki sevimli
 * terminalingizda ishlatish uchun.
 */

const { spawn } = require("child_process");
const path = require("path");
const fs = require("fs");
const os = require("os");
const https = require("https");
const http = require("http");
const net = require("net");
const crypto = require("crypto");

const VERSION = "1.1.0";
const DEFAULT_RELAY_URL = process.env.ALTB_RELAY_URL || "wss://altb-relay.onrender.com/connect";
const DEFAULT_RELAY_DOMAIN = process.env.ALTB_RELAY_DOMAIN || "altb.bbroot.com";

// Trust boundary: only these hosts may serve the cloudflared binary, on every redirect hop.
const TRUSTED_DOWNLOAD_HOSTS = new Set([
  "github.com",
  "objects.githubusercontent.com",
  "release-assets.githubusercontent.com",
]);
const MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024;
const MIN_DOWNLOAD_BYTES = 1024 * 1024;
const MAX_REDIRECTS = 5;

function isValidPort(raw) {
  const s = String(raw == null ? "" : raw);
  if (!/^\d{1,5}$/.test(s)) return false;
  const n = Number(s);
  return Number.isInteger(n) && n >= 1 && n <= 65535;
}

function isValidDomain(raw) {
  if (typeof raw !== "string") return false;
  const s = raw.trim().toLowerCase();
  if (s.length < 4 || s.length > 253) return false;
  if (s.startsWith(".") || s.endsWith(".")) return false;
  if (s.includes("xn--")) return false; // homograph / IDN phishing
  const labels = s.split(".");
  if (labels.length < 2) return false;
  for (const label of labels) {
    if (!/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)) return false;
  }
  return /^[a-z]{2,63}$/.test(labels[labels.length - 1]);
}

function isTrustedDownloadUrl(raw) {
  try {
    const u = new URL(String(raw));
    if (u.protocol !== "https:") return false;
    if (u.port && u.port !== "443") return false;
    return TRUSTED_DOWNLOAD_HOSTS.has(u.hostname.toLowerCase());
  } catch (e) { return false; }
}

function sha256Matches(filePath, expected) {
  const want = String(expected || "").trim().toLowerCase().replace(/^sha256:/i, "");
  if (!/^[a-f0-9]{64}$/.test(want)) return false;
  const got = crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex");
  return got === want;
}

function runStatus(jsonMode = false) {
  const token = getToken();
  const envToken = String(process.env.ALTB_TOKEN || "").trim();
  if (jsonMode) {
    console.log(JSON.stringify({
      version: VERSION,
      config: configPath(),
      relay: DEFAULT_RELAY_URL,
      domain: DEFAULT_RELAY_DOMAIN,
      token_set: !!token,
      token_source: !token ? null : (envToken ? "env" : "saved"),
      token_masked: token ? maskToken(token) : null,
    }));
    return 0;
  }
  console.log(`ALTB CLI v${VERSION}`);
  console.log(`Config: ${configPath()}`);
  console.log(`Relay:  ${DEFAULT_RELAY_URL}`);
  console.log(`Domain: ${DEFAULT_RELAY_DOMAIN}`);
  if (token) {
    console.log(`Token:  ${maskToken(token)}${envToken ? " (ALTB_TOKEN env)" : " (saved)"}`);
  } else {
    console.log("Token:  not set (run: altb login-token)");
  }
  return 0;
}

// --- DOCTOR HELPERS ---
const DOCTOR_BACKEND_HOSTS = new Set(["altb-backend.onrender.com", "localhost", "127.0.0.1"]);
const DOCTOR_RELAY_HOSTS = new Set(["altb-relay.onrender.com", "localhost", "127.0.0.1"]);

function doctorHealthUrl(kind, relayUrl, apiBase) {
  if (kind === "backend") {
    const raw = String(apiBase || "").trim();
    if (raw) {
      try {
        const u = new URL(raw);
        if (u.protocol === "https:" || u.protocol === "http:") {
          if (DOCTOR_BACKEND_HOSTS.has(u.hostname.toLowerCase())) {
            const base = raw.replace(/\/+$/, "");
            return base.endsWith("/api") ? base + "/health/" : base + "/api/health/";
          }
        }
      } catch (e) {}
    }
    return "https://altb-backend.onrender.com/api/health/";
  }
  try {
    const u = new URL(String(relayUrl || ""));
    if (DOCTOR_RELAY_HOSTS.has(u.hostname.toLowerCase())) {
      const proto = u.protocol === "ws:" ? "http:" : "https:";
      return `${proto}//${u.host}/_health`;
    }
  } catch (e) {}
  return "https://altb-relay.onrender.com/_health";
}

async function doctorProbe(url, timeoutMs = 8000, fetchImpl = globalThis.fetch) {
  // Node 16 mosligi: AbortSignal.timeout yo'q, AbortController + timer ishlatamiz.
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), timeoutMs);
  try {
    const res = await fetchImpl(url, { signal: ac.signal, redirect: "error" });
    return { ok: !!res.ok, status: res.status };
  } catch (e) {
    return { ok: false, error: e && e.message ? e.message : "unreachable" };
  } finally {
    clearTimeout(timer);
  }
}

function doctorTcp(port, timeoutMs = 1500) {
  return new Promise((resolve) => {
    const socket = net.connect({ host: "127.0.0.1", port: Number(port) });
    let done = false;
    const finish = (ok) => {
      if (done) return;
      done = true;
      try { socket.destroy(); } catch (e) {}
      resolve(ok);
    };
    socket.setTimeout(timeoutMs);
    socket.once("connect", () => finish(true));
    socket.once("timeout", () => finish(false));
    socket.once("error", () => finish(false));
  });
}
// --- END DOCTOR HELPERS ---

async function runDoctor(portArg, jsonMode = false) {
  const token = getToken();
  const envToken = String(process.env.ALTB_TOKEN || "").trim();
  const result = {
    version: VERSION,
    token: {
      set: !!token,
      source: !token ? null : (envToken ? "env" : "saved"),
      masked: token ? maskToken(token) : null,
    },
    config: { ok: true, path: configPath(), state: "ok" },
    checks: [],
  };

  // POSIX: ~/.altb-cli/config.json faqat egasi o'qishi kerak (0600).
  if (process.platform !== "win32" && !envToken) {
    try {
      const st = fs.statSync(configPath());
      if ((st.mode & 0o077) !== 0) {
        result.config = { ok: false, path: configPath(), state: "insecure_mode",
          hint: "run: chmod 600 " + configPath() };
      } else {
        result.config.state = "0600";
      }
    } catch (e) {
      result.config.state = "no_saved_config";
    }
  } else {
    result.config.state = envToken ? "environment_token" : "windows_acl_or_none";
  }

  if (!jsonMode) {
    console.log(`ALTB doctor v${VERSION}`);
    const safeToken = token ? `OK (${result.token.masked}${envToken ? ", ALTB_TOKEN env" : ", saved"})` : "not set (run: altb login-token)";
    console.log(`Token:  ${safeToken}`);
    if (result.config.ok) console.log(`Config: OK   ${result.config.state}`);
    else console.log(`Config: WARN  config.json is readable by others — ${result.config.hint}`);
  }

  const targets = [
    ["backend", doctorHealthUrl("backend", DEFAULT_RELAY_URL, process.env.ALTB_API_BASE)],
    ["relay", doctorHealthUrl("relay", DEFAULT_RELAY_URL)],
  ];
  for (const [name, url] of targets) {
    const r = await doctorProbe(url);
    const check = { name, url, ok: !!r.ok };
    if (r.ok) check.status = r.status;
    else check.error = r.error || "HTTP " + r.status;
    result.checks.push(check);
    if (!jsonMode) {
      console.log(r.ok ? `${name === "backend" ? "Backend" : "Relay"}:  OK   ${url}`
                       : `${name === "backend" ? "Backend" : "Relay"}:  FAIL ${url} (${check.error})`);
    }
  }

  if (portArg != null && portArg !== "") {
    if (!isValidPort(portArg)) {
      result.checks.push({ name: "local", ok: false, error: `invalid port "${portArg}"` });
      if (!jsonMode) console.log(`Local:  FAIL invalid port "${portArg}"`);
    } else {
      const ok = await doctorTcp(portArg);
      result.checks.push({ name: "local", ok, port: Number(portArg), host: "127.0.0.1",
        error: ok ? null : "not reachable" });
      if (!jsonMode) console.log(ok ? `Local:  OK   127.0.0.1:${portArg} is listening`
                                    : `Local:  FAIL 127.0.0.1:${portArg} is not reachable`);
    }
  }

  result.ok = result.config.ok && result.checks.every((c) => c.ok);
  if (jsonMode) console.log(JSON.stringify(result));
  else console.log(result.ok ? "Doctor: all checks passed." : "Doctor: issues found.");
  return result.ok ? 0 : 1;
}

function printHelp() {
  console.log(`
ALTB CLI v${VERSION} - expose a local port to the internet

Usage:
  altb https <port>                    ALTB manzil bilan tunnel (login kerak)
  altb https <port> --name=myapp       Nomni oldindan berish (ixtiyoriy)
  altb login-token                     ALTB hisob tokenini saqlash (interaktiv)
  altb login-token -                   Tokenni stdin orqali o'qish (tarixga yozilmaydi)
  altb status [--json]                 Token/konfig holatini ko'rsatish
  altb doctor [port] [--json]          Backend, relay, token va lokal portni tekshirish
  altb logout                          Saqlangan tokenni o'chirish
  altb http <port>                     Tasodifiy trycloudflare URL (login shart emas)
  altb http <port> --domain=<host>     O'z domeningiz (Cloudflare login kerak)
  altb login                           Cloudflare hisobini ulash (custom domain uchun)
  altb --version                       Versiya
  altb --help                          Yordam

Examples:
  altb login-token
  altb status
  altb https 8000
  altb https 3000 --name=myapp
  altb http 3000
`);
}
// -----------------------------------------------------------------
// cloudflared BINARY'sini topish / avtomatik yuklab olish
// (Electron ilovadagi bilan bir xil mantiq, GUI'siz versiyasi)
// -----------------------------------------------------------------
function getConfigDir() {
  const dir = path.join(os.homedir(), ".altb-cli");
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  try { fs.chmodSync(dir, 0o700); } catch (e) {}
  return dir;
}

function configPath() {
  return path.join(getConfigDir(), "config.json");
}

function loadConfig() {
  try {
    const raw = fs.readFileSync(configPath(), "utf8");
    if (raw.length > 65536) return {};
    const j = JSON.parse(raw);
    if (!j || typeof j !== "object" || Array.isArray(j)) return {};
    // Only keep expected keys to avoid surprises from tampered/corrupt config.
    const out = {};
    if (typeof j.token === "string") out.token = j.token;
    return out;
  } catch (e) {
    return {};
  }
}

function saveConfig(patch) {
  const cur = loadConfig();
  const next = { ...cur, ...(patch || {}) };
  const dir = getConfigDir();
  fs.mkdirSync(dir, { recursive: true });
  const target = configPath();
  const tmp = path.join(dir, `.config.${process.pid}.${Date.now()}.tmp`);
  try {
    fs.writeFileSync(tmp, JSON.stringify(next, null, 2) + "\n", { mode: 0o600 });
    try { fs.chmodSync(tmp, 0o600); } catch (e) {}
    fs.renameSync(tmp, target);
    try { fs.chmodSync(target, 0o600); } catch (e) {}
  } catch (e) {
    try { fs.unlinkSync(tmp); } catch (_) {}
    throw e;
  }
  return next;
}

function getToken() {
  const env = String(process.env.ALTB_TOKEN || "").trim();
  if (env) return env;
  const cfg = loadConfig();
  return typeof cfg.token === "string" ? cfg.token.trim() : "";
}

function maskToken(token) {
  const t = String(token || "").trim();
  if (t.length <= 12) return t ? "***" : "";
  return t.slice(0, 6) + "..." + t.slice(-4);
}

function normalizeSubdomain(input, relayDomain) {
  let name = String(input || "").trim().toLowerCase();
  name = name.replace(/^https?:\/\//, "").replace(/\/.*$/, "").replace(/\s+/g, "");
  const suffix = "." + String(relayDomain || DEFAULT_RELAY_DOMAIN).toLowerCase();
  const domain = String(relayDomain || DEFAULT_RELAY_DOMAIN).toLowerCase();
  if (name === domain) return "";
  if (name.endsWith(suffix)) name = name.slice(0, -suffix.length);
  return name.trim();
}

function isValidSubdomain(name) {
  const s = String(name || "").trim().toLowerCase();
  if (s.length < 3 || s.length > 30) return false;
  if (!/^[a-z0-9](?:[a-z0-9-]{1,28}[a-z0-9])$/.test(s)) return false;
  return true;
}

function promptLine(question) {
  const rl = require("readline").createInterface({ input: process.stdin, output: process.stdout });
  return new Promise((resolve) => {
    rl.question(question, (answer) => {
      rl.close();
      resolve(String(answer || ""));
    });
  });
}

function isAllowedRelayUrl(raw) {
  try {
    const u = new URL(String(raw));
    if (u.protocol !== "wss:" && u.protocol !== "ws:" && u.protocol !== "https:" && u.protocol !== "http:") return false;
    const host = u.hostname.toLowerCase();
    const local = host === "localhost" || host === "127.0.0.1" || host === "::1";
    if (!local && (u.protocol === "ws:" || u.protocol === "http:")) return false;
    return true;
  } catch (e) { return false; }
}

function getCloudflaredPath() {
  const binName = process.platform === "win32" ? "cloudflared.exe" : "cloudflared";
  const binPath = path.join(getConfigDir(), "bin", binName);
  if (!fs.existsSync(binPath)) return null;
  const expectedSha = process.env.ALTB_CLOUDFLARED_SHA256;
  if (expectedSha) {
    try {
      if (!sha256Matches(binPath, expectedSha)) {
        console.warn("cloudflared checksum mismatch; re-downloading.");
        try { fs.unlinkSync(binPath); } catch (e) {}
        return null;
      }
    } catch (e) {
      return null;
    }
  }
  return binPath;
}

function downloadCloudflared() {
  return new Promise((resolve, reject) => {
    const platform = process.platform;
    const arch = process.arch === "arm64" ? "arm64" : "amd64";
    let assetName;
    if (platform === "win32") assetName = `cloudflared-windows-${arch}.exe`;
    else if (platform === "darwin") assetName = `cloudflared-darwin-${arch}.tgz`;
    else assetName = `cloudflared-linux-${arch}`;

    const url = `https://github.com/cloudflare/cloudflared/releases/latest/download/${assetName}`;
    const destDir = path.join(getConfigDir(), "bin");
    fs.mkdirSync(destDir, { recursive: true });
    const binName = platform === "win32" ? "cloudflared.exe" : "cloudflared";
    const dest = path.join(destDir, binName);
    const tmp = path.join(destDir, `.${binName}.download-${process.pid}`);
    let settled = false;
    const fail = (err) => {
      if (settled) return;
      settled = true;
      try { fs.unlinkSync(tmp); } catch (e) {}
      reject(err);
    };

    console.log("First run ? downloading cloudflared (one-time, ~40MB)...");

    function get(u, redirects = 0) {
      if (!isTrustedDownloadUrl(u)) return fail(new Error("Untrusted download host or scheme"));
      const req = https.get(u, (res) => {
        const status = res.statusCode || 0;
        if (status >= 300 && status < 400 && res.headers.location) {
          res.resume();
          if (redirects >= MAX_REDIRECTS) return fail(new Error("Too many redirects"));
          let next;
          try { next = new URL(res.headers.location, u).toString(); }
          catch (e) { return fail(new Error("Invalid redirect")); }
          return get(next, redirects + 1);
        }
        if (status !== 200) { res.resume(); return fail(new Error(`Download failed: ${status}`)); }
        const claimed = Number(res.headers["content-length"] || 0);
        if (claimed && (claimed > MAX_DOWNLOAD_BYTES || claimed < MIN_DOWNLOAD_BYTES)) {
          res.resume();
          return fail(new Error("Unexpected download size"));
        }
        let bytes = 0;
        const file = fs.createWriteStream(tmp, { mode: 0o700 });
        file.on("error", fail);
        res.on("data", (chunk) => {
          bytes += chunk.length;
          if (bytes > MAX_DOWNLOAD_BYTES) {
            file.destroy();
            res.destroy();
            fail(new Error("Download exceeded size limit"));
          }
        });
        res.on("aborted", () => fail(new Error("Download aborted")));
        res.on("error", fail);
        res.pipe(file);
        file.on("close", () => {
          if (settled) return;
          if (bytes < MIN_DOWNLOAD_BYTES) return fail(new Error("Download too small"));
          const expectedSha = process.env.ALTB_CLOUDFLARED_SHA256;
          if (expectedSha && !sha256Matches(tmp, expectedSha)) {
            return fail(new Error("cloudflared checksum mismatch"));
          }
          try { fs.renameSync(tmp, dest); }
          catch (e) { return fail(e); }
          if (platform !== "win32") fs.chmodSync(dest, 0o755);
          console.log("Done.\n");
          settled = true;
          resolve(dest);
        });
      });
      req.on("error", fail);
    }
    get(url);
  });
}

async function ensureCloudflared() {
  let binPath = getCloudflaredPath();
  if (binPath) return binPath;
  binPath = await downloadCloudflared();
  return binPath;
}

// -----------------------------------------------------------------
// altb http <port>
// -----------------------------------------------------------------
async function runHttp(port, domain) {
  if (!isValidPort(port)) {
    console.error("Usage: altb http <port> (port must be 1-65535)");
    process.exit(1);
  }
  if (domain != null && !isValidDomain(domain)) {
    console.error("Invalid --domain: use a lowercase DNS name, e.g. api.example.com");
    process.exit(1);
  }

  const binPath = await ensureCloudflared();
  const target = `http://localhost:${port}`;

  console.log(`Starting tunnel for ${target}...\n`);

  let args;
  let env = process.env;

  if (domain) {
    const certPath = path.join(getConfigDir(), "cert.pem");
    if (!fs.existsSync(certPath)) {
      console.error(
        "You haven't connected a Cloudflare account yet.\n" +
        "Run 'altb login' first, then try again with --domain."
      );
      process.exit(1);
    }
    const tunnelName = `altb-cli-${domain.replace(/\./g, "-")}`;
    env = { ...process.env, TUNNEL_ORIGIN_CERT: certPath };

    // Tunnel yaratish va DNS yo'naltirish (agar allaqachon bo'lsa, xato e'tiborsiz qoldiriladi)
    await runQuiet(binPath, ["tunnel", "create", tunnelName], env);
    await runQuiet(binPath, ["tunnel", "route", "dns", tunnelName, domain], env);

    args = ["tunnel", "--url", target, "run", tunnelName];
    console.log(`Public URL: https://${domain}\n`);
  } else {
    args = ["tunnel", "--url", target];
  }

  const proc = spawn(binPath, args, { env });

  proc.stdout.on("data", (d) => handleOutput(d, !!domain));
  proc.stderr.on("data", (d) => handleOutput(d, !!domain));

  proc.on("error", (err) => {
    console.error("Failed to start tunnel:", err.message);
    process.exit(1);
  });

  process.on("SIGINT", () => {
    console.log("\nStopping tunnel...");
    proc.kill();
    process.exit(0);
  });
}

function runQuiet(binPath, args, env) {
  return new Promise((resolve) => {
    const proc = spawn(binPath, args, { env });
    proc.on("exit", () => resolve());
    proc.on("error", () => resolve());
  });
}

let urlPrinted = false;
function handleOutput(data, isNamedTunnel) {
  const text = data.toString();
  if (!isNamedTunnel) {
    const match = text.match(/https:\/\/[a-zA-Z0-9-]+\.trycloudflare\.com/);
    if (match && !urlPrinted) {
      urlPrinted = true;
      console.log(`Public URL: ${match[0]}\n`);
      console.log("Press Ctrl+C to stop.\n");
    }
  }
  // Cloudflared'ning texnik loglarini yashiramiz — faqat kerakli ma'lumot chiqadi
}

// -----------------------------------------------------------------
// altb login-token / logout (ALTB hisob tokeni - A varianti)
// -----------------------------------------------------------------
function readStdinTrimmed() {
  return new Promise((resolve) => {
    let data = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => { data += chunk; });
    process.stdin.on("end", () => resolve(String(data || "").trim()));
    process.stdin.on("error", () => resolve(String(data || "").trim()));
    process.stdin.resume();
  });
}

async function runLoginToken(argToken) {
  let token = String(argToken || "").trim();
  if (token === "-") {
    token = await readStdinTrimmed();
  } else if (token) {
    console.error("Ogohlantirish: tokenni buyruq argumentida berish shell tarixida ko'rinishi mumkin. Xavfsizroq: altb login-token  (yoki: altb login-token -)");
  } else {
    console.log("ALTB hisob tokenini kiriting.");
    console.log("Tokenni ALTB desktop ilovasi (Sozlamalar/Account) dan olishingiz mumkin.");
    console.log("Token faqat shu kompyuterda saqlanadi: " + configPath() + "\n");
    token = String(await promptLine("Token: ")).trim();
  }
  if (!token) {
    console.error("Token bo'sh. Bekor qilindi.");
    process.exit(1);
  }
  if (token.length < 16 || token.length > 4096 || /\s/.test(token)) {
    console.error("Token noto'g'ri ko'rinadi. Qayta tekshirib kiriting.");
    process.exit(1);
  }
  saveConfig({ token });
  console.log("Token saqlandi. Endi: altb https 8000");
}

async function runLogout() {
  const cfg = loadConfig();
  if (!cfg.token && !process.env.ALTB_TOKEN) {
    console.log("Token saqlanmagan.");
    return;
  }
  delete cfg.token;
  const dir = getConfigDir();
  fs.mkdirSync(dir, { recursive: true });
  const target = configPath();
  const tmp = path.join(dir, `.config.${process.pid}.${Date.now()}.tmp`);
  try {
    fs.writeFileSync(tmp, JSON.stringify(cfg, null, 2) + "\n", { mode: 0o600 });
    try { fs.chmodSync(tmp, 0o600); } catch (e) {}
    fs.renameSync(tmp, target);
    try { fs.chmodSync(target, 0o600); } catch (e) {}
  } catch (e) {
    try { fs.unlinkSync(tmp); } catch (_) {}
    throw e;
  }
  if (process.env.ALTB_TOKEN) {
    console.log("Lokal token o'chirildi. Eslatma: ALTB_TOKEN env o'zgaruvchisi hali ham o'rnatilgan.");
  } else {
    console.log("Token o'chirildi.");
  }
}

// -----------------------------------------------------------------
// altb https <port>  (ALTB relay + *.altb.bbroot.com)
// -----------------------------------------------------------------
function getWsClient() {
  try {
    return require("ws");
  } catch (e) {
    console.error("`ws` paketi topilmadi.");
    console.error("altb-cli papkasida buni ishga tushiring: npm install");
    console.error("Yoki global o'rnatishda: npm install -g ws");
    process.exit(1);
  }
}

async function askSubdomain(relayDomain, preset) {
  let name = normalizeSubdomain(preset, relayDomain);
  while (true) {
    if (!name) {
      const answer = await promptLine(`Nom yozing (masalan: myapp): `);
      name = normalizeSubdomain(answer, relayDomain);
    }
    if (!name) {
      console.log("Nom bo'sh bo'lishi mumkin emas.");
      continue;
    }
    if (!isValidSubdomain(name)) {
      console.log("Nom noto'g'ri. 3-30 ta belgi: kichik harf, raqam yoki '-' (boshida/oxirida '-' bo'lmasin).");
      name = "";
      continue;
    }
    return name;
  }
}

async function runHttps(port, nameArg, relayDomainArg) {
  if (!isValidPort(port)) {
    console.error("Usage: altb https <port> (port must be 1-65535)");
    process.exit(1);
  }
  const token = getToken();
  if (!token) {
    console.error("Avval login qiling: altb login-token");
    console.error("Keyin qayta urinib ko'ring: altb https " + port);
    process.exit(1);
  }

  const relayDomain = String(relayDomainArg || DEFAULT_RELAY_DOMAIN).trim().toLowerCase() || DEFAULT_RELAY_DOMAIN;
  const relayWsUrl = isAllowedRelayUrl(DEFAULT_RELAY_URL) ? DEFAULT_RELAY_URL : "wss://altb-relay.onrender.com/connect";

  let requested = normalizeSubdomain(nameArg || "", relayDomain);
  if (requested && !isValidSubdomain(requested)) {
    console.error("Noto'g'ri nom: " + requested);
    console.error("3-30 ta belgi: kichik harf, raqam yoki '-' (boshida/oxirida '-' bo'lmasin).");
    process.exit(1);
  }
  if (!requested) {
    requested = await askSubdomain(relayDomain, "");
  }

  const WebSocket = getWsClient();
  console.log(`\nLocal server: http://localhost:${port}`);
  console.log(`URL: https://${requested}.${relayDomain}`);
  console.log("Tekshirilmoqda...\n");

  await startRelayTunnel({
    WebSocket,
    relayWsUrl,
    relayDomain,
    token,
    port: Number(port),
    subdomain: requested,
  });
}

function startRelayTunnel({ WebSocket, relayWsUrl, relayDomain, token, port, subdomain }) {
  return new Promise((resolve) => {
    let ws = null;
    let stopped = false;
    let registered = false;
    let retryingName = false;
    let pingTimer = null;
    let lastPongAt = Date.now();
    let name = subdomain;

    const cleanup = () => {
      if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
      try { if (ws && ws.readyState === WebSocket.OPEN) ws.close(); } catch (e) {}
    };

    const stop = (code = 0) => {
      if (stopped) return;
      stopped = true;
      cleanup();
      process.exit(code);
    };

    process.on("SIGINT", () => {
      console.log("\nTunnel to'xtatilmoqda...");
      stop(0);
    });

    function connect() {
      ws = new WebSocket(relayWsUrl);

      ws.on("open", () => {
        lastPongAt = Date.now();
        ws.send(JSON.stringify({
          type: "register",
          token,
          subdomain: name,
          customDomain: "",
          domain: relayDomain,
        }));
      });

      ws.on("message", async (raw) => {
        let msg;
        try { msg = JSON.parse(raw.toString()); } catch (e) { return; }
        if (!msg || typeof msg !== "object" || Array.isArray(msg)) return;

        if (msg.type === "pong") { lastPongAt = Date.now(); return; }

        if (msg.type === "registering") {
          console.log("Server tayyorlanmoqda...");
          return;
        }

        if (msg.type === "register-error") {
          const code = String(msg.code || "");
          const err = String(msg.error || "Xatolik yuz berdi.");
          console.error("Xato: " + err);
          const canRetryName = ["taken", "invalid_name", "reserved", "blocked", "name_limit", "invalid_domain", "invalid_suffix", "suspended"].includes(code);
          if (!registered && canRetryName) {
            const suggestions = Array.isArray(msg.suggestions) ? msg.suggestions.filter((s) => typeof s === "string") : [];
            if (suggestions.length) console.log("Bo'sh takliflar: " + suggestions.slice(0, 5).join(", "));
            retryingName = true;
            try { ws.close(); } catch (e) {}
            name = await askSubdomain(relayDomain, "");
            console.log(`URL: https://${name}.${relayDomain}`);
            console.log("Tekshirilmoqda...\n");
            retryingName = false;
            if (!stopped) connect();
            return;
          }
          if (code === "invalid_token" || code === "banned" || code === "trial_ended") {
            console.error("Qayta login qiling: altb login-token");
          }
          stop(1);
          return;
        }

        if (msg.type === "registered") {
          registered = true;
          lastPongAt = Date.now();
          const publicUrl = msg.url || (msg.isCustomDomain ? `https://${msg.subdomain}` : `https://${msg.subdomain}.${msg.domain || relayDomain}`);
          console.log("Tayyor!");
          console.log("Public URL: " + publicUrl);
          console.log("Local:      http://localhost:" + port);
          console.log("\nCtrl+C bilan to'xtatasiz.\n");

          if (pingTimer) clearInterval(pingTimer);
          pingTimer = setInterval(() => {
            if (!ws || ws.readyState !== WebSocket.OPEN) return;
            if (Date.now() - lastPongAt > 65000) {
              try { ws.terminate(); } catch (e) {}
              return;
            }
            try { ws.send(JSON.stringify({ type: "ping" })); } catch (e) {}
          }, 25000);
          return;
        }

        if (msg.type === "http-request") {
          handleRelayHttpRequest(ws, msg, port);
          return;
        }

        if (msg.type === "suspended") {
          console.error("Tunnel to'xtatildi: " + (msg.error || "suspended"));
          stop(1);
        }
      });

      ws.on("close", () => {
        if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
        if (stopped || retryingName) return;
        if (!registered) {
          console.error("Relay bilan aloqa uzildi. Qayta urinib ko'ring.");
          stop(1);
          return;
        }
        console.log("Aloqa uzildi. Qayta ulanmoqda...");
        setTimeout(() => { if (!stopped) connect(); }, 2000);
      });

      ws.on("error", (err) => {
        if (!registered && !retryingName) {
          console.error("Relay xatosi: " + (err && err.message ? err.message : String(err)));
        }
      });
    }

    connect();
  });
}

function handleRelayHttpRequest(ws, msg, localPort) {
  const WebSocket = getWsClient();
  let body = Buffer.alloc(0);
  try { body = Buffer.from(msg.body || "", "base64"); } catch (e) { body = Buffer.alloc(0); }
  const headers = { ...(msg.headers || {}) };
  // Host/length ni local serverga moslab yuboramiz
  headers.host = `127.0.0.1:${localPort}`;
  delete headers["content-length"];
  if (body.length) headers["content-length"] = String(body.length);

  const req = http.request({
    hostname: "127.0.0.1",
    port: localPort,
    path: msg.path || "/",
    method: msg.method || "GET",
    headers,
  }, (res) => {
    const chunks = [];
    let size = 0;
    const MAX = 20 * 1024 * 1024;
    res.on("data", (c) => {
      size += c.length;
      if (size <= MAX) chunks.push(c);
    });
    res.on("end", () => {
      if (ws.readyState !== WebSocket.OPEN) return;
      const out = Buffer.concat(chunks);
      const capped = size > MAX;
      ws.send(JSON.stringify({
        type: "http-response",
        id: msg.id,
        status: capped ? 502 : (res.statusCode || 502),
        headers: capped ? { "content-type": "text/plain; charset=utf-8" } : (res.headers || {}),
        body: (capped ? Buffer.from("Response too large for ALTB CLI tunnel") : out).toString("base64"),
      }));
    });
  });

  req.on("error", () => {
    if (ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({
      type: "http-response",
      id: msg.id,
      status: 502,
      headers: { "content-type": "text/plain; charset=utf-8" },
      body: Buffer.from("ALTB CLI: local serverga ulanib bo'lmadi (http://localhost:" + localPort + ")").toString("base64"),
    }));
  });

  req.end(body);
}

// -----------------------------------------------------------------
// altb login
// -----------------------------------------------------------------
async function runLogin() {
  const binPath = await ensureCloudflared();
  const configDir = getConfigDir();
  const certPath = path.join(configDir, "cert.pem");

  console.log("Opening browser to connect your Cloudflare account...\n");

  const proc = spawn(binPath, ["tunnel", "--config", path.join(configDir, "config.yml"), "login"], {
    env: { ...process.env, TUNNEL_ORIGIN_CERT: certPath },
    stdio: "inherit",
  });

  proc.on("exit", () => {
    if (fs.existsSync(certPath)) {
      console.log("\nConnected. You can now use 'altb http <port> --domain=<yourdomain>'.");
    } else {
      console.log("\nLogin wasn't completed. Try again.");
    }
  });
}

// -----------------------------------------------------------------
// Entry point
// -----------------------------------------------------------------
const args = process.argv.slice(2);
const jsonMode = args.includes("--json");
const positional = args.filter((a) => a !== "--json");
const command = positional[0];

if (!command || command === "--help" || command === "-h") {
  printHelp();
} else if (command === "--version" || command === "-v") {
  console.log(`altb v${VERSION}`);
} else if (command === "login") {
  runLogin();
} else if (command === "login-token") {
  runLoginToken(args[1] || "");
} else if (command === "status") {
  process.exitCode = runStatus(jsonMode);
} else if (command === "doctor") {
  runDoctor(positional[1], jsonMode).then((code) => { process.exitCode = code; });
} else if (command === "logout") {
  runLogout();
} else if (command === "http") {
  const port = args[1];
  const domainArg = args.find((a) => a.startsWith("--domain="));
  const domain = domainArg ? domainArg.slice("--domain=".length) : null;
  runHttp(port, domain);
} else if (command === "https" || command === "share") {
  const port = args[1];
  const nameArg = args.find((a) => a.startsWith("--name="));
  const domainArg = args.find((a) => a.startsWith("--relay-domain="));
  const name = nameArg ? nameArg.slice("--name=".length) : (args[2] && !args[2].startsWith("--") ? args[2] : "");
  const relayDomain = domainArg ? domainArg.slice("--relay-domain=".length) : DEFAULT_RELAY_DOMAIN;
  runHttps(port, name, relayDomain);
} else {
  console.error(`Unknown command: ${command}\n`);
  printHelp();
  process.exit(1);
}
