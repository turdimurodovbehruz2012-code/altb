const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const cfgPath = path.join(__dirname, "..", "google-config.json");
const cfg = JSON.parse(fs.readFileSync(cfgPath, "utf8"));

assert(Object.prototype.hasOwnProperty.call(cfg, "client_id"), "google-config.json must provide a public client_id");
assert(!Object.prototype.hasOwnProperty.call(cfg, "client_secret"), "google-config.json must not contain a client secret");
assert(!/GOOGLE_CLIENT_SECRET/.test(src), "main.js must not read/store an OAuth client secret");
assert(!/client_secret/.test(src), "main.js must not send an OAuth client secret from the packaged desktop app");
assert(/code_verifier: verifier/.test(src), "desktop OAuth must use PKCE");

console.log("google public client test passed");
