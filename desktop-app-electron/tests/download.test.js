// node desktop-app-electron/tests/download.test.js — cloudflared yuklab olish himoyasi
const fs = require("fs"), path = require("path"), os = require("os"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");

const from = src.indexOf("function sha256Matches(");
const to = src.indexOf("function downloadCloudflared()", from);
assert(from >= 0 && to > from, "download helper block not found");
const code = src.slice(from, to);
const sha256Matches = new Function("fs", "require", code + "\nreturn sha256Matches;")(fs, require);

// 1 — ixtiyoriy SHA256 pin haqiqatan fayl tarkibini tekshiradi
const tmp = path.join(os.tmpdir(), "altb-desktop-sha-test-" + process.pid);
fs.writeFileSync(tmp, "cloudflared-binary-content");
const digest = require("crypto").createHash("sha256").update(fs.readFileSync(tmp)).digest("hex");
assert.strictEqual(sha256Matches(tmp, digest), true);
assert.strictEqual(sha256Matches(tmp, "sha256:" + digest.toUpperCase()), true);
assert.strictEqual(sha256Matches(tmp, "0".repeat(64)), false);
assert.strictEqual(sha256Matches(tmp, "bad"), false);
fs.unlinkSync(tmp);
console.log("1 optional SHA256 pin verifies the binary                         OK");

// 2 — ishonch chegarasi: faqat aniq GitHub hostlari, https, 443
const block = src.slice(src.indexOf("function downloadCloudflared()"), src.indexOf("async function ensureCloudflared()"));
assert(/const trustedHosts = new Set\(\[/.test(block));
assert(/"github\.com"/.test(block) && /"objects\.githubusercontent\.com"/.test(block));
assert(/"release-assets\.githubusercontent\.com"/.test(block));
assert(!/"githubusercontent\.com"/.test(block)); // keng host endi yo'q
assert(/parsed\.protocol !== "https:"/.test(block));
assert(/parsed\.port && parsed\.port !== "443"/.test(block));
assert(/trustedHosts\.has\(parsed\.hostname\.toLowerCase\(\)\)/.test(block));
console.log("2 exact https host allowlist on every redirect hop                 OK");

// 3 — redirect/hajm/atomic rename/checksum himoyalari mavjud
assert(/redirects > 5/.test(block));
assert(/claimed > 100 \* 1024 \* 1024/.test(block));
assert(/bytes > 100 \* 1024 \* 1024/.test(block));
assert(/bytes < 1024 \* 1024/.test(block));
assert(/fs\.renameSync\(tmp, dest\)/.test(block));
assert(/ALTB_CLOUDFLARED_SHA256/.test(block));
assert(/file\.on\("error", fail\)/.test(block));
console.log("3 redirect cap, size limits, checksum and atomic rename             OK");

console.log("ALL 3 DOWNLOAD CHECKS PASSED (real main.js code)");
