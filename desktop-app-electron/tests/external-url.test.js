const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");

// open-external IPC is allowlisted
assert(/handle\("open-external", \(event, url\) => safeOpenExternal\(url\)\);/.test(src), "open-external must use safeOpenExternal");
assert(!/shell\.openExternal\(url\);/.test(src.replace(/return shell\.openExternal\(safe\);/, "")), "raw shell.openExternal(url) must not remain");

// Google/GitHub auth must not bypass allowlist
assert(/safeOpenExternal\(authUrl\);/.test(src), "google auth must use safeOpenExternal");
assert(/safeOpenExternal\(verificationUri\);/.test(src), "github device verification must use safeOpenExternal");

// window-open handlers must use allowlist
const windowOpenCount = (src.match(/safeOpenExternal\(url\)/g) || []).length;
assert(windowOpenCount >= 3, "window-open handlers should route through safeOpenExternal");

// allowlist function is host/path constrained
const fn = src.slice(src.indexOf("function isAllowedExternalUrl"), src.indexOf("function safeOpenExternal"));
assert(/runningTunnels\.values\(\)/.test(fn), "active tunnel hosts must be allowed");
assert(/login\\\/device/.test(fn), "github device path must be allowed");
assert(/turdimurodovbehruz2012-code\\\/altb\\\/releases/.test(fn), "only ALTB release path should be allowed");
assert(!/allowedHosts\.has\(host\)\) return u\.toString\(\);\s*$/m.test(fn), "must not allow whole host blindly except explicit cases");

console.log("external-url allowlist test passed");
