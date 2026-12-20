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
const crypto = require("crypto");

const VERSION = "1.0.0";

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

function printHelp() {
  console.log(`
ALTB CLI v${VERSION} — expose a local port to the internet

Usage:
  altb http <port>                    Start a tunnel to localhost:<port>
  altb http <port> --domain=<host>     Use your own domain (requires "altb login" first)
  altb login                           Connect your Cloudflare account for custom domains
  altb --version                       Show version
  altb --help                          Show this message

Examples:
  altb http 3000
  altb http 8000 --domain=api.mysite.dev
`);
}

// -----------------------------------------------------------------
// cloudflared BINARY'sini topish / avtomatik yuklab olish
// (Electron ilovadagi bilan bir xil mantiq, GUI'siz versiyasi)
// -----------------------------------------------------------------
function getConfigDir() {
  const dir = path.join(os.homedir(), ".altb-cli");
  fs.mkdirSync(dir, { recursive: true });
  return dir;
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
const command = args[0];

if (!command || command === "--help" || command === "-h") {
  printHelp();
} else if (command === "--version" || command === "-v") {
  console.log(`altb v${VERSION}`);
} else if (command === "login") {
  runLogin();
} else if (command === "http") {
  const port = args[1];
  const domainArg = args.find((a) => a.startsWith("--domain="));
  const domain = domainArg ? domainArg.slice("--domain=".length) : null;
  runHttp(port, domain);
} else {
  console.error(`Unknown command: ${command}\n`);
  printHelp();
  process.exit(1);
}
