/**
 * jprq — Electron main process
 * ---------------------------------------------------------------
 * Bu fayl haqiqiy ishlaydi: cloudflared'ni topadi (yoki avtomatik
 * yuklab oladi), berilgan portga tunnel ochadi, va haqiqiy public
 * URL'ni renderer'ga qaytaradi.
 */

const { app, BrowserWindow, ipcMain, shell, dialog, Tray, Menu, nativeImage, globalShortcut, clipboard, safeStorage } = require("electron");
const { spawn } = require("child_process");
const path = require("path");
const fs = require("fs");
const https = require("https");
const http = require("http");
const net = require("net");
const dns = require("dns");
const httpProxy = require("http-proxy");
const Store = require("electron-store");
const { autoUpdater } = require("electron-updater");

const store = new Store();

// Maxfiy qiymatlar (token, litsenziya kaliti) OS darajasida shifrlanadi.
// Eski ochiq matn qiymatlar avtomatik tarzda shifrliga o'tkaziladi.
function getSecret(key) {
  const enc = store.get(key + "Enc");
  if (enc) {
    try { return safeStorage.decryptString(Buffer.from(enc, "base64")); }
    catch (e) { return ""; }
  }
  const plain = store.get(key, "") || "";
  // Eski ochiq matnni avtomatik shifrlab, plaintext nusxani o'chiramiz.
  if (plain && safeStorage && safeStorage.isEncryptionAvailable()) {
    try {
      store.set(key + "Enc", safeStorage.encryptString(String(plain)).toString("base64"));
      store.delete(key);
    } catch (e) { /* ignore */ }
  }
  return plain;
}
function setSecret(key, value) {
  if (!value) { deleteSecret(key); return; }
  if (safeStorage && safeStorage.isEncryptionAvailable()) {
    store.set(key + "Enc", safeStorage.encryptString(String(value)).toString("base64"));
    store.delete(key);
  } else {
    store.set(key, String(value));
  }
}
function deleteSecret(key) {
  store.delete(key + "Enc");
  store.delete(key);
}

// -----------------------------------------------------------------
// IPC XAVFSIZ RO'YXATDAN O'TKAZISH
// Bir xil kanal ikki marta ro'yxatdan o'tkazilsa, Electron butun ilovani
// ishga tushirmay qo'yadi ("Attempted to register a second handler").
// Shu sabab avval eski handlerni olib tashlab, keyin yangisini qo'shamiz.
// -----------------------------------------------------------------
function senderAllowed(event) {
  try {
    const frame = event.senderFrame;
    const raw = frame ? frame.url : (event.sender ? event.sender.getURL() : "");
    if (!raw) return false;
    const u = new URL(raw);
    // Faqat o'z renderer'imiz (file://.../renderer/index.html) imtiyozli IPC'ni chaqira oladi.
    if (u.protocol === "file:")
      return u.pathname.replace(/\\/g, "/").toLowerCase().endsWith("/renderer/index.html");
    // Dev rejimida lokal dev server ham ruxsat etiladi.
    if (!app.isPackaged && (u.protocol === "http:" || u.protocol === "https:"))
      return ["localhost", "127.0.0.1"].includes(u.hostname);
    return false;
  } catch (e) { return false; }
}

function handle(channel, listener) {
  try { ipcMain.removeHandler(channel); } catch (e) { /* handler yo'q edi */ }
  ipcMain.handle(channel, (event, ...args) => {
    if (!senderAllowed(event)) throw new Error("Forbidden IPC sender");
    return listener(event, ...args);
  });
}

// -----------------------------------------------------------------
// XATO JURNALI (crash reporting) — mahalliy fayl, foydalanuvchi maxfiyligi
// buzilmasin deb, hech narsa avtomatik tashqariga yuborilmaydi. Muammo
// bo'lganda foydalanuvchi shu faylni sizga yuborishi mumkin.
// -----------------------------------------------------------------
function getLogFilePath() {
  const logsDir = path.join(app.getPath("userData"), "logs");
  fs.mkdirSync(logsDir, { recursive: true });
  return path.join(logsDir, "error.log");
}

function logError(source, err) {
  try {
    const line = `[${new Date().toISOString()}] [${source}] ${err && err.stack ? err.stack : err}\n`;
    fs.appendFileSync(getLogFilePath(), line, "utf-8");
  } catch (e) {
    // Jurnalning o'zi ishlamasa ham, ilova umuman ishlamay qolmasligi kerak
    console.error("Failed to write error log:", e);
  }
}

process.on("uncaughtException", (err) => {
  logError("main-uncaughtException", err);
});

process.on("unhandledRejection", (reason) => {
  logError("main-unhandledRejection", reason);
});
const runningTunnels = new Map(); // tunnelId -> { proc, port, url, proxyServer, protection, requests }

let mainWindow;

// -----------------------------------------------------------------
// LITSENZIYA — Free / Pro / Team
// -----------------------------------------------------------------
// Backend URL'ni o'zgartiring: hozircha mahalliy server (localhost:8000).
// Backend'ni Render/Railway'ga chiqarganingizda shu manzilni yangilang.
// Backend manzili. Ilova ishga tushganda repo'dagi site-config.json dan yangilanadi —
// tunnel URL o'zgarsa ilovani qayta build qilish shart emas.
// Ishlab chiqishda muhit o'zgaruvchisi bilan almashtirish mumkin:
//   ALTB_API_BASE=http://localhost:8000/api
const DEFAULT_API_BASE = "https://altb-backend.onrender.com/api";
const REMOTE_CONFIG_URL = "https://raw.githubusercontent.com/turdimurodovbehruz2012-code/altb/main/site-config.json";
let remoteApiBase = null;
let remoteRelayUrl = null;
let remoteRelayDomain = null;
let remoteConfigCache = null;
function remoteConfigCacheFile() {
  try { return path.join(app.getPath("userData"), "remote-config.json"); } catch (e) { return null; }
}
function loadRemoteConfigCache() {
  try {
    const file = remoteConfigCacheFile();
    if (!file) return null;
    remoteConfigCache = JSON.parse(fs.readFileSync(file, "utf8"));
    return remoteConfigCache;
  } catch (e) { return null; }
}
function saveRemoteConfigCache(obj) {
  try {
    const file = remoteConfigCacheFile();
    if (!file) return;
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(obj), "utf8");
  } catch (e) {}
}
function apiBase() {
  const envBase = process.env.ALTB_API_BASE;
  if (envBase) {
    try { const u = new URL(envBase); if (["altb-backend.onrender.com", "localhost", "127.0.0.1"].includes(u.hostname.toLowerCase())) return envBase.replace(/\/+$/, ""); } catch (e) {}
  }
  if (!remoteApiBase) {
    const cached = (remoteConfigCache || loadRemoteConfigCache() || {}).api_base;
    if (cached && typeof cached === "string") {
      try { const u = new URL(cached); if (["altb-backend.onrender.com", "localhost", "127.0.0.1"].includes(u.hostname.toLowerCase())) remoteApiBase = cached.replace(/\/+$/, ""); } catch (e) {}
    }
  }
  return (remoteApiBase || DEFAULT_API_BASE).replace(/\/+$/, "");
}
async function loadRemoteConfig() {
  try {
    const res = await fetch(REMOTE_CONFIG_URL + "?t=" + Date.now(), {
      cache: "no-store",
      signal: AbortSignal.timeout(6000),
    });
    if (!res.ok) return;
    const j = await res.json();
    if (j && typeof j.api_base === "string" && /^https:\/\//.test(j.api_base)) {
      try {
        const u = new URL(j.api_base);
        if (["altb-backend.onrender.com", "localhost", "127.0.0.1"].includes(u.hostname.toLowerCase())) {
          remoteApiBase = j.api_base.replace(/\/+$/, "");
          remoteConfigCache = { ...(remoteConfigCache || {}), api_base: remoteApiBase };
          saveRemoteConfigCache(remoteConfigCache);
        }
      } catch (e) { /* ignore */ }
    }
    // Relay manzilini build qilmasdan almashtirish imkoniyati (bulutga ko'chganda kerak).
    if (j && typeof j.relay_url === "string" && isAllowedRelayUrl(j.relay_url)) {
      remoteRelayUrl = j.relay_url.trim();
      remoteConfigCache = { ...(remoteConfigCache || {}), relayUrl: remoteRelayUrl };
      saveRemoteConfigCache(remoteConfigCache);
    }
    if (j && typeof j.relay_domain === "string" && /^[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$/i.test(j.relay_domain)) {
      remoteRelayDomain = j.relay_domain.toLowerCase();
      remoteConfigCache = { ...(remoteConfigCache || {}), relayDomain: remoteRelayDomain };
      saveRemoteConfigCache(remoteConfigCache);
    }
  } catch (e) { /* offline: cache yoki default ishlatiladi */ }
}

const PLAN_LIMITS = { free: 1, pro: 4, team: 9999 };

function freeLicense() {
  return { plan: "free", tunnelLimit: PLAN_LIMITS.free, key: null, expiresAt: null };
}

// Muddati o'tgan litsenziya Free hisoblanadi. Avval muddat umuman tekshirilmas edi:
// 30 kunlik obuna abadiy Pro bo'lib qolardi. Saqlangan yozuv o'chirilmaydi.
function getLicenseState() {
  let lic = null;
  const enc = store.get("licenseEnc");
  if (enc) {
    try { lic = JSON.parse(safeStorage.decryptString(Buffer.from(enc, "base64"))); } catch (e) { lic = null; }
  }
  if (!lic || typeof lic !== "object" || Array.isArray(lic)) lic = null;
  if (!lic) lic = store.get("license") || freeLicense();
  if (!lic || typeof lic !== "object" || Array.isArray(lic)) lic = freeLicense();
  if (lic.plan !== "free" && lic.expiresAt && Date.parse(lic.expiresAt) <= Date.now()) {
    return { ...freeLicense(), key: lic.key || null, expiresAt: lic.expiresAt, expired: true };
  }
  return lic;
}
function saveLicenseState(lic) {
  if (!lic) { store.delete("license"); store.delete("licenseEnc"); return; }
  if (safeStorage && safeStorage.isEncryptionAvailable()) {
    store.set("licenseEnc", safeStorage.encryptString(JSON.stringify(lic)).toString("base64"));
    store.delete("license");
  } else {
    store.set("license", lic);
  }
}

function getDeviceId() {
  let id = store.get("deviceId");
  if (!id) { id = require("crypto").randomUUID(); store.set("deviceId", id); }
  return id;
}

function httpPostJson(urlStr, bodyObj, timeoutMs = 75000) {
  return new Promise((resolve, reject) => {
    const url = new URL(urlStr);
    const isHttps = url.protocol === "https:";
    const lib = isHttps ? https : http;
    const data = JSON.stringify(bodyObj);

    const req = lib.request(
      {
        hostname: url.hostname,
        port: url.port || (isHttps ? 443 : 80),
        path: url.pathname,
        method: "POST",
        headers: { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(data) },
      },
      (res) => {
        let raw = "";
        res.on("data", (chunk) => (raw += chunk));
        res.on("end", () => {
          try {
            resolve({ status: res.statusCode, body: JSON.parse(raw) });
          } catch (e) {
            // Render bepul tarifida uxlab turgan server uyg'onayotganda HTML 5xx sahifa qaytaradi
            reject(new Error(res.statusCode >= 500
              ? `The server is starting up or unavailable (HTTP ${res.statusCode}). Try again in a minute.`
              : "Invalid server response"));
          }
        });
      }
    );
    // Server uyg'onayotganda ulanish jim turadi — cheksiz kutib qolmaslik uchun
    req.setTimeout(timeoutMs, () => {
      req.destroy(new Error("The server took too long to respond. It may be waking up — try again in a moment."));
    });
    req.on("error", reject);
    req.write(data);
    req.end();
  });
}

handle("get-license-status", () => getLicenseState());

handle("activate-license", async (event, { key }) => {
  const deviceId = getDeviceId();

  try {
    const { status, body } = await httpPostJson(`${apiBase()}/license/activate/`, {
      key,
      device_id: deviceId,
    });

    if (status !== 200) {
      return { ok: false, error: body.error || "Couldn't activate the license." };
    }

    const licenseState = {
      source: "key",
      plan: body.plan,
      tunnelLimit: body.tunnel_limit,
      key,
      expiresAt: body.expires_at,
    };
    saveLicenseState(licenseState);
    return { ok: true, license: licenseState };
  } catch (err) {
    return { ok: false, error: "Couldn't reach the server: " + err.message };
  }
});

// -----------------------------------------------------------------
// GOOGLE ORQALI KIRISH — PKCE bilan, tizim brauzeri orqali (ilova ichida emas)
// -----------------------------------------------------------------
// Kalitlar repo'ga commit qilinmaydi (GitHub push protection bloklaydi).
// Build vaqtida `google-config.json` ilova ichiga (asar'ga) qo'shiladi;
// muhit o'zgaruvchilari bilan ham almashtirish mumkin.
let GOOGLE_CLIENT_ID = "YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com";
try {
  // Paketga faqat public client_id kiritiladi. Secret hech qachon config'dan o'qilmaydi.
  const googleCfg = JSON.parse(fs.readFileSync(path.join(__dirname, "google-config.json"), "utf8"));
  if (googleCfg.client_id) GOOGLE_CLIENT_ID = googleCfg.client_id;
} catch (_) { /* google-config.json yo'q — Google kirish o'chirilgan */ }
if (process.env.ALTB_GOOGLE_CLIENT_ID) GOOGLE_CLIENT_ID = process.env.ALTB_GOOGLE_CLIENT_ID;

function base64url(buf) {
  return buf.toString("base64").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

handle("google-login", async () => {
  if (GOOGLE_CLIENT_ID.startsWith("YOUR_")) {
    throw new Error("Google sign-in isn't configured yet. Add GOOGLE_CLIENT_ID in main.js (see README).");
  }

  const crypto = require("crypto");
  const verifier = base64url(crypto.randomBytes(32));
  const challenge = base64url(crypto.createHash("sha256").update(verifier).digest());

  // Mahalliy, vaqtinchalik server — Google shu yerga qaytaradi
  const server = http.createServer();
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = server.address().port;
  const redirectUri = `http://127.0.0.1:${port}/callback`;
  const oauthState = base64url(crypto.randomBytes(24));

  const authUrl =
    "https://accounts.google.com/o/oauth2/v2/auth?" +
    new URLSearchParams({
      client_id: GOOGLE_CLIENT_ID,
      redirect_uri: redirectUri,
      response_type: "code",
      scope: "openid email profile",
      code_challenge: challenge,
      code_challenge_method: "S256",
      state: oauthState,
      prompt: "select_account",
    }).toString();

  safeOpenExternal(authUrl);

  const code = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      try { server.close(); } catch (e) {}
      reject(new Error("Timed out waiting for Google sign-in."));
    }, 120000);

    server.on("request", (req, res) => {
      const url = new URL(req.url, redirectUri);
      if (url.pathname !== "/callback") {
        res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
        res.end("Not found");
        return;
      }
      const err = url.searchParams.get("error");
      const code = url.searchParams.get("code");
      const gotState = url.searchParams.get("state") || "";
      clearTimeout(timeout);
      try { server.close(); } catch (e) {}

      if (!gotState || gotState !== oauthState) {
        res.writeHead(400, { "Content-Type": "text/html; charset=utf-8" });
        res.end("<h2>Sign-in failed.</h2><p>Security check failed. Please return to ALTB and try again.</p>");
        reject(new Error("Google sign-in security check failed."));
        return;
      }
      if (err) {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end("<h2>Sign-in cancelled.</h2><p>You can close this tab and return to ALTB.</p>");
        reject(new Error("Google sign-in was cancelled."));
        return;
      }
      if (!code) {
        res.writeHead(400, { "Content-Type": "text/html; charset=utf-8" });
        res.end("<h2>Sign-in failed.</h2><p>Missing authorization code. Please try again.</p>");
        reject(new Error("Google sign-in did not return a code."));
        return;
      }

      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      res.end("<h2>Signed in!</h2><p>You can close this tab and return to ALTB.</p>");
      resolve(code);
    });
  });

  // Kodni token'ga almashtiramiz — PKCE verifier bilan tasdiqlanadi
  const tokenParams = {
    client_id: GOOGLE_CLIENT_ID,
    code,
    code_verifier: verifier,
    grant_type: "authorization_code",
    redirect_uri: redirectUri,
  };
  // Public desktop OAuth client: PKCE bilan ishlaydi, secret paketga kiritilmaydi.
  const tokenBody = new URLSearchParams(tokenParams).toString();

  const tokenRes = await new Promise((resolve, reject) => {
    const req = https.request(
      { hostname: "oauth2.googleapis.com", path: "/token", method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded", "Content-Length": Buffer.byteLength(tokenBody) } },
      (res) => {
        let data = "";
        res.on("data", (c) => (data += c));
        res.on("end", () => { try { resolve(JSON.parse(data)); } catch (e) { reject(e); } });
      }
    );
    req.on("error", reject);
    req.write(tokenBody);
    req.end();
  });

  if (!tokenRes.access_token) {
    const detail = tokenRes.error_description || tokenRes.error || "no access token";
    throw new Error("Google didn't return an access token: " + detail);
  }

  // Backend Google bilan MUSTAQIL tekshiradi
  const { status, body } = await httpPostJson(`${apiBase()}/auth/google/`, {
    access_token: tokenRes.access_token,
    referral_code: store.get("pendingReferralCode", ""),
  });
  if (status !== 200) throw new Error(body.error || "Sign-in failed.");

  store.set("accountEmail", body.email);
  setSecret("accountToken", body.token || "");
  store.set("accountName", body.name || "");
  store.set("accountPicture", body.picture || "");
  // Token'es renderer'ga qaytarilmaydi: XSS bo'lsa ham o'g'irlanib bo'lmaydi.
  const { token: _hiddenToken, ...safeBody } = body;
  return safeBody;
});

