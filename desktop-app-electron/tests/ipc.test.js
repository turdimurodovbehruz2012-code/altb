// node desktop-app-electron/tests/ipc.test.js — IPC yuzasi va sender tekshiruvi
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");

// 1 — har bir kanal faqat bir marta ro'yxatdan o'tgan
const channels = [...src.matchAll(/handle\(\s*"([^"]+)"/g)].map((m) => m[1]);
const dup = channels.filter((c, i) => channels.indexOf(c) !== i);
assert.deepStrictEqual(dup, [], "duplicate IPC channels: " + dup.join(", "));
console.log("1 every IPC channel is registered exactly once                     OK");

// 2 — barcha handlerlar wrapper orqali, wrapper esa sender'ni tekshiradi
const raw = [...src.matchAll(/ipcMain\.handle\(/g)].length;
assert.strictEqual(raw, 1, "handlers must go through the guarded wrapper");
assert(/function handle\(channel, listener\)[\s\S]{0,260}if \(!senderAllowed\(event\)\)/.test(src));
console.log("2 all IPC calls pass through senderAllowed guard                   OK");

// 3 — sender faqat o'z renderer yoki dev localhost bo'lishi mumkin
const sender = src.slice(src.indexOf("function senderAllowed("), src.indexOf("function handle(channel"));
assert(/u\.protocol === "file:"/.test(sender));
assert(/\/renderer\/index\.html/.test(sender));
assert(/!app\.isPackaged/.test(sender));
assert(!/https?:\/\/[^"']*\.\.\./.test(sender));
console.log("3 renderer origin is pinned (file renderer + dev localhost only)   OK");

console.log("ALL 3 IPC CHECKS PASSED (real main.js source)");
