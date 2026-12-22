// desktop-app-electron/tests/ws-parse.test.js — WS va litsenziya JSON parse himoyasi
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");

// JSON.parse("null") -> null; msg.type o'qish main process'ni ishdan chiqarardi (DoS).
assert(/JSON\.parse\(raw\.toString\(\)\); \} catch \(e\) \{ return; \}\s*if \(!msg \|\| typeof msg !== "object" \|\| Array\.isArray\(msg\)\) return;/.test(src),
  "WS message handler must reject null/array/primitive JSON payloads");
assert(/if \(!lic \|\| typeof lic !== "object" \|\| Array\.isArray\(lic\)\) lic = freeLicense\(\);/.test(src),
  "corrupt license object must fall back to free license");

console.log("WS/license JSON parse guard test passed");