// -----------------------------------------------------------------
// GITHUB ORQALI KIRISH — device flow (Client Secret kerak emas)
// -----------------------------------------------------------------
// Foydalanuvchi brauzerda 8 belgili kodni tasdiqlaydi; ilova tokenni
// GitHub'dan oladi va backend uni GitHub'ning o'zidan tekshiradi.
let GITHUB_CLIENT_ID = "";
try {
  const githubCfg = JSON.parse(fs.readFileSync(path.join(__dirname, "github-config.json"), "utf8"));
  if (githubCfg.client_id) GITHUB_CLIENT_ID = githubCfg.client_id;
} catch (_) { /* github-config.json yo'q — GitHub kirish o'chirilgan */ }
if (process.env.ALTB_GITHUB_CLIENT_ID) GITHUB_CLIENT_ID = process.env.ALTB_GITHUB_CLIENT_ID;

let githubLoginGeneration = 0;

handle("auth-providers", () => ({
  github: !!GITHUB_CLIENT_ID && !GITHUB_CLIENT_ID.startsWith("YOUR_"),
}));

handle("github-login-cancel", () => {
  githubLoginGeneration += 1;
  return true;
});

async function githubPost(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const text = await res.text();
  try { return JSON.parse(text); } catch (e) { throw new Error("GitHub returned an unexpected response."); }
}

handle("github-login", async () => {
  if (!GITHUB_CLIENT_ID || GITHUB_CLIENT_ID.startsWith("YOUR_")) {
    throw new Error("GitHub sign-in isn't configured yet.");
  }
  const generation = ++githubLoginGeneration;

  const codeData = await githubPost("https://github.com/login/device/code", {
    client_id: GITHUB_CLIENT_ID,
    scope: "read:user user:email",
  });
  if (!codeData.device_code) {
    throw new Error(codeData.error_description || "GitHub didn't return a sign-in code.");
  }

  const userCode = String(codeData.user_code || "");
  const rawVerificationUri = String(codeData.verification_uri || "https://github.com/login/device");
  let verificationUri = "https://github.com/login/device";
  try {
    const parsed = new URL(rawVerificationUri);
    if (parsed.protocol === "https:" && parsed.hostname.toLowerCase() === "github.com" && parsed.pathname === "/login/device") {
      verificationUri = parsed.toString();
    }
  } catch (e) { /* fallback default ishlatiladi */ }
  try { clipboard.writeText(userCode); } catch (e) { /* clipboard yo'q — kod ekranda ko'rinadi */ }

  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send("github-code", {
      userCode,
      verificationUri,
      expiresIn: codeData.expires_in || 900,
    });
  }
  safeOpenExternal(verificationUri);

  const deadline = Date.now() + (codeData.expires_in || 900) * 1000;
  let interval = Math.max(5, Number(codeData.interval) || 5) * 1000;

  let accessToken = "";
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, interval));
    if (generation !== githubLoginGeneration) throw new Error("GitHub sign-in was cancelled.");

    const tokenData = await githubPost("https://github.com/login/oauth/access_token", {
      client_id: GITHUB_CLIENT_ID,
      device_code: codeData.device_code,
      grant_type: "urn:ietf:params:oauth:grant-type:device_code",
    });

    if (tokenData.access_token) { accessToken = tokenData.access_token; break; }
    if (tokenData.error === "authorization_pending") continue;
    if (tokenData.error === "slow_down") { interval += 5000; continue; }
    if (tokenData.error === "expired_token") throw new Error("The GitHub code expired. Please try again.");
    if (tokenData.error === "access_denied") throw new Error("GitHub sign-in was cancelled.");
    throw new Error(tokenData.error_description || tokenData.error || "GitHub sign-in failed.");
  }
  if (!accessToken) throw new Error("Timed out waiting for GitHub sign-in.");

  // Backend tokenni GitHub'ning o'zidan tekshiradi
  const { status, body } = await httpPostJson(`${apiBase()}/auth/github/`, {
    access_token: accessToken,
    referral_code: store.get("pendingReferralCode", ""),
  });
  if (status !== 200) throw new Error(body.error || "Sign-in failed.");

  store.set("accountEmail", body.email);
  setSecret("accountToken", body.token || "");
  store.set("accountName", body.name || "");
  store.set("accountPicture", body.picture || "");
  // Token'es renderer'ga qaytarilmaydi: XSS bo'lsa ham o'g'irlanib bo'lmaydi.
  const { token: _hiddenToken, ...safeBody } = body;
  return safeBody;
});

// -----------------------------------------------------------------
// LITSENZIYA HISOBGA BOG'LANGAN — kalit ko'chirib qo'yish shart emas
// -----------------------------------------------------------------
const LICENSE_RANK = { free: 0, pro: 1, team: 2 };

// Lokal (kalit bilan) va hisobdagi litsenziyadan yaxshisini tanlaydi
function pickBetterLicense(local, remote) {
  const localValid = local && local.plan !== "free" && local.expiresAt && Date.parse(local.expiresAt) > Date.now();
  if (!localValid) return remote;
  const a = LICENSE_RANK[remote.plan] || 0, b = LICENSE_RANK[local.plan] || 0;
  if (a !== b) return a > b ? remote : local;
  return Date.parse(remote.expiresAt) >= Date.parse(local.expiresAt) ? remote : local;
}

function signOutLocal() {
  deleteSecret("accountToken");
  store.delete("accountEmail");
  store.delete("accountName");
  store.delete("accountPicture");
  // Umumiy kompyuterda chiqib ketgan odamning Pro'si qolib ketmasin (kalitli litsenziya qoladi)
  const lic = getLicenseState();
  if (lic && lic.source === "account") saveLicenseState(freeLicense());
}

async function syncLicenseFromAccount() {
  const token = getSecret("accountToken");
  if (!token) return { synced: false, reason: "no-token" };

  let res;
  try {
    res = await httpPostJson(`${apiBase()}/license/mine/`, { token });
  } catch (err) {
    return { synced: false, offline: true, error: err.message };   // offline: mavjud litsenziya qoladi
  }

  if (res.status === 401) {                                         // sessiya muddati tugagan / soxta
    signOutLocal();
    return { synced: false, reauth: true };
  }
  if (res.status !== 200) return { synced: false, error: (res.body && res.body.error) || "Server error" };

  if (res.body.token) setSecret("accountToken", res.body.token);    // sessiya yangilanadi

  const before = getLicenseState();
  const remote = res.body.license;
  const local = getLicenseState();

  if (remote) {
    const incoming = { source: "account", plan: remote.plan, tunnelLimit: remote.tunnel_limit, key: remote.key, expiresAt: remote.expires_at };
    saveLicenseState(pickBetterLicense(local, incoming));
  } else if (local && local.source === "account") {
    saveLicenseState(freeLicense());                            // admin bekor qilgan / muddati tugagan
  }

  const after = getLicenseState();
  return { synced: true, plan: after.plan, changed: before.plan !== after.plan || before.key !== after.key };
}

handle("sync-license", () => syncLicenseFromAccount());

