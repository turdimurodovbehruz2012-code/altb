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

const VERSION = "1.0.0";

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
  return fs.existsSync(binPath) ? binPath : null;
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
    const file = fs.createWriteStream(dest);

    console.log("First run — downloading cloudflared (one-time, ~40MB)...");

    function get(u) {
      https.get(u, (res) => {
        if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
          return get(res.headers.location);
        }
        if (res.statusCode !== 200) {
          reject(new Error(`Download failed: ${res.statusCode}`));
          return;
        }
        res.pipe(file);
        file.on("finish", () => {
          file.close();
          if (platform !== "win32") fs.chmodSync(dest, 0o755);
          console.log("Done.\n");
          resolve(dest);
        });
      }).on("error", reject);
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
  if (!port || isNaN(Number(port))) {
    console.error("Usage: altb http <port>");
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
  const domain = domainArg ? domainArg.split("=")[1] : null;
  runHttp(port, domain);
} else {
  console.error(`Unknown command: ${command}\n`);
  printHelp();
  process.exit(1);
}
