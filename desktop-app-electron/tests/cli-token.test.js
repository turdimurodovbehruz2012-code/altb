// desktop-app-electron/tests/cli-token.test.js — CLI token IPC xavfsizligi
const fs = require("fs"), path = require("path"), assert = require("assert");
const main = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const preload = fs.readFileSync(path.join(__dirname, "..", "preload.js"), "utf8");
const renderer = fs.readFileSync(path.join(__dirname, "..", "renderer", "index.html"), "utf8");

// Handler guarded wrapper orqali ro'yxatdan o'tgan va tokenni renderer'ga qaytarmaydi.
const handler = main.slice(main.indexOf('handle("copy-cli-token"'), main.indexOf('handle("sign-out"'));
assert(handler.startsWith('handle("copy-cli-token"'), "copy-cli-token must use guarded handle()");
assert(/getSecret\("accountToken"\)/.test(handler), "token must be read from secure storage");
assert(/clipboard\.writeText\(token\)/.test(handler), "token must go directly to clipboard");
assert(!/return\s*\{\s*ok:\s*true,\s*token\s*\}/.test(handler), "token must never be returned to renderer");
assert(!/console\.log\([^)]*token/.test(handler), "token must never be logged");
assert(/if \(!token\) return \{ ok: false, error: "Sign in first\." \};/.test(handler), "must fail closed when signed out");

// Preload faqat funksiyani exposure qiladi, token qiymatini emas.
assert(/copyCliToken:\s*\(\)\s*=>\s*ipcRenderer\.invoke\("copy-cli-token"\)/.test(preload), "preload must expose only the IPC call");
assert(!/accountToken/.test(preload), "preload must not touch accountToken");

// Renderer UI xabarlari i18n lug'atida bor.
assert(/copyCliToken\(\)/.test(renderer), "renderer must call copyCliToken()");
for (const phrase of [
  "CLI login token",
  "Copy CLI token",
  "CLI token copied",
  "Use this token in terminal for",
]) {
  assert(renderer.includes(phrase), "renderer must include: " + phrase);
}

console.log("CLI token IPC security test passed");
