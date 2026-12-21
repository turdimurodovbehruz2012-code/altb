const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const renderer = fs.readFileSync(path.join(__dirname, "..", "renderer", "index.html"), "utf8");

// Default: request/response bodies and sensitive headers are not stored in memory.
assert(/ALTB_CAPTURE_BODIES/.test(src), "body capture must be opt-in via ALTB_CAPTURE_BODIES");
assert(/ALTB_CAPTURE_SENSITIVE_HEADERS/.test(src), "sensitive header capture must be opt-in");
assert(/if \(!CAPTURE_BODIES\) return;/.test(src), "body chunks must not be stored by default");
assert(/headers: originalHeaders/.test(src), "proxy must forward original headers");
assert(/requestHeaders: storedRequestHeaders/.test(src), "log must use redacted headers");
assert(/responseHeaders: CAPTURE_SENSITIVE_HEADERS \? \{ \.\.\.targetRes\.headers \} : redactHeaders\(targetRes\.headers\)/.test(src));

// Replay must not silently send an empty body when capture was disabled.
assert(/if \(!entry\.bodyCaptured\) throw new Error\(/.test(src), "replay must refuse when body capture was off");

// New EN error string is translated in the i18n dictionary.
assert(renderer.includes("Body capture is disabled. Set ALTB_CAPTURE_BODIES=1 and restart ALTB to use replay."));

console.log("request privacy minimization test passed");
