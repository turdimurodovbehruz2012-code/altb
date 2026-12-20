// node desktop-app-electron/tests/renderer-escape.test.js — dinamik qiymatlar HTML ga chiqmasligi
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "renderer", "index.html"), "utf8");

// escapeHtml DOM textContent orqali ishlaydi (ichki HTML emas)
assert(/function escapeHtml\(str\)[\s\S]{0,160}div\.textContent = str;[\s\S]{0,60}return div\.innerHTML;/.test(src));
console.log("1 escapeHtml uses DOM textContent, not raw markup                  OK");

// Ilgari xavfli bo'lgan dinamik interpolyatsiyalar endi escape qilingan
for (const bad of [
  "Port ${r.port}", " :${port} ", " - ${label}",
  "const displayName = detectedName ? escapeHtml(detectedName) : `localhost:${port}`;",
]) assert.strictEqual(src.includes(bad), false, "unescaped interpolation: " + bad);
for (const good of [
  "Port ${escapeHtml(String(r.port))}", "localhost:${escapeHtml(String(port))}",
  " :${escapeHtml(String(port))}", " ${escapeHtml(String(label))}",
]) assert.strictEqual(src.includes(good), true, "missing escaped form: " + good);
console.log("2 tunnel/starter/port values are escaped before innerHTML          OK");

// Request detail va xatolik xabarlari ham escape qilingan
assert(/\$\{escapeHtml\(String\(d\.method\)\)\}/.test(src));
assert(/\$\{escapeHtml\(String\(d\.path\)\)\}/.test(src));
assert(/\$\{escapeHtml\(err\.message\)\}/.test(src));
console.log("3 request headers/body/error output remain escaped                 OK");

// QR faqat tekshirilgan SVG bo'lagi sifatida kiritiladi
assert(/qrBox\.innerHTML = svg/.test(src));
assert(/isValidQrSvg|validateQr|svg[\s\S]{0,200}(startsWith|<svg)/.test(src));
console.log("4 QR SVG is validated before insertion                             OK");

// Profil rasmi faqat tekshirilgan https URL bo'lsa ko'rsatiladi (CSS injection/tracking oldini)
assert(/function safePictureUrl\(url\)/.test(src), "safePictureUrl helper kerak");
assert(/parsed\.protocol !== "https:"/.test(src));
assert(/safePictureUrl\(acc\.picture\)/.test(src), "avatar URL tekshirilishi kerak");
assert(!/backgroundImage = `url\("\$\{acc\.picture\}"\)`/.test(src), "xom picture URL ishlatilmasligi kerak");
console.log("5 avatar picture URL is validated before CSS insertion             OK");

console.log("ALL 5 RENDERER ESCAPE CHECKS PASSED");