// -----------------------------------------------------------------
// SOZLAMALAR — haqiqatan ishlaydigan ikkita tugma
// -----------------------------------------------------------------
function getPrefs() {
  return {
    autoUpdate: store.get("autoUpdate", true) !== false,
    launchAtLogin: !!store.get("launchAtLogin", false),
    loginSupported: process.platform !== "linux",      // Electron Linux'da buni qo'llamaydi
  };
}

function setPref(key, value) {
  if (key === "autoUpdate") { store.set("autoUpdate", !!value); return true; }
  if (key === "launchAtLogin") {
    store.set("launchAtLogin", !!value);
    // dev rejimida (npm start) electron.exe ni ishga tushirish ro'yxatiga qo'shmaymiz
    if (app.isPackaged) app.setLoginItemSettings({ openAtLogin: !!value });
    return true;
  }
  return false;                                         // noma'lum kalit: hech narsa saqlanmaydi
}

handle("get-prefs", () => getPrefs());
handle("set-pref", (event, { key, value }) => setPref(key, value));

handle("get-account", () => ({
  email: store.get("accountEmail", null),
  name: store.get("accountName", ""),
  picture: store.get("accountPicture", ""),
}));

// CLI (A varianti) uchun: token renderer'ga qaytarilmaydi, bevosita clipboard'ga nusxalanadi.
handle("copy-cli-token", () => {
  const token = String(getSecret("accountToken") || "").trim();
  if (!token) return { ok: false, error: "Sign in first." };
  try {
    clipboard.writeText(token);
    return { ok: true };
  } catch (err) {
    return { ok: false, error: err.message || "Couldn't copy token." };
  }
});

handle("sign-out", () => {
  signOutLocal();
  return true;
});

// -----------------------------------------------------------------
// DIAGNOSTIKA — versiya, yangilanishni qo'lda tekshirish, ulanish testi
// -----------------------------------------------------------------
async function pingUrl(url, timeoutMs) {
  const started = Date.now();
  try {
    const res = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(timeoutMs) });
    return { ok: res.ok, status: res.status, ms: Date.now() - started };
  } catch (err) {
    return { ok: false, ms: Date.now() - started, error: err.message };
  }
}

function relayHealthUrl() {
  try {
    const u = new URL(relayUrl());
    return `${u.protocol === "wss:" ? "https:" : "http:"}//${u.host}/_health`;
  } catch (e) {
    return "";
  }
}

handle("get-app-version", () => app.getVersion());

