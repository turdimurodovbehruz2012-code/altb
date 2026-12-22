// desktop-app-electron/tests/basic-auth-throttle.test.js — Basic Auth brute-force himoyasi
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");

const from = src.indexOf("const AUTH_FAIL_LIMIT =");
const to = src.indexOf("function createLocalProxy(");
assert(from >= 0 && to > from, "authThrottle helper block not found");
const { authThrottle } = new Function(src.slice(from, to) + "\nreturn { authThrottle };")();

const t0 = 1_000_000;
// 10 muvaffaqiyatsiz urinishdan keyin 11-bloklanadi.
for (let i = 0; i < 10; i++) assert.strictEqual(authThrottle("203.0.113.9", t0 + i, true), true);
assert.strictEqual(authThrottle("203.0.113.9", t0 + 10), false, "11th attempt within window blocked");
// Boshqa IP ta'sirlanmaydi.
assert.strictEqual(authThrottle("203.0.113.10", t0 + 10), true, "other IP unaffected");
// Muvaffaqiyatli kirish hisoblagichni oshirmaydi.
assert.strictEqual(authThrottle("203.0.113.9", t0 + 10, false), false);
assert.strictEqual(authThrottle("203.0.113.10", t0 + 11, true), true);
// 60 s oynadan keyin qayta ruxsat.
assert.strictEqual(authThrottle("203.0.113.9", t0 + 61000), true, "window resets after 60s");

// Proxy ulanishi: X-Forwarded-For asosida kalit, 429 + Retry-After, constant-time solishtirish.
assert(/String\(req\.headers\["x-forwarded-for"\] \|\| ""\)\.split\(","\)\[0\]/.test(src), "key uses forwarded client IP");
assert(/if \(!authThrottle\(failKey\)\)/.test(src), "proxy checks throttle before auth");
assert(/authThrottle\(failKey, Date\.now\(\), true\)/.test(src), "failed auth is recorded");
assert(/Retry-After": "60"/.test(src), "throttled response includes Retry-After");
assert(/crypto\.timingSafeEqual\(a, b\)/.test(src), "Basic Auth comparison stays constant-time");
const upgrade = src.slice(src.indexOf('server.on("upgrade"'), src.indexOf("server.listen(0, \"127.0.0.1\"", src.indexOf('server.on("upgrade"')));
assert(/if \(!authThrottle\(failKey\)\)/.test(upgrade), "WS upgrade enforces auth throttle too");
assert(/429 Too Many Requests/.test(upgrade), "WS upgrade returns 429 when throttled");

console.log("Basic Auth throttle test passed");
