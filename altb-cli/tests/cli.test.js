// node altb-cli/tests/cli.test.js — real bin/altb.js dagi himoya funksiyalarini sinaydi
const fs = require("fs"), path = require("path"), os = require("os"), assert = require("assert");
const crypto = require("crypto");
const src = fs.readFileSync(path.join(__dirname, "..", "bin", "altb.js"), "utf8");

const from = src.indexOf("// Trust boundary:");
const to = src.indexOf("function getConfigDir()");
assert(from >= 0 && to > from, "helper block not found");
const code = src.slice(from, to);
const h = new Function("fs", "crypto", code + "\nreturn { isValidPort, isValidDomain, isTrustedDownloadUrl, sha256Matches };")(fs, crypto);

// 1 — port faqat 1..65535 butun son
for (const ok of ["1", "3000", "65535", 8000]) assert.strictEqual(h.isValidPort(ok), true, "valid " + ok);
for (const bad of ["0", "65536", "-1", "80.5", "3e3", "abc", "", " 3000 ", null, undefined]) {
  assert.strictEqual(h.isValidPort(bad), false, "invalid " + bad);
}
console.log("1 port range validation                                          OK");

// 2 — domain: pastki registrli DNS nomi, kamida bir nuqta, punycode yo'q
for (const ok of ["api.example.com", "MY.Site.DEV", "a.b.dev"]) assert.strictEqual(h.isValidDomain(ok), true, "valid " + ok);
for (const bad of [
  "localhost", "foo", "-bad.example.com", "bad_.example.com", "a..com",
  "a.example.com.", "xn--e1afmkfd.xn--p1ai", "a.example.123",
  "a".repeat(250) + ".com", "", null,
]) assert.strictEqual(h.isValidDomain(bad), false, "invalid " + bad);
console.log("2 domain validation blocks IDN/punycode and malformed hosts       OK");

// 3 — yuklab olish faqat ishonchli host va https (har bir redirect hop)
for (const ok of [
  "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
  "https://objects.githubusercontent.com/a",
  "https://release-assets.githubusercontent.com/b",
]) assert.strictEqual(h.isTrustedDownloadUrl(ok), true, "trusted " + ok);
for (const bad of [
  "http://github.com/a", "https://evil.com/a", "https://github.com.evil.com/a",
  "https://github.com:8443/a", "javascript:alert(1)", "not a url", "", null,
]) assert.strictEqual(h.isTrustedDownloadUrl(bad), false, "untrusted " + bad);
console.log("3 download trust boundary (https + host allowlist)                OK");

// 4 — ixtiyoriy SHA256 pin haqiqatan fayl tarkibini tekshiradi
const tmp = path.join(os.tmpdir(), "altb-cli-sha-test-" + process.pid);
fs.writeFileSync(tmp, "cloudflared-binary-content");
const digest = crypto.createHash("sha256").update(fs.readFileSync(tmp)).digest("hex");
assert.strictEqual(h.sha256Matches(tmp, digest), true);
assert.strictEqual(h.sha256Matches(tmp, "sha256:" + digest.toUpperCase()), true);
assert.strictEqual(h.sha256Matches(tmp, "0".repeat(64)), false);
assert.strictEqual(h.sha256Matches(tmp, "not-a-digest"), false);
fs.unlinkSync(tmp);
console.log("4 optional SHA256 pin verifies the binary                         OK");

// 5 — yuklab olish kodi atomic rename, redirect limit va pin ishlatadi
assert(/fs\.renameSync\(tmp, dest\)/.test(src));
assert(/isTrustedDownloadUrl\(u\)/.test(src));
assert(/redirects >= MAX_REDIRECTS/.test(src));
assert(/process\.env\.ALTB_CLOUDFLARED_SHA256/.test(src));
assert(/MAX_DOWNLOAD_BYTES/.test(src) && /MIN_DOWNLOAD_BYTES/.test(src));
console.log("5 atomic rename, redirect cap, size and checksum guards in place   OK");

// 6 — CLI kirishi yangi validatsiyalarni chaqiradi
assert(/if \(!isValidPort\(port\)\)/.test(src));
assert(/!isValidDomain\(domain\)/.test(src));
assert(/domainArg\.slice\("--domain="\.length\)/.test(src));
console.log("6 CLI entry point enforces validation before spawning tunnel      OK");


// 7 ? ALTB relay rejimi (https/share) va token login
assert(/command === "https" \|\| command === "share"/.test(src));
assert(/runHttps\(port, name, relayDomain\)/.test(src));
assert(/normalizeSubdomain\(/.test(src));
assert(/isValidSubdomain\(/.test(src));
assert(/type: "register"/.test(src));
assert(/subdomain: name/.test(src));
assert(/config\.json/.test(src));
assert(/altb login-token/.test(src));
assert(/process\.env\.ALTB_TOKEN/.test(src));
assert(/DEFAULT_RELAY_DOMAIN/.test(src));
assert(/renameSync\(tmp, target\)/.test(src) || /renameSync\(tmp,target\)/.test(src));
assert(/readStdinTrimmed/.test(src) && /token === "-"/.test(src));
assert(/function runStatus/.test(src));
assert(/maskToken\(/.test(src));
assert(!/console\.log\(\s*token\s*\)/.test(src));
console.log("7 ALTB relay https command + token login wiring present            OK");

// 8 ? subdomen normalizatsiya/validatsiya (real koddan)
const from2 = src.indexOf("function normalizeSubdomain(");
const to2 = src.indexOf("function promptLine(");
assert(from2 >= 0 && to2 > from2, "subdomain helper block not found");
const h2 = new Function("DEFAULT_RELAY_DOMAIN", src.slice(from2, to2) + "\nreturn { normalizeSubdomain, isValidSubdomain };")("altb.bbroot.com");
assert.strictEqual(h2.normalizeSubdomain("MyApp", "altb.bbroot.com"), "myapp");
assert.strictEqual(h2.normalizeSubdomain("myapp.altb.bbroot.com", "altb.bbroot.com"), "myapp");
assert.strictEqual(h2.normalizeSubdomain("https://myapp.altb.bbroot.com/", "altb.bbroot.com"), "myapp");
assert.strictEqual(h2.normalizeSubdomain("  my-app  ", "altb.bbroot.com"), "my-app");
assert.strictEqual(h2.normalizeSubdomain("", "altb.bbroot.com"), "");
assert.strictEqual(h2.isValidSubdomain("myapp"), true);
assert.strictEqual(h2.isValidSubdomain("my-app-123"), true);
assert.strictEqual(h2.isValidSubdomain("ab"), false);
assert.strictEqual(h2.isValidSubdomain("-bad"), false);
assert.strictEqual(h2.isValidSubdomain("bad-"), false);
assert.strictEqual(h2.isValidSubdomain("bad_name"), false);
assert.strictEqual(h2.isValidSubdomain("a".repeat(31)), false);
assert.strictEqual(h2.isValidSubdomain("abc"), true);
console.log("8 subdomain normalize/validate helpers                             OK");

// 9 ? WS xabarida JSON "null" kelsa ham CLI ishdan chiqmasligi shart
assert(/JSON\.parse\(raw\.toString\(\)\); \} catch \(e\) \{ return; \}\s*if \(!msg \|\| typeof msg !== "object" \|\| Array\.isArray\(msg\)\) return;/.test(src));
console.log("9 WS message object guard (no null-payload crash)                   OK");

console.log("ALL 9 CLI CHECKS PASSED (real bin/altb.js code)");