handle("check-for-updates", async () => {
  if (!app.isPackaged) return { ok: false, error: "Update checks work in the installed app only." };
  try {
    const result = await autoUpdater.checkForUpdates();
    const version = result && result.updateInfo ? result.updateInfo.version : null;
    return { ok: true, version };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

handle("test-connection", async () => {
  const backend = await pingUrl(`${apiBase()}/health/`, 20000);
  const healthUrl = relayHealthUrl();
  const relay = healthUrl
    ? await pingUrl(healthUrl, 20000)
    : { ok: false, error: "Invalid relay URL" };

  return { backend, relay, apiBase: apiBase(), relayUrl: relayUrl() };
});

// -----------------------------------------------------------------
// TO'LIQ DIAGNOSTIKA — bitta tugmada server, relay, DNS, HTTPS va port.
// Muammo bo'lganda foydalanuvchi "Copy report" bilan natijani yuborishi mumkin.
// -----------------------------------------------------------------

function diagTcp(host, port, timeoutMs = 1500) {
  return new Promise((resolve) => {
    const started = Date.now();
    let done = false;
    const socket = net.connect({ host, port });
    const finish = (ok, error) => {
      if (done) return;
      done = true;
      try { socket.destroy(); } catch (e) {}
      resolve({ ok, ms: Date.now() - started, ...(error ? { error } : {}) });
    };
    socket.setTimeout(timeoutMs);
    socket.once("connect", () => finish(true));
    socket.once("timeout", () => finish(false, `Nothing is listening on port ${port}.`));
    socket.once("error", (err) => finish(false, err.code === "ECONNREFUSED"
      ? `Nothing is listening on port ${port}.`
      : (err.message || String(err))));
  });
}

async function diagPublic(url, timeoutMs = 20000) {
  const started = Date.now();
  try {
    const res = await fetch(url, { cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(timeoutMs) });
    const ok = res.status < 500;
    return {
      ok, status: res.status, ms: Date.now() - started,
      detail: `HTTP ${res.status} · ${Date.now() - started} ms` + (ok ? "" : " — the tunnel is up but the local server didn't answer"),
    };
  } catch (err) {
    return { ok: false, ms: Date.now() - started, error: err.message };
  }
}

function diagWs(url, timeoutMs = 12000) {
  return new Promise((resolve) => {
    if (!WebSocket) { resolve({ ok: false, error: "Relay support isn't installed." }); return; }
    const started = Date.now();
    let settled = false;
    let ws = null;
    const done = (ok, error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      try { if (ws) ws.close(); } catch (e) {}
      resolve({ ok, ms: Date.now() - started, ...(error ? { error } : {}) });
    };
    const timer = setTimeout(() => done(false, "Timed out connecting to the relay."), timeoutMs);
    try { ws = new WebSocket(url); } catch (err) { done(false, err.message); return; }
    ws.on("open", () => done(true));
    ws.on("error", (err) => done(false, err.message));
    ws.on("close", () => done(false, "Relay closed the connection."));
  });
}

function isSafeDiagHost(value) {
  const host = String(value || "").trim().toLowerCase().replace(/\.+$/, "");
  if (!host || host.length > 253) return false;
  if (host.includes("/") || host.includes("\\") || host.includes("@") || host.includes("?") || host.includes("#")) return false;
  if (host === "localhost" || host.endsWith(".localhost") || host.endsWith(".local")) return false;
  // IPv6 literal
  if (host.startsWith("[") && host.endsWith("]")) {
    const inner = host.slice(1, -1).toLowerCase();
    if (inner === "::1" || inner.startsWith("fe80:") || inner.startsWith("fc") || inner.startsWith("fd")) return false;
    return /^[0-9a-f:]+$/.test(inner);
  }
  // IPv4 literal: faqat public ko'rinishga ruxsat (ichki/metadatani bloklaymiz)
  if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(host)) {
    const parts = host.split(".").map((n) => Number(n));
    if (parts.some((n) => n < 0 || n > 255)) return false;
    const [a, b] = parts;
    if (a === 10 || a === 127 || a === 0) return false;
    if (a === 169 && b === 254) return false;
    if (a === 172 && b >= 16 && b <= 31) return false;
    if (a === 192 && b === 168) return false;
    if (a === 100 && b >= 64 && b <= 127) return false;
    return true;
  }
  // DNS nomi: faqat harf/raqam/defis va nuqta
  if (!/^[a-z0-9.-]+$/.test(host)) return false;
  const labels = host.split(".");
  if (labels.length < 2) return false;
  return labels.every((l) => l && l.length <= 63 && !l.startsWith("-") && !l.endsWith("-"));
}

function diagDns(host) {
  return new Promise((resolve) => {
    const started = Date.now();
    Promise.allSettled([dns.promises.resolve4(host), dns.promises.resolveCname(host)]).then(([a, c]) => {
      const addresses = a.status === "fulfilled" ? a.value : [];
      const cname = c.status === "fulfilled" ? c.value : [];
      const ok = addresses.length > 0 || cname.length > 0;
      const parts = [];
      if (addresses.length) parts.push("A " + addresses.join(", "));
      if (cname.length) parts.push("CNAME " + cname.join(", "));
      resolve({
        ok, ms: Date.now() - started,
        detail: ok ? parts.join(" · ") : "No A/CNAME record found for " + host,
        ...(ok ? {} : { error: "No A/CNAME record found for " + host }),
      });
    }).catch((err) => resolve({ ok: false, ms: Date.now() - started, error: err.code || err.message }));
  });
}

handle("run-diagnostics", async (event, payload = {}) => {
  const port = Number(payload.port) || 0;
  const rawAddress = String(payload.address || "").trim().toLowerCase();
  const address = rawAddress && isSafeDiagHost(rawAddress) ? rawAddress : "";
  const started = Date.now();

  const [backend, relay, relayWs, dnsCheck, publicCheck, localPort] = await Promise.all([
    pingUrl(`${apiBase()}/health/`, 60000),
    relayHealthUrl() ? pingUrl(relayHealthUrl(), 60000) : Promise.resolve({ ok: false, error: "Invalid relay URL" }),
    diagWs(relayUrl(), 12000),
    address ? diagDns(address) : Promise.resolve(rawAddress ? { ok: false, error: "Invalid address" } : null),
    address ? diagPublic(`https://${address}/`, 20000) : Promise.resolve(rawAddress ? { ok: false, error: "Invalid address" } : null),
    port >= 1 && port <= 65535 ? diagTcp("127.0.0.1", port) : Promise.resolve(null),
  ]);

  const withDetail = (r) => ({
    ...r,
    detail: r.detail || (r.error ? r.error : typeof r.status === "number"
      ? `HTTP ${r.status} · ${r.ms} ms`
      : `${r.ms} ms`),
  });

  const checks = [
    { id: "backend", label: "ALTB server (API)", severity: "error", ...withDetail(backend) },
    { id: "relay", label: "Relay health", severity: "error", ...withDetail(relay) },
    { id: "relayWs", label: "Relay WebSocket", severity: "error", ...withDetail(relayWs) },
  ];
  if (dnsCheck) checks.push({ id: "dns", label: "DNS lookup", severity: "error", ...withDetail({ ...dnsCheck, detail: dnsCheck.detail }) });
  if (publicCheck) checks.push({ id: "public", label: "Public HTTPS", severity: "error", ...withDetail({ ...publicCheck, detail: publicCheck.detail }) });
  if (localPort) checks.push({
    id: "localPort", label: "Local port", severity: "warn", port, ...withDetail({
      ...localPort,
      detail: localPort.ok ? `Something is listening on port ${port} · ${localPort.ms} ms` : localPort.error,
    }),
  });

  const ok = checks.filter((c) => c.severity !== "warn").every((c) => c.ok);
  return {
    ok, elapsedMs: Date.now() - started, address: address || null, port: port || null, checks,
    apiBase: apiBase(), relayUrl: relayUrl(),
  };
});

// Ilova ochilganda bir marta server va relay'ni "uyg'otamiz" (Render free 15 daqiqada
// uxlaydi). Bu 5 daqiqalik keep-alive EMAS — faqat startda bitta so'rov.
let warmupState = { backend: null, relay: null };
function sendWarmupState() {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send("warmup-status", warmupState);
  }
}
async function warmUpServers() {
  warmupState = { backend: null, relay: null };
  sendWarmupState();

  const tasks = [
    pingUrl(`${apiBase()}/health/`, 60000).then((r) => {
      warmupState.backend = r;
      sendWarmupState();
    }),
  ];

  const healthUrl = relayHealthUrl();
  if (healthUrl) {
    tasks.push(
      pingUrl(healthUrl, 60000).then((r) => {
        warmupState.relay = r;
        sendWarmupState();
      })
    );
  }

  await Promise.all(tasks);
}

handle("get-warmup-state", () => warmupState);

// -----------------------------------------
// MENING ALTB MANZILLARIM (token bilan)
// -----------------------------------------
async function altbAddressRequest(path, payload) {
  const token = getSecret("accountToken");
  if (!token) return { ok: false, reauth: true, error: "Sign in to ALTB to see your addresses." };

  let res;
  try {
    res = await httpPostJson(`${apiBase()}${path}`, { token, ...payload });
  } catch (err) {
    return { ok: false, offline: true, error: err.message };   // internetsiz: ro'yxat oxirgi holicha qoladi
  }

  if (res.status === 401) {
    signOutLocal();
    return { ok: false, reauth: true, error: "Your session expired. Please sign in again." };
  }
  if (res.status !== 200) {
    return { ok: false, error: (res.body && res.body.error) || "Server error", code: res.body && res.body.code };
  }
  if (res.body && res.body.token) setSecret("accountToken", res.body.token);
  const { token: _hiddenToken, ...safeBody } = res.body || {};
  return { ok: true, ...safeBody };
}

handle("get-altb-addresses", () => altbAddressRequest("/tunnel/mine/", {}));

handle("delete-altb-address", async (event, { name }) => {
  const wanted = String(name || "").trim().toLowerCase();
  const result = await altbAddressRequest("/tunnel/delete/", { name: wanted });
  if (result.ok && String(store.get("defaultAltbName", "") || "").toLowerCase() === wanted) {
    store.delete("defaultAltbName");                             // o'chirilgan manzil asosiy bo'lib qolmasin
  }
  return result;
});

handle("get-default-altb-name", () => String(store.get("defaultAltbName", "") || ""));

handle("set-default-altb-name", (event, { name }) => {
  const next = String(name || "").trim().toLowerCase();
  if (next && !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(next)) throw new Error("Invalid ALTB name.");
  if (next) store.set("defaultAltbName", next);
  else store.delete("defaultAltbName");
  return { ok: true, name: next };
});

handle("deactivate-license", async () => {
  const lic = getLicenseState();
  // Kalitni serverda ham bo'shatamiz, aks holda uni boshqa qurilmada faollashtirib bo'lmaydi.
  // Tarmoq bo'lmasa lokal o'chirish baribir bajariladi (server tomoni bog'langan holda qoladi).
  if (lic && lic.key && lic.source !== "account") {
    try { await httpPostJson(`${apiBase()}/license/deactivate/`, { key: lic.key, device_id: getDeviceId() }, 15000); }
    catch (e) { /* offline */ }
  }
  saveLicenseState(freeLicense());
  return true;
});

// -----------------------------------------------------------------
// TAKLIF QILISH TIZIMI (Referral) — ilova ichida ko'rsatish
// -----------------------------------------------------------------
handle("get-referral-email", () => store.get("referralEmail", null));

handle("get-referral-status", async (event, { email }) => {
  const targetEmail = email || store.get("referralEmail");
  if (!targetEmail) return { error: "No email set yet." };

  try {
    const { status, body } = await httpPostJson(`${apiBase()}/referral/status/`, {
      email: targetEmail,
    });
    if (status !== 200) return { error: body.error || "Couldn't load referral status." };

    store.set("referralEmail", targetEmail); // keyingi safar qayta so'ramaslik uchun eslab qolamiz
    return { ok: true, ...body, email: targetEmail };
  } catch (err) {
    return { error: "Couldn't reach the server: " + err.message };
  }
});

// -----------------------------------------------------------------
// ALTB RELAY — markazlashtirilgan *.altb.dev subdomen tizimi
// -----------------------------------------------------------------
// Bu ngrok/jprq.io qanday ishlaganining aynan o'zi: bitta domen
// (masalan altb.dev), bitta markaziy server orqali. Domen sotib
// olinib, relay-server joylashtirilgach, shu manzilni yangilang:
const DEFAULT_RELAY_URL = "wss://altb-relay.onrender.com/connect";
const DEFAULT_RELAY_DOMAIN = "altb.bbroot.com";
const ALLOWED_RELAY_HOSTS = new Set(["altb-relay.onrender.com", "localhost", "127.0.0.1"]);

// Eski versiyalarda saqlanib qolgan manzillar (jprq.run, localhost, eski tunnel)
// yangi bulut relay'ga o'tishga xalaqit bermasligi uchun ular e'tiborsiz qoldiriladi.
const STALE_RELAY_DOMAINS = ["jprq.run", "altb.live", "altb.dev"];
function usableStoredRelayUrl(value) {
  return value && !/localhost|127\.0\.0\.1|trycloudflare\.com/i.test(value) ? value : "";
}
function isAllowedRelayUrl(value) {
  if (!value || typeof value !== "string") return false;
  try {
    const u = new URL(value.trim());
    const host = u.hostname.toLowerCase();
    const local = host === "localhost" || host === "127.0.0.1";
    if (local) return u.protocol === "ws:" || u.protocol === "wss:";
    return u.protocol === "wss:" && ALLOWED_RELAY_HOSTS.has(host);
  } catch (e) { return false; }
}
// Ustuvorlik: muhit o'zgaruvchisi -> foydalanuvchi sozlamasi -> remote config -> build default.
function relayUrl() {
  const remote = remoteConfigCache || loadRemoteConfigCache() || {};
  const remoteRelayUrl = isAllowedRelayUrl(remote.relayUrl) ? remote.relayUrl.trim() : "";
  const stored = store.get("relayUrl", "");
  const storedRelayUrl = isAllowedRelayUrl(stored) ? stored.trim() : "";
  const envUrl = isAllowedRelayUrl(process.env.ALTB_RELAY_URL) ? process.env.ALTB_RELAY_URL.trim() : "";
  return envUrl || storedRelayUrl || remoteRelayUrl || DEFAULT_RELAY_URL;
}
function relayDomainDefault() {
  const remote = remoteConfigCache || loadRemoteConfigCache() || {};
  const remoteRelayDomain = typeof remote.relayDomain === "string" ? remote.relayDomain.trim().toLowerCase() : "";
  const stored = String(store.get("relayDomain", "") || "").trim().toLowerCase();
  return (STALE_RELAY_DOMAINS.includes(stored) ? "" : stored) || remoteRelayDomain || DEFAULT_RELAY_DOMAIN;
}

let WebSocket;
try {
  WebSocket = require("ws");
} catch (e) {
  WebSocket = null; // 'ws' hali o'rnatilmagan bo'lsa, relay xususiyati sokin o'chirilgan bo'ladi
}

handle("get-relay-config", () => ({
  relayUrl: relayUrl(),
  relayDomain: relayDomainDefault(),
}));

handle("set-relay-config", (event, { relayUrl, relayDomain }) => {
  // Lokal hujumchi app'ni o'zgartirib tokenni o'z serveriga yubora olmasligi uchun.
  if (relayUrl) {
    if (!isAllowedRelayUrl(relayUrl)) throw new Error("Relay URL is not allowed");
    store.set("relayUrl", relayUrl.trim());
  }
  if (relayDomain) {
    const d = String(relayDomain || "").trim().toLowerCase();
    if (!/^[a-z0-9.-]+$/.test(d)) throw new Error("Relay domain is not allowed");
    store.set("relayDomain", d);
  }
  return true;
});

function startRelayTunnel(proxyPort, tunnelId, requestedSubdomain, customDomain, relayDomain) {
  return new Promise((resolve, reject) => {
    if (!WebSocket) {
      reject(new Error("Relay support isn't installed. Run: npm install ws"));
      return;
    }

    // ALTB manzil faqat tizimga kirgan foydalanuvchiga beriladi (relay backend'dan tekshiradi)
    const token = getSecret("accountToken");
    if (!token) {
      reject(relayError({ code: "invalid_token", error: "Sign in to ALTB to get a free ALTB address." }));
      return;
    }

    const url = relayUrl();
    const domain = relayDomain || relayDomainDefault();

    let lastSocket = null;
    let phaseTimer = null;
    let pingTimer = null;
    let reconnectTimer = null;
    let lastPongAt = 0;
    let ready = false;          // birinchi marta muvaffaqiyatli ro'yxatdan o'tdimi
    let stopped = false;        // foydalanuvchi to'xtatdi yoki tiklab bo'lmaydigan xato
    let attempt = 0;            // qayta ulanish urinishlari
    let lastError = null;

    const notify = (channel, payload) => {
      if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send(channel, payload);
    };

    const clearTimers = () => {
      if (phaseTimer) { clearTimeout(phaseTimer); phaseTimer = null; }
      if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
      if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null; }
    };

    const dropTunnel = (message) => {
      stopped = true;
      clearTimers();
      try { if (lastSocket) lastSocket.close(); } catch (e) {}
      lastSocket = null;
      if (runningTunnels.has(tunnelId)) {
        runningTunnels.delete(tunnelId);
        refreshTrayMenu();
        notify("tunnel-closed", { tunnelId, message: message || "" });
      }
    };

    const stop = () => {
      stopped = true;
      clearTimers();
      try { if (lastSocket) lastSocket.close(); } catch (e) {}
      lastSocket = null;
    };

    const scheduleReconnect = () => {
      if (stopped || reconnectTimer) return;
      attempt = Math.min(attempt + 1, 7);
      const delay = Math.min(30000, 1000 * Math.pow(2, attempt - 1));
      notify("relay-reconnecting", { tunnelId, attempt, retryIn: Math.round(delay / 1000) });
      // Relay bepul tarifda uxlab qolishi mumkin - foydalanuvchi to'xtatmaguncha qayta urinamiz.
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        connectSocket();
      }, delay);
    };

    // Tiklab bo'lmaydigan xatolar (qayta urinish befoyda)
    const FATAL = new Set(["invalid_token", "banned", "suspended", "name_limit", "invalid_domain", "invalid_suffix", "rate_limited"]);

    function connectSocket() {
      if (stopped) return;
      let socket;
      try { socket = new WebSocket(url); } catch (err) {
        lastError = err;
        if (!ready) { stopped = true; reject(err); return; }
        scheduleReconnect();
        return;
      }
      lastSocket = socket;

      const armPhase = (ms, message) => {
        if (phaseTimer) clearTimeout(phaseTimer);
        phaseTimer = setTimeout(() => {
          lastError = new Error(message);
          try { socket.terminate(); } catch (e) {}
        }, ms);
      };

      // Uchish (TCP/WebSocket) 15 s, ro'yxatdan o'tish 80 s ichida tugashi kerak.
      armPhase(15000, "Couldn't reach the ALTB relay server. Is it deployed and running?");

      socket.on("open", () => {
        if (socket !== lastSocket) return;
        armPhase(80000, "ALTB server is taking too long to respond. Try again in a minute.");
        socket.send(JSON.stringify({ type: "register", token, subdomain: requestedSubdomain || "", customDomain: customDomain || "", domain }));
      });

      socket.on("message", (raw) => {
        if (socket !== lastSocket) return;
        let msg;
        try { msg = JSON.parse(raw.toString()); } catch (e) { return; }
        if (!msg || typeof msg !== "object" || Array.isArray(msg)) return;

        if (msg.type === "pong") { lastPongAt = Date.now(); return; }

        if (msg.type === "registering") {
          armPhase(80000, "ALTB server is taking too long to respond. Try again in a minute.");
          return;
        }

        if (msg.type === "register-error") {
          if (!ready) {
            stopped = true;
            clearTimers();
            try { socket.close(); } catch (e) {}
            reject(relayError(msg));
            return;
          }
          if (FATAL.has(msg.code)) {
            dropTunnel(msg.error || "The ALTB relay refused this tunnel.");
          } else {
            try { socket.close(); } catch (e) {}  // close -> qayta urinish
          }
          return;
        }

        if (msg.type === "suspended") {
          dropTunnel(msg.error || "This ALTB address was suspended.");
          return;
        }

        if (msg.type === "registered") {
          clearTimers();
          lastError = null;
          lastPongAt = Date.now();
          const publicUrl = msg.url || (msg.isCustomDomain
            ? `https://${msg.subdomain}`
            : `https://${msg.subdomain}.${msg.domain || domain}`);

          if (!ready) {
            ready = true;
            attempt = 0;
            runningTunnels.set(tunnelId, { proc: { kill: stop }, port: null, url: publicUrl, proxyServer: null, relayWs: socket, ownerId: "local" });
            resolve({ tunnelId, url: publicUrl, plan: msg.plan || "free", trialEndsAt: msg.trialEndsAt || null });
          } else {
            attempt = 0;
            const entry = runningTunnels.get(tunnelId);
            if (entry) { entry.url = publicUrl; entry.relayWs = socket; }
            notify("relay-reconnected", { tunnelId, url: publicUrl });
            refreshTrayMenu();
          }

          // Relay bo'sh ulanishni uzmasligi uchun 25 s da ping. Pong 65 s kelmasa,
          // ulanish "o'lik" hisoblanadi va qayta ulanamiz.
          if (pingTimer) clearInterval(pingTimer);
          pingTimer = setInterval(() => {
            if (socket.readyState !== WebSocket.OPEN) return;
            if (lastPongAt && Date.now() - lastPongAt > 65000) {
              try { socket.terminate(); } catch (e) {}
              return;
            }
            try { socket.send(JSON.stringify({ type: "ping" })); } catch (e) {}
          }, 25000);
          return;
        }

        if (msg.type === "http-request") {
          // Relay'dan kelgan so'rovni mahalliy proxy'ga (127.0.0.1:proxyPort) yo'naltiramiz
          const bodyBuffer = Buffer.from(msg.body || "", "base64");
          const reqOptions = {
            hostname: "127.0.0.1",
            port: proxyPort,
            path: msg.path,
            method: msg.method,
            headers: msg.headers,
          };
          const localReq = http.request(reqOptions, (localRes) => {
            const chunks = [];
            localRes.on("data", (c) => chunks.push(c));
            localRes.on("end", () => {
              try {
                socket.send(JSON.stringify({
                  type: "http-response",
                  requestId: msg.requestId,
                  status: localRes.statusCode,
                  headers: localRes.headers,
                  body: Buffer.concat(chunks).toString("base64"),
                }));
              } catch (e) {}
            });
          });
          localReq.on("error", () => {
            try {
              socket.send(JSON.stringify({
                type: "http-response",
                requestId: msg.requestId,
                status: 502,
                headers: { "content-type": "text/plain" },
                body: Buffer.from("Local server unreachable").toString("base64"),
              }));
            } catch (e) {}
          });
          localReq.write(bodyBuffer);
          localReq.end();
        }
      });

      socket.on("error", (err) => { lastError = err; });

      socket.on("close", () => {
        if (socket !== lastSocket) return;
        if (phaseTimer) { clearTimeout(phaseTimer); phaseTimer = null; }
        if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
        if (stopped) return;
        if (!ready) {
          stopped = true;
          reject(lastError instanceof Error
            ? lastError
            : new Error("The ALTB relay closed the connection."));
          return;
        }
        scheduleReconnect();
      });
    }

    connectSocket();
  });
}

