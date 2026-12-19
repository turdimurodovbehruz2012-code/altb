// Windows'da cloudflared o'z-o'zidan konsol oynasi ochmasligi shart.
const fs = require("fs");
const path = require("path");
const assert = require("assert");

const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
let passed = 0;
const ok = (cond, label) => { assert.ok(cond, label); passed++; console.log("  ok  " + label); };

const spots = [];
let from = 0;
while ((from = src.indexOf("spawn(", from)) !== -1) {
  spots.push(from);
  from += 6;
}
ok(spots.length === 5, `barcha cloudflared spawn'lari topildi (${spots.length})`);

for (let i = 0; i < spots.length; i++) {
  const end = i + 1 < spots.length ? spots[i + 1] : src.length;
  const snippet = src.slice(spots[i], Math.min(end, spots[i] + 700));
  ok(snippet.includes("windowsHide: true"), `spawn #${i + 1} windowsHide o'rnatilgan`);
}

// Hech qayerda 'stdio: inherit' bilan tashqi konsol ochilmasligi kerak (Electron tomonida).
ok(!/spawn\([^)]*stdio:\s*["']inherit["']/.test(src), "Electron tomonida inherit stdio yo'q");

console.log(`\n${passed} ta spawn tekshiruvi o'tdi`);