// IPC xatoda faqat matn o'tadi, shuning uchun kod va takliflarni matn ichiga JSON qilib joylaymiz.
// Renderer "ALTB_RELAY_ERROR::" belgisidan keyingi JSON'ni o'qiydi (parseRelayError).
function relayError(msg) {
  const payload = {
    code: msg.code || "relay_error",
    error: msg.error || "The ALTB relay refused this tunnel.",
    suggestions: Array.isArray(msg.suggestions) ? msg.suggestions.slice(0, 6) : [],
    trialEndsAt: msg.trialEndsAt || null,
  };
  return new Error("ALTB_RELAY_ERROR::" + JSON.stringify(payload));
}



// -----------------------------------------------------------------
// MAHALLIY PROXY — cloudflared bilan foydalanuvchi serveri orasida turadi
// -----------------------------------------------------------------
// Vazifasi ikkita:
//   1. Har bir so'rovni ko'radi va renderer'ga yuboradi (Requests bo'limi uchun)
//   2. "Host" sarlavhasini 127.0.0.1:PORT ga almashtiradi — shu tufayli
//      Django (yoki boshqa framework) ALLOWED_HOSTS'ni o'zgartirish
//      SHART emas, chunki server tashqi (masalan trycloudflare.com)
//      emas, 127.0.0.1'dan so'rov kelayotgandek ko'radi.
// Parol bilan himoyalangan tunnelga Basic Auth brute-force cheklovi.
// Relay x-forwarded-for orqali haqiqiy tashrif buyuruvchi IP'sini uzatadi.
const AUTH_FAIL_LIMIT = 10;
const AUTH_FAIL_WINDOW_MS = 60000;
const authFailMap = new Map();
function authThrottle(key, now = Date.now(), failed = false) {
  const rec = authFailMap.get(key);
  if (!rec || now - rec.start >= AUTH_FAIL_WINDOW_MS) {
    if (failed) {
      if (authFailMap.size > 2000) {
        for (const [k, v] of authFailMap) if (now - v.start >= AUTH_FAIL_WINDOW_MS) authFailMap.delete(k);
      }
      authFailMap.set(key, { count: 1, start: now });
    }
    return true;
  }
  if (!failed) return rec.count < AUTH_FAIL_LIMIT;
  rec.count++;
  return true;
}

function createLocalProxy(targetPort, tunnelId, protection) {
  return new Promise((resolve, reject) => {
    const proxy = httpProxy.createProxyServer({
      target: `http://127.0.0.1:${targetPort}`,
      changeOrigin: true,
      ws: true, // WebSocket so'rovlari uchun hali ham http-proxy ishlatiladi
    });

    proxy.on("error", (err, req, res) => {
      if (res && res.writeHead) {
        res.writeHead(502, { "Content-Type": "text/plain" });
        res.end("jprq: couldn't reach local server on port " + targetPort);
      }
    });

    // So'rovlar tarixi — Requests bo'limi, CSV eksport, va PRO Webhook Replay uchun
    // (oxirgi 200 tasi to'liq tana/sarlavhalar bilan saqlanadi)
    const requestLog = [];
    let requestCounter = 0;

    const MAX_CAPTURED_BODY = 2 * 1024 * 1024; // 2MB — bundan katta tana saqlanmaydi (faqat proxylanadi)
    // Default xavfsiz rejim: so'rov/javob tanasi va sezgir headerlar xotirada saqlanmaydi.
    // Faqat aniq kerak bo'lganda env bilan yoqiladi (masalan lokal debug).
    const CAPTURE_BODIES = process.env.ALTB_CAPTURE_BODIES === "1";
    const CAPTURE_SENSITIVE_HEADERS = process.env.ALTB_CAPTURE_SENSITIVE_HEADERS === "1";

    const server = http.createServer((req, res) => {
      // PRO XUSUSIYAT: parol bilan himoyalangan tunnel (HTTP Basic Auth)
      const failKey = String(req.headers["x-forwarded-for"] || "").split(",")[0].trim()
        || String(req.socket.remoteAddress || "local");
      if (protection && protection.username) {
        if (!authThrottle(failKey)) {
          res.writeHead(429, {
            "Retry-After": "60",
            "Content-Type": "text/plain; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
          });
          res.end("Too many authentication attempts. Try again in a minute.");
          return;
        }
        const authHeader = String(req.headers["authorization"] || "");
        const expected = "Basic " + Buffer.from(`${protection.username}:${protection.password}`).toString("base64");
        const a = Buffer.from(authHeader);
        const b = Buffer.from(expected);
        const ok = a.length === b.length && crypto.timingSafeEqual(a, b);
        if (!ok) {
          authThrottle(failKey, Date.now(), true);
          res.writeHead(401, {
            "WWW-Authenticate": 'Basic realm="jprq tunnel"',
            "Content-Type": "text/plain; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
          });
          res.end("Authentication required.");
          return;
        }
      }

      const start = Date.now();
      const method = req.method;
      const urlPath = req.url;
      const originalHeaders = { ...req.headers };
      const storedRequestHeaders = CAPTURE_SENSITIVE_HEADERS
        ? { ...originalHeaders }
        : redactHeaders(originalHeaders);

      // So'rov tanasini buferga o'qiymiz (replay uchun kerak), keyin qo'lda forward qilamiz
      const chunks = [];
      let bodySize = 0;
      let bodyTruncated = false;

      req.on("data", (chunk) => {
        bodySize += chunk.length;
        if (!CAPTURE_BODIES) return;
        if (bodySize <= MAX_CAPTURED_BODY) chunks.push(chunk);
        else bodyTruncated = true;
      });

      req.on("end", () => {
        const bodyBuffer = Buffer.concat(chunks);

        const forwardReq = http.request(
          { hostname: "127.0.0.1", port: targetPort, path: urlPath, method, headers: originalHeaders },
          (targetRes) => {
            res.writeHead(targetRes.statusCode, targetRes.headers);

            const resChunks = [];
            let resSize = 0;
            targetRes.on("data", (c) => {
              resSize += c.length;
              if (!CAPTURE_BODIES) return;
              if (resSize <= MAX_CAPTURED_BODY) resChunks.push(c);
            });
            targetRes.pipe(res);

            targetRes.on("end", () => {
              const duration = Date.now() - start;
              const requestId = `${tunnelId}-${++requestCounter}`;
              const entry = {
                requestId, tunnelId, method, path: urlPath,
                status: targetRes.statusCode, duration, timestamp: Date.now(),
                requestHeaders: storedRequestHeaders,
                requestBody: CAPTURE_BODIES ? bodyBuffer.toString("base64") : "",
                bodyCaptured: CAPTURE_BODIES,
                bodyTruncated,
                responseHeaders: CAPTURE_SENSITIVE_HEADERS ? { ...targetRes.headers } : redactHeaders(targetRes.headers),
                responseBody: CAPTURE_BODIES ? Buffer.concat(resChunks).toString("base64") : "",
              };
              requestLog.push(entry);
              if (requestLog.length > 200) requestLog.shift();

              if (mainWindow) {
                // Renderer'ga faqat yengil (tana'siz) versiyasini yuboramiz — UI tez ishlashi uchun
                const { requestBody, responseBody, requestHeaders: rh, responseHeaders: rsh, ...light } = entry;
                mainWindow.webContents.send("tunnel-request", light);
              }
            });
          }
        );

        forwardReq.on("error", () => {
          if (!res.headersSent) {
            res.writeHead(502, { "Content-Type": "text/plain" });
            res.end("jprq: couldn't reach local server on port " + targetPort);
          }
        });

        forwardReq.write(bodyBuffer);
        forwardReq.end();
      });
    });

    server.on("upgrade", (req, socket, head) => {
      // Parol himoyalangan tunnelda WS ham auth talab qiladi (local bypass bo'lmasin).
      const failKey = String(req.headers["x-forwarded-for"] || "").split(",")[0].trim()
        || String(req.socket.remoteAddress || "local");
      if (protection && protection.username) {
        if (!authThrottle(failKey)) {
          try {
            socket.write("HTTP/1.1 429 Too Many Requests\r\nRetry-After: 60\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
          } catch (e) {}
          try { socket.destroy(); } catch (e) {}
          return;
        }
        const authHeader = String(req.headers["authorization"] || "");
        const expected = "Basic " + Buffer.from(`${protection.username}:${protection.password}`).toString("base64");
        const a = Buffer.from(authHeader);
        const b = Buffer.from(expected);
        const ok = a.length === b.length && crypto.timingSafeEqual(a, b);
        if (!ok) {
          authThrottle(failKey, Date.now(), true);
          try {
            socket.write("HTTP/1.1 401 Unauthorized\r\nWWW-Authenticate: Basic realm=\"jprq tunnel\"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
          } catch (e) {}
          try { socket.destroy(); } catch (e) {}
          return;
        }
      }
      proxy.ws(req, socket, head);
    });

    server.listen(0, "127.0.0.1", () => {
      const proxyPort = server.address().port;
      resolve({ server, proxy, proxyPort, requestLog });
    });

    server.on("error", reject);
  });
}

let tray = null;
let isQuitting = false;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1040,
    height: 680,
    minWidth: 760,
    minHeight: 500,
    backgroundColor: "#060606",
    autoHideMenuBar: true,
    titleBarStyle: process.platform === "darwin" ? "hiddenInset" : "default",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
    },
  });

  mainWindow.loadFile(path.join(__dirname, "renderer", "index.html"));
  if (app.isPackaged) {
    mainWindow.webContents.on("devtools-opened", () => {
      try { mainWindow.webContents.closeDevTools(); } catch (e) {}
    });
  }

  // Renderer ichidan yangi oyna ochilmasin; tashqi https havola faqat allowlist bilan ochilsin.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    try { safeOpenExternal(url); } catch (e) { /* ruxsatsiz havola ochilmaydi */ }
    return { action: "deny" };
  });
  mainWindow.webContents.on("will-navigate", (event, url) => {
    const current = mainWindow.webContents.getURL();
    if (url !== current) event.preventDefault();
  });
  mainWindow.webContents.on("will-attach-webview", (event) => {
    event.preventDefault();
  });
  mainWindow.webContents.session.setPermissionRequestHandler((_wc, _permission, callback) => {
    callback(false);
  });

  // Renderer (UI) jarayoni butunlay qulab tushsa (masalan xotira yetishmasa),
  // buni jurnalga yozamiz — aks holda oyna shunchaki oq/bo'sh bo'lib qoladi
  // va foydalanuvchi nima bo'lganini bilmaydi.
  mainWindow.webContents.on("render-process-gone", (event, details) => {
    logError("renderer-process-gone", `reason=${details.reason}, exitCode=${details.exitCode}`);
  });

  mainWindow.webContents.on("unresponsive", () => {
    logError("renderer-unresponsive", "Window became unresponsive");
  });

  // Oyna yopilganda (X bosilganda) dastur butunlay o'chmaydi — tunnellar
  // fonda ishlashda davom etadi, faqat oyna yashiriladi. Tray'dan "Quit"
  // bosilgandagina haqiqatan chiqiladi.
  mainWindow.on("close", (event) => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });
}

function buildTrayMenu() {
  const tunnelItems = Array.from(runningTunnels.entries()).map(([id, t]) => ({
    label: `${t.name || "Tunnel"} — ${t.url}`,
    click: () => { try { safeOpenExternal(t.url); } catch (e) {} },
  }));

  const template = [
    { label: "Open ALTB", click: () => { mainWindow.show(); } },
    { type: "separator" },
    ...(tunnelItems.length > 0
      ? tunnelItems
      : [{ label: "No active tunnels", enabled: false }]),
    { type: "separator" },
    {
      label: "Quit ALTB",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ];
  return Menu.buildFromTemplate(template);
}

function refreshTrayMenu() {
  if (tray) tray.setContextMenu(buildTrayMenu());
}

function createTray() {
  const iconPath = path.join(__dirname, "build", "icon.png");
  let icon;
  try {
    icon = nativeImage.createFromPath(iconPath).resize({ width: 16, height: 16 });
  } catch (e) {
    icon = nativeImage.createEmpty();
  }

  tray = new Tray(icon);
  tray.setToolTip("ALTB");
  tray.setContextMenu(buildTrayMenu());

  tray.on("click", () => {
    mainWindow.isVisible() ? mainWindow.hide() : mainWindow.show();
  });
}

app.on("web-contents-created", (_event, contents) => {
  contents.setWindowOpenHandler(({ url }) => {
    try { safeOpenExternal(url); } catch (e) { /* ruxsatsiz havola ochilmaydi */ }
    return { action: "deny" };
  });
  contents.on("will-attach-webview", (event) => event.preventDefault());
  contents.on("will-navigate", (event, url) => {
    try {
      const current = contents.getURL();
      if (url !== current) event.preventDefault();
    } catch (e) { event.preventDefault(); }
  });
});

app.whenReady().then(async () => {
  try {
    const ses = require("electron").session.defaultSession;
    ses.setPermissionRequestHandler((_wc, _permission, callback) => callback(false));
    ses.setPermissionCheckHandler(() => false);
  } catch (e) { /* ignore */ }
  // Backend manzilini bulutdagi config'dan yangilaymiz (offline bo'lsa cache ishlatiladi).
  await loadRemoteConfig();
  // Mac'da ham menyu panelini (File/Edit/View/Window/Help) butunlay yo'q qilamiz —
  // Windows'da autoHideMenuBar allaqachon yetarli, lekin Mac har doim
  // yuqori panelda menyuni ko'rsatadi, shuning uchun bo'sh menyu o'rnatamiz.
  if (process.platform === "darwin") {
    Menu.setApplicationMenu(Menu.buildFromTemplate([{ label: "ALTB", submenu: [{ role: "quit" }] }]));
  } else {
    Menu.setApplicationMenu(null);
  }

  createWindow();
  createTray();

  // Login ekrani ochilishida server/relay uyg'onib tursin (bir marta, startda).
  setTimeout(() => { warmUpServers().catch(() => {}); }, 700);

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
    else mainWindow.show();
  });

  // GLOBAL TEZKOR TUGMA: Ctrl+Shift+T (Mac'da Cmd+Shift+T) — ilova qayerda
  // bo'lishidan qat'i nazar, darhol "New tunnel" oynasini ochadi.
  const shortcut = process.platform === "darwin" ? "Command+Shift+T" : "Control+Shift+T";
  globalShortcut.register(shortcut, () => {
    mainWindow.show();
    mainWindow.focus();
    mainWindow.webContents.send("open-new-tunnel-shortcut");
  });

  // AVTOMATIK YANGILANISH — GitHub Releases orqali
  // Ilova ishga tushganda avtomatik tekshiradi, yangi versiya bo'lsa
  // fonda yuklab oladi, tayyor bo'lgach foydalanuvchiga xabar beradi.
  setupAutoUpdater();
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
});

app.on("before-quit", () => {
  isQuitting = true;
  // Dastur haqiqatan yopilganda barcha ochiq tunnellarni va proxy'larni to'xtatamiz
  for (const [, tunnel] of runningTunnels) {
    try { tunnel.proc.kill(); } catch (e) {}
    try { if (tunnel.proxyServer) tunnel.proxyServer.close(); } catch (e) {}
  }
});

app.on("window-all-closed", () => {
  // macOS'da tray orqali ishlab turishi mumkin — hech narsa qilmaymiz.
  // Windows/Linux'da ham tray bor bo'lgani uchun bu holat kamdan-kam yuz beradi
  // (chunki oyna "close" hodisasida yashiriladi, "closed" bo'lmaydi).
  if (process.platform !== "darwin" && isQuitting) {
    app.quit();
  }
});

// -----------------------------------------------------------------
// AVTOMATIK YANGILANISH — electron-updater orqali, GitHub Releases'dan
// -----------------------------------------------------------------
function setupAutoUpdater() {
  // Development rejimida (npm start orqali, build qilinmagan holatda)
  // electron-updater doim xato beradi — chunki tekshirish uchun haqiqiy
  // "o'rnatilgan versiya" kerak. Shuning uchun faqat build qilingan
  // (.exe/.dmg) versiyada ishlaydi.
  if (!app.isPackaged) return;

  autoUpdater.autoDownload = true;
  autoUpdater.autoInstallOnAppQuit = true;

  autoUpdater.on("update-available", (info) => {
    if (mainWindow) mainWindow.webContents.send("update-status", { status: "downloading", version: info.version });
  });

  autoUpdater.on("update-downloaded", (info) => {
    if (mainWindow) mainWindow.webContents.send("update-status", { status: "ready", version: info.version });
  });

  autoUpdater.on("error", (err) => {
    console.error("Auto-update error:", err.message);
  });

  // Ishga tushganda darhol, keyin har 4 soatda bir marta tekshiradi
  // "Auto-check for updates" tugmasi endi haqiqatan ishlaydi
  const maybeCheck = () => {
    if (store.get("autoUpdate", true) !== false) autoUpdater.checkForUpdates().catch(() => {});
  };
  maybeCheck();
  setInterval(maybeCheck, 4 * 60 * 60 * 1000);
}

handle("install-update-now", () => {
  autoUpdater.quitAndInstall();
});

// -----------------------------------------------------------------
// XATO JURNALINI KO'RSATISH / RENDERER'DAN XATOLARNI QABUL QILISH
// -----------------------------------------------------------------
const _rendererErr = { count: 0, windowStart: 0 };
handle("log-renderer-error", (event, { message, stack }) => {
  const now = Date.now();
  if (now - _rendererErr.windowStart > 60_000) { _rendererErr.windowStart = now; _rendererErr.count = 0; }
  if (_rendererErr.count >= 30) return; // disk/log to'ldirishni oldini oladi
  _rendererErr.count += 1;
  const text = String(stack || message || "").slice(0, 4000);
  if (!text) return;
  logError("renderer-js-error", text);
});

handle("open-log-folder", () => {
  const logsDir = path.join(app.getPath("userData"), "logs");
  fs.mkdirSync(logsDir, { recursive: true });
  shell.openPath(logsDir);
});

handle("get-log-file-size", () => {
  try {
    const stats = fs.statSync(getLogFilePath());
    return { exists: true, sizeKb: Math.round(stats.size / 1024) };
  } catch (e) {
    return { exists: false, sizeKb: 0 };
  }
});


// -----------------------------------------------------------------
// cloudflared BINARY'sini topish / avtomatik yuklab olish
// -----------------------------------------------------------------

function getCloudflaredPath() {
  const binName = process.platform === "win32" ? "cloudflared.exe" : "cloudflared";
  // Avval ilova papkasidagi resources/bin ichidan qidiramiz (build qilinganda shu yerga qo'yiladi)
  const bundled = path.join(process.resourcesPath || __dirname, "bin", binName);
  if (fs.existsSync(bundled)) return bundled;

  // Keyin foydalanuvchi papkasidan (avtomatik yuklab olingan bo'lsa)
  const userPath = path.join(app.getPath("userData"), "bin", binName);
  if (fs.existsSync(userPath)) {
    const expectedSha = process.env.ALTB_CLOUDFLARED_SHA256;
    if (expectedSha) {
      try {
        if (!sha256Matches(userPath, expectedSha)) {
          logError("cloudflared-sha", "existing binary checksum mismatch; re-download required");
          try { fs.unlinkSync(userPath); } catch (e) {}
          return null;
        }
      } catch (e) {
        logError("cloudflared-sha", e.message);
        return null;
      }
    }
    return userPath;
  }

  return null; // topilmadi — yuklab olish kerak
}

function sha256Matches(filePath, expected) {
  const crypto = require("crypto");
  const want = String(expected || "").trim().toLowerCase().replace(/^sha256:/i, "");
  if (!/^[a-f0-9]{64}$/.test(want)) return false;
  const got = crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex");
  return got === want;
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
    const destDir = path.join(app.getPath("userData"), "bin");
    fs.mkdirSync(destDir, { recursive: true });
    const binName = platform === "win32" ? "cloudflared.exe" : "cloudflared";
    const dest = path.join(destDir, binName);
    const tmp = dest + ".download";
    try { if (fs.existsSync(tmp)) fs.unlinkSync(tmp); } catch (e) {}

    let settled = false;
    function fail(err) {
      if (settled) return;
      settled = true;
      try { file.destroy(); } catch (e) {}
      try { if (fs.existsSync(tmp)) fs.unlinkSync(tmp); } catch (e) {}
      reject(err);
    }

    const file = fs.createWriteStream(tmp, { mode: 0o700 });
    file.on("error", fail);
    let redirects = 0;
    const trustedHosts = new Set([
      "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
    ]);
    function get(current) {
      let parsed;
      try { parsed = new URL(current); } catch (e) { return fail(new Error("Invalid download URL")); }
      if (parsed.protocol !== "https:") return fail(new Error("Refusing non-HTTPS download"));
      if (parsed.port && parsed.port !== "443") return fail(new Error("Refusing non-standard port"));
      if (!trustedHosts.has(parsed.hostname.toLowerCase())) return fail(new Error("Refusing untrusted download host"));

      https.get(parsed, (res) => {
        const status = res.statusCode || 0;
        if (status >= 300 && status < 400 && res.headers.location) {
          if (++redirects > 5) { res.resume(); return fail(new Error("Too many redirects")); }
          let next;
          try { next = new URL(res.headers.location, parsed).toString(); }
          catch (e) { res.resume(); return fail(new Error("Invalid redirect")); }
          res.resume();
          return get(next);
        }
        if (status !== 200) { res.resume(); return fail(new Error(`Download failed: ${status}`)); }
        const claimed = Number(res.headers["content-length"] || 0);
        if (claimed && (claimed > 100 * 1024 * 1024 || claimed < 1024 * 1024)) {
          res.resume();
          return fail(new Error("Unexpected download size"));
        }
        let bytes = 0;
        res.on("data", (chunk) => {
          bytes += chunk.length;
          if (bytes > 100 * 1024 * 1024) { file.destroy(); res.destroy(); fail(new Error("Download exceeded size limit")); }
        });
        res.on("aborted", () => fail(new Error("Download aborted")));
        res.on("error", fail);
        res.pipe(file);
        file.on("finish", () => {
          file.close(() => {
            if (settled) return;
            try {
              if (!bytes || bytes < 1024 * 1024) return fail(new Error("Downloaded file is too small"));
              const expectedSha = process.env.ALTB_CLOUDFLARED_SHA256;
              if (expectedSha && !sha256Matches(tmp, expectedSha)) return fail(new Error("cloudflared checksum mismatch"));
              if (fs.existsSync(dest)) fs.unlinkSync(dest);
              fs.renameSync(tmp, dest);
              if (platform !== "win32") fs.chmodSync(dest, 0o755);
              settled = true;
              resolve(dest);
            } catch (e) { fail(e); }
          });
        });
      }).on("error", fail);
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
// IPC: tizim ruxsatini tekshirish (birinchi tunnel yaratishdan oldin)
// -----------------------------------------------------------------

handle("request-system-access", async () => {
  try {
    const binPath = await ensureCloudflared();
    // cloudflared borligini va ishga tushirish mumkinligini tekshiramiz
    return new Promise((resolve) => {
      const test = spawn(binPath, ["--version"], { windowsHide: true });
      test.on("error", () => resolve(false));
      test.on("exit", (code) => {
        store.set("systemAccessGranted", code === 0);
        resolve(code === 0);
      });
    });
  } catch (err) {
    return false;
  }
});

handle("get-system-access-status", () => {
  return store.get("systemAccessGranted", false);
});

// -----------------------------------------------------------------
// IPC: tunnel yaratish — HAQIQIY cloudflared jarayonini ishga tushiradi
// -----------------------------------------------------------------

// -----------------------------------------------------------------
// LOYIHA NOMINI AVTOMATIK ANIQLASH
// -----------------------------------------------------------------
// Mahalliy serverning bosh sahifasidan <title> tegini o'qib, tunnel'ga
// "localhost:8000" o'rniga chiroyliroq nom beramiz (masalan "My Django App").
function detectProjectName(port) {
  return new Promise((resolve) => {
    const req = http.get({ hostname: "127.0.0.1", port, path: "/", timeout: 2000 }, (res) => {
      let data = "";
      let size = 0;
      res.on("data", (chunk) => {
        size += chunk.length;
        if (size < 20000) data += chunk.toString(); // faqat boshlang'ich qismini o'qiymiz
        if (size > 20000) res.destroy();
      });
      res.on("end", () => {
        const match = data.match(/<title[^>]*>([^<]+)<\/title>/i);
        resolve(match ? match[1].trim().slice(0, 60) : null);
      });
      res.on("error", () => resolve(null));
    });
    req.on("error", () => resolve(null));
    req.on("timeout", () => { req.destroy(); resolve(null); });
  });
}

// -----------------------------------------------------------------
// RECENT TUNNELS — oxirgi ishlatilgan sozlamalarni saqlab, bir bosishda
// qayta ishga tushirish imkonini beradi
// -----------------------------------------------------------------
function saveToRecentTunnels(config) {
  const recents = store.get("recentTunnels", []);
  // Bir xil port+domain kombinatsiyasi bo'lsa, eskisini olib tashlab, tepaga qo'yamiz
  const filtered = recents.filter((r) => !(r.port === config.port && r.domain === config.domain));
  filtered.unshift({ ...config, lastUsed: Date.now() });
  store.set("recentTunnels", filtered.slice(0, 6)); // faqat oxirgi 6 tasi
}

handle("get-recent-tunnels", () => store.get("recentTunnels", []));

handle("clear-recent-tunnels", () => { store.set("recentTunnels", []); return true; });

handle("start-tunnel", async (event, { port, domain, protection, useRelay, relaySubdomain, ownDomain, relayDomain }) => {
  port = Number(port);
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("Invalid local port.");
  domain = String(domain || "").trim().toLowerCase();
  relaySubdomain = String(relaySubdomain || "").trim().toLowerCase();
  ownDomain = String(ownDomain || "").trim().toLowerCase();
  relayDomain = String(relayDomain || "").trim().toLowerCase();
  const NAME_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
  const DOMAIN_RE = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
  if (useRelay && !ownDomain && relaySubdomain && !NAME_RE.test(relaySubdomain)) throw new Error("Invalid ALTB name.");
  if (useRelay && ownDomain && !DOMAIN_RE.test(ownDomain)) throw new Error("Invalid custom domain.");
  if (domain && !DOMAIN_RE.test(domain)) throw new Error("Invalid domain.");
  if (relayDomain && !DOMAIN_RE.test(relayDomain)) throw new Error("Invalid relay domain.");
  // Agar foydalanuvchi nom yozmasa, Sozlamalarda tanlangan "asosiy" manzil ishlatiladi.
  if (useRelay && !ownDomain && !relaySubdomain) {
    relaySubdomain = String(store.get("defaultAltbName", "") || "").trim().toLowerCase();
  }

  // PRO XUSUSIYAT: bir vaqtda nechta tunnel ochish mumkinligi litsenziyaga bog'liq
  const license = getLicenseState();
  const limit = license.tunnelLimit || PLAN_LIMITS.free;
  if (runningTunnels.size >= limit) {
    throw new Error(
      `Tunnel limit reached (${limit} for ${license.plan} plan). ` +
      `Upgrade to Pro in Settings to run more tunnels at once.`
    );
  }

  // Parol himoyasi Free tarifda mavjud emas
  const effectiveProtection = license.plan === "free" ? null : protection;
  const tunnelId = `${port}-${Date.now()}`;
  const detectedName = await detectProjectName(port); // orqa fonda sahifa nomini o'qishga urinamiz

  saveToRecentTunnels({ port, domain: domain || "", useRelay: !!useRelay, name: detectedName, relayDomain: relayDomain || "" });

  // YO'L 1: ALTB Relay — markazlashtirilgan *.altb.dev subdomen (domen sozlangach ishlaydi)
  if (useRelay) {
    const { server: proxyServer, proxyPort, requestLog } = await createLocalProxy(port, tunnelId, effectiveProtection);
    try {
      const result = await startRelayTunnel(proxyPort, tunnelId, relaySubdomain, ownDomain, relayDomain);
      const stored = runningTunnels.get(tunnelId);
      if (stored) {
        stored.requestLog = requestLog;
        stored.protection = effectiveProtection;
        stored.proxyServer = proxyServer;
        stored.port = port;
        stored.name = detectedName;
      }
      refreshTrayMenu();
      return { ...result, port, protected: !!effectiveProtection, name: detectedName };
    } catch (err) {
      proxyServer.close();
      throw err;
    }
  }

  // YO'L 2 va 3: to'g'ridan-to'g'ri cloudflared (Quick Tunnel yoki o'z domeni)
  const binPath = await ensureCloudflared();
  if (!binPath) throw new Error("cloudflared not found and could not be downloaded.");

  const { server: proxyServer, proxyPort, requestLog } = await createLocalProxy(port, tunnelId, effectiveProtection);

  try {
    let result;
    if (domain && domain.trim() !== "") {
      result = await startNamedTunnel(binPath, port, proxyPort, domain.trim(), tunnelId, proxyServer);
    } else {
      result = await startQuickTunnel(binPath, port, proxyPort, tunnelId, proxyServer);
    }
    const stored = runningTunnels.get(tunnelId);
    if (stored) {
      stored.requestLog = requestLog;
      stored.protection = effectiveProtection;
      stored.name = detectedName;
    }
    refreshTrayMenu();
    return { ...result, protected: !!effectiveProtection, name: detectedName };
  } catch (err) {
    proxyServer.close();
    throw err;
  }
});

// -----------------------------------------------------------------
// URL TAYYORLIGINI TEKSHIRISH — DNS tarqalishini kutish
// -----------------------------------------------------------------
// cloudflared URL'ni chop etgach, uning butun internetda "tanilishi"
// (DNS propagation) uchun odatda 1-5 soniya kerak bo'ladi. Agar link
// darhol ochilsa, ba'zan NXDOMAIN xatosi chiqadi. Shuning uchun URL'ni
// renderer'ga qaytarishdan oldin, o'zimiz bir necha marta "so'rab
// ko'ramiz" — javob kelguncha yoki max urinish tugaguncha kutamiz.
function waitUntilTunnelReady(url, maxAttempts = 14, delayMs = 1500) {
  return new Promise((resolve) => {
    let attempt = 0;

    function tryOnce() {
      attempt++;
      const req = https.get(url, { timeout: 4000 }, (res) => {
        res.destroy();
        resolve(true); // har qanday javob (hatto 404/502) — domen tirik degani
      });
      req.on("error", () => {
        if (attempt >= maxAttempts) {
          resolve(false); // uzoq kutdik, lekin baribir tayyor emas — shunda ham davom etamiz
        } else {
          setTimeout(tryOnce, delayMs);
        }
      });
      req.on("timeout", () => {
        req.destroy();
        if (attempt >= maxAttempts) resolve(false);
        else setTimeout(tryOnce, delayMs);
      });
    }

    tryOnce();
  });
}

function startQuickTunnel(binPath, port, proxyPort, tunnelId, proxyServer) {
  return new Promise((resolve, reject) => {
    // cloudflared endi to'g'ridan-to'g'ri foydalanuvchi portiga emas,
    // MAHALLIY PROXY'ga ulanadi — shu orqali so'rovlarni ko'ramiz va
    // Host sarlavhasini to'g'rilaymiz.
    const args = ["tunnel", "--url", `http://127.0.0.1:${proxyPort}`];
    // Windows'da cloudflared konsoli o'z-o'zidan ochilmasligi uchun windowsHide.
    const proc = spawn(binPath, args, { windowsHide: true });

    let resolved = false;
    const timeout = setTimeout(() => {
      if (!resolved) {
        proc.kill();
        proxyServer.close();
        reject(new Error("Timed out waiting for tunnel URL."));
      }
    }, 30000);

    function handleOutput(data) {
      const text = data.toString();
      const match = text.match(/https:\/\/[a-zA-Z0-9-]+\.trycloudflare\.com/);
      if (match && !resolved) {
        resolved = true;
        clearTimeout(timeout);

        const finalize = () => {
          runningTunnels.set(tunnelId, { proc, port, url: match[0], proxyServer, proxyPort, requestLog, ownerId: "local" });
          proc.on("exit", () => {
            proxyServer.close();
            runningTunnels.delete(tunnelId);
            if (mainWindow) mainWindow.webContents.send("tunnel-closed", { tunnelId });
            refreshTrayMenu();
          });
          resolve({ tunnelId, url: match[0], port });
        };

        // URL chiqdi, lekin ko'rsatishdan oldin DNS tayyorligini tekshiramiz
        if (mainWindow) mainWindow.webContents.send("tunnel-verifying", { tunnelId });
        waitUntilTunnelReady(match[0]).then(finalize);
      }
    }

    proc.stdout.on("data", handleOutput);
    proc.stderr.on("data", handleOutput);

    proc.on("error", (err) => {
      clearTimeout(timeout);
      proxyServer.close();
      reject(err);
    });
  });
}

// -----------------------------------------------------------------
// NAMED TUNNEL — foydalanuvchining o'z domeni (masalan behruzdd.jprq.dev)
// -----------------------------------------------------------------
// Talablar:
//   1. Foydalanuvchi haqiqiy domenga ega bo'lishi kerak
//   2. Shu domen Cloudflare hisobiga qo'shilgan bo'lishi kerak (nameserver'lar o'zgartirilgan)
//   3. Birinchi marta "cloudflared tunnel login" orqali brauzerda ruxsat berish kerak
// Bu funksiya shu 3 qadamni avtomatlashtiradi.

function getCloudflaredConfigDir() {
  const dir = path.join(app.getPath("userData"), "cloudflared-config");
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

function isCloudflareLoggedIn() {
  const certPath = path.join(getCloudflaredConfigDir(), "cert.pem");
  return fs.existsSync(certPath);
}

handle("check-cloudflare-login", () => isCloudflareLoggedIn());

handle("cloudflare-login", async () => {
  const binPath = await ensureCloudflared();
  const configDir = getCloudflaredConfigDir();

  return new Promise((resolve, reject) => {
    // Bu brauzerda Cloudflare login sahifasini ochadi. Foydalanuvchi
    // hisobiga kirib, qaysi domenga ruxsat berishini tanlaydi.
    const proc = spawn(binPath, ["tunnel", "--config", path.join(configDir, "config.yml"), "login"], {
      windowsHide: true,
      env: { ...process.env, TUNNEL_ORIGIN_CERT: path.join(configDir, "cert.pem") },
    });

    let output = "";
    proc.stdout.on("data", (d) => { output += d.toString(); });
    proc.stderr.on("data", (d) => { output += d.toString(); });

    proc.on("exit", (code) => {
      if (isCloudflareLoggedIn()) resolve(true);
      else reject(new Error("Login wasn't completed. " + output.slice(-300)));
    });
    proc.on("error", reject);
  });
});

function startNamedTunnel(binPath, port, proxyPort, hostname, tunnelId, proxyServer) {
  const configDir = getCloudflaredConfigDir();
  const certPath = path.join(configDir, "cert.pem");

  if (!fs.existsSync(certPath)) {
    return Promise.reject(new Error(
      "Not connected to Cloudflare yet. Run the one-time domain setup first (Settings → Custom domain)."
    ));
  }

  const tunnelName = `jprq-${hostname.replace(/\./g, "-")}`;
  const env = { ...process.env, TUNNEL_ORIGIN_CERT: certPath };

  function run(args) {
    return new Promise((resolve, reject) => {
      const proc = spawn(binPath, args, { env, windowsHide: true });
      let output = "";
      proc.stdout.on("data", (d) => { output += d.toString(); });
      proc.stderr.on("data", (d) => { output += d.toString(); });
      proc.on("exit", (code) => resolve({ code, output }));
      proc.on("error", reject);
    });
  }

  return (async () => {
    await run(["tunnel", "create", tunnelName]);

    const routeResult = await run(["tunnel", "route", "dns", tunnelName, hostname]);
    if (routeResult.code !== 0 && !routeResult.output.includes("already configured")) {
      throw new Error("DNS routing failed: " + routeResult.output.slice(-300));
    }

    return new Promise((resolve, reject) => {
      // cloudflared endi proxy portiga ulanadi, foydalanuvchi portiga emas
      const proc = spawn(binPath, [
        "tunnel", "--url", `http://127.0.0.1:${proxyPort}`, "run", tunnelName,
      ], { env, windowsHide: true });

      let settled = false;
      const timeout = setTimeout(async () => {
        if (!settled) {
          settled = true;
          const url = `https://${hostname}`;

          // Custom domain uchun ham DNS/tunnel tayyorligini tekshiramiz
          if (mainWindow) mainWindow.webContents.send("tunnel-verifying", { tunnelId });
          await waitUntilTunnelReady(url, 10, 2000); // named tunnel'da DNS biroz sekinroq tarqalishi mumkin

          runningTunnels.set(tunnelId, { proc, port, url, proxyServer, proxyPort, ownerId: "local" });
          proc.on("exit", () => {
            proxyServer.close();
            runningTunnels.delete(tunnelId);
            if (mainWindow) mainWindow.webContents.send("tunnel-closed", { tunnelId });
            refreshTrayMenu();
          });
          resolve({ tunnelId, url, port });
        }
      }, 4000);

      proc.on("error", (err) => {
        clearTimeout(timeout);
        proxyServer.close();
        reject(err);
      });
    });
  })();
}

handle("stop-tunnel", async (event, { tunnelId }) => {
  const tunnel = runningTunnels.get(tunnelId);
  if (!tunnel) return { stopped: false };
  tunnel.proc.kill();
  if (tunnel.proxyServer) tunnel.proxyServer.close();
  runningTunnels.delete(tunnelId);
  refreshTrayMenu();
  return { stopped: true };
});

handle("list-tunnels", () => {
  return Array.from(runningTunnels.entries()).map(([id, t]) => ({
    tunnelId: id,
    port: t.port,
    url: t.url,
    protected: !!t.protection,
  }));
});

// -----------------------------------------------------------------
// PRO XUSUSIYAT: so'rovlar tarixini CSV sifatida eksport qilish
// -----------------------------------------------------------------
handle("export-requests", async () => {
  const license = getLicenseState();
  if (license.plan === "free") {
    throw new Error("Exporting request history is a Pro feature. Upgrade in Settings.");
  }

  const allRequests = [];
  for (const [, tunnel] of runningTunnels) {
    if (tunnel.requestLog) allRequests.push(...tunnel.requestLog);
  }
  allRequests.sort((a, b) => a.timestamp - b.timestamp);

  if (allRequests.length === 0) {
    throw new Error("No requests to export yet.");
  }

  const { filePath, canceled } = await dialog.showSaveDialog(mainWindow, {
    title: "Export request history",
    defaultPath: `jprq-requests-${Date.now()}.csv`,
    filters: [{ name: "CSV", extensions: ["csv"] }],
  });

  if (canceled || !filePath) return { exported: false };

  const csvCell = (v) => {
    let s = String(v ?? "");
    // Excel formula injection himoyasi: = + - @ bilan boshlansa ' prefiksi.
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  };
  const header = "timestamp,tunnelId,method,path,status,duration_ms\n";
  const rows = allRequests
    .map((r) => [new Date(r.timestamp).toISOString(), r.tunnelId, r.method, r.path, r.status, r.duration].map(csvCell).join(","))
    .join("\n");

  fs.writeFileSync(filePath, header + rows, "utf-8");
  return { exported: true, filePath, count: allRequests.length };
});

// -----------------------------------------------------------------
// PRO XUSUSIYAT: bitta so'rovning to'liq tafsilotini olish (headers/body)
// -----------------------------------------------------------------
function findRequestEntry(requestId) {
  for (const [tunnelId, tunnel] of runningTunnels) {
    if (!tunnel.requestLog) continue;
    const entry = tunnel.requestLog.find((r) => r.requestId === requestId);
    if (entry) return { tunnel, entry };
  }
  return null;
}

const SENSITIVE_HEADER_RE = /^(authorization|proxy-authorization|cookie|set-cookie|x-api-key|x-auth-token)$/i;

function redactHeaders(headers) {
  const out = {};
  for (const [k, v] of Object.entries(headers || {})) {
    if (!k) continue;
    out[k] = SENSITIVE_HEADER_RE.test(String(k)) ? "[REDACTED]" : v;
  }
  return out;
}

handle("get-request-detail", (event, { requestId }) => {
  const license = getLicenseState();
  if (license.plan === "free") {
    throw new Error("Request inspector is a Pro feature. Upgrade in Settings.");
  }
  const found = findRequestEntry(requestId);
  if (!found) return null;
  const { entry } = found;

  return {
    ...entry,
    requestHeaders: redactHeaders(entry.requestHeaders),
    responseHeaders: redactHeaders(entry.responseHeaders),
    requestBody: safeDecodeBody(entry.requestBody, entry.requestHeaders),
    responseBody: safeDecodeBody(entry.responseBody, entry.responseHeaders),
  };
});

function safeDecodeBody(base64Body, headers) {
  if (!base64Body) return "";
  try {
    const buf = Buffer.from(base64Body, "base64");
    if (buf.length > 200 * 1024) return "(too large to preview — use Export to save the full file)";
    return buf.toString("utf-8");
  } catch (e) {
    return "(binary data)";
  }
}

// -----------------------------------------------------------------
// PRO XUSUSIYAT: WEBHOOK REPLAY — so'rovni xuddi shundayligicha qayta yuborish
// -----------------------------------------------------------------
handle("replay-request", async (event, { requestId }) => {
  const license = getLicenseState();
  if (license.plan === "free") {
    throw new Error("Replaying requests is a Pro feature. Upgrade in Settings.");
  }

  const found = findRequestEntry(requestId);
  if (!found) throw new Error("Original request not found (it may have been trimmed from history).");
  const { tunnel, entry } = found;

  if (!tunnel.proxyPort) throw new Error("This tunnel type doesn't support replay.");
  if (tunnel.ownerId !== "local") throw new Error("Replay is only available for local tunnels.");
  if (!entry.bodyCaptured) throw new Error("Body capture is disabled. Set ALTB_CAPTURE_BODIES=1 and restart ALTB to use replay.");

  const method = String(entry.method || "GET").toUpperCase();
  const allowedMethods = new Set(["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]);
  if (!allowedMethods.has(method)) throw new Error("Replay method is not allowed.");

  const path = typeof entry.path === "string" && entry.path.startsWith("/") && !entry.path.startsWith("//")
    ? entry.path.slice(0, 8192)
    : "/";
  const bodyBuffer = Buffer.from(entry.requestBody || "", "base64");
  if (bodyBuffer.length > 2 * 1024 * 1024) throw new Error("Replay body is too large.");

  // Hop-by-hop / host / content-length headerlarini olib tashlaymiz: yangi so'rov toza bo'lsin.
  const blocked = new Set(["host", "connection", "content-length", "transfer-encoding", "upgrade", "proxy-connection", "keep-alive"]);
  const safeHeaders = {};
  for (const [k, v] of Object.entries(entry.requestHeaders || {})) {
    const key = String(k || "").toLowerCase();
    if (!key || blocked.has(key) || key.startsWith("sec-") || key.startsWith("proxy-")) continue;
    if (typeof v === "string") safeHeaders[key] = v.slice(0, 8192);
    else if (Array.isArray(v)) safeHeaders[key] = v.filter((x) => typeof x === "string").slice(0, 20).map((x) => x.slice(0, 8192));
  }

  return new Promise((resolve, reject) => {
    const replayReq = http.request(
      {
        hostname: "127.0.0.1",
        port: tunnel.proxyPort, // aynan shu tunnel'ning mahalliy proxy portiga qayta yuboriladi
        path,
        method,
        headers: safeHeaders,
        timeout: 15000,
      },
      (res) => {
        const chunks = [];
        let total = 0;
        res.on("data", (c) => {
          total += c.length;
          if (total <= 256 * 1024) chunks.push(c);
        });
        res.on("end", () => {
          resolve({
            status: res.statusCode,
            headers: res.headers,
            bodyText: Buffer.concat(chunks).toString("utf-8").slice(0, 5000),
          });
        });
      }
    );
    replayReq.on("timeout", () => replayReq.destroy(new Error("Replay timed out")));
    replayReq.on("error", (err) => reject(new Error("Replay failed: " + err.message)));
    if (bodyBuffer.length) replayReq.write(bodyBuffer);
    replayReq.end();
  });
});

function isAllowedExternalUrl(raw) {
  let u;
  try { u = new URL(String(raw || "")); } catch (e) { return null; }
  if (u.protocol !== "https:") return null;
  const host = u.hostname.toLowerCase();
  if (!host || host === "localhost" || host === "127.0.0.1" || host === "::1" || host.endsWith(".local") || host.endsWith(".localhost")) return null;
  if (u.username || u.password) return null;

  // Faqat foydalanuvchining o'z faol tunnel hostiga ruxsat (URL path/query'dan qat'i nazar).
  for (const t of runningTunnels.values()) {
    try {
      const tu = new URL(String(t.url || ""));
      if (tu.protocol === "https:" && tu.hostname.toLowerCase() === host) return u.toString();
    } catch (e) {}
  }

  const path = u.pathname || "/";
  const allowedExact = new Set([
    "altb-project.vercel.app",
    "accounts.google.com",
    "oauth2.googleapis.com",
    "www.googleapis.com",
  ]);
  if (allowedExact.has(host)) return u.toString();

  // GitHub: faqat release/download/device-login yo'llari.
  if (host === "github.com") {
    if (/^\/login\/device(\/|$)/.test(path)) return u.toString();
    if (/^\/turdimurodovbehruz2012-code\/altb\/releases(\/|$)/.test(path)) return u.toString();
    return null;
  }
  if (host === "raw.githubusercontent.com" || host === "objects.githubusercontent.com" || host === "release-assets.githubusercontent.com") {
    // Release asset hostlari faqat shu repo release oqimi uchun.
    if (/\/turdimurodovbehruz2012-code\/altb(\/|$)/.test(path) || host === "release-assets.githubusercontent.com") return u.toString();
    return null;
  }
  if (host === "api.github.com") return null;
  return null;
}

function safeOpenExternal(raw) {
  const safe = isAllowedExternalUrl(raw);
  if (!safe) throw new Error("Link host is not allowed");
  return shell.openExternal(safe);
}

handle("open-external", (event, url) => safeOpenExternal(url));


handle("get-onboarding-seen", () => store.get("onboardingSeen", false));
handle("mark-onboarding-seen", () => { store.set("onboardingSeen", true); return true; });

// -----------------------------------------------------------------
// PORTNI AVTOMATIK ANIQLASH — foydalanuvchi port raqamini bilishi shart emas
// -----------------------------------------------------------------
// Eng ko'p ishlatiladigan dasturlash freymvorklari standart ishlatadigan
// portlarni tekshiramiz (Django, React, Vite, Next.js, Node/Express, va h.k.)
const COMMON_DEV_PORTS = [
  { port: 3000, label: "React / Next.js / Node" },
  { port: 3001, label: "React (alt)" },
  { port: 4200, label: "Angular" },
  { port: 5000, label: "Flask" },
  { port: 5173, label: "Vite" },
  { port: 5174, label: "Vite (alt)" },
  { port: 8000, label: "Django" },
  { port: 8001, label: "Django (alt)" },
  { port: 8080, label: "Java / generic" },
  { port: 8888, label: "Jupyter / generic" },
  { port: 4000, label: "Phoenix / generic" },
  { port: 9000, label: "PHP / generic" },
];

function checkPortOpen(port, timeoutMs = 200) {
  return new Promise((resolve) => {
    const socket = new net.Socket();
    let done = false;

    const finish = (isOpen) => {
      if (done) return;
      done = true;
      socket.destroy();
      resolve(isOpen);
    };

    socket.setTimeout(timeoutMs);
    socket.once("connect", () => finish(true));
    socket.once("timeout", () => finish(false));
    socket.once("error", () => finish(false));
    socket.connect(port, "127.0.0.1");
  });
}

handle("scan-local-ports", async () => {
  const results = await Promise.all(
    COMMON_DEV_PORTS.map(async ({ port, label }) => ({
      port, label, open: await checkPortOpen(port),
    }))
  );
  return results.filter((r) => r.open);
});

