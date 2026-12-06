// node desktop-app-electron/tests/prefs.test.js — main.js dagi HAQIQIY getPrefs/setPref
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const grab = (sig) => { const s = src.indexOf(sig); assert(s >= 0, sig + " not found"); return src.slice(s, src.indexOf("\n}\n", s) + 3); };
const code = grab("function getPrefs()") + "\n" + grab("function setPref(");
function make({ platform = "win32", packaged = true, initial = {} } = {}) {
  const m = new Map(Object.entries(initial)), loginCalls = [];
  const store = { get: (k, d) => (m.has(k) ? m.get(k) : d), set: (k, v) => m.set(k, v) };
  const app = { isPackaged: packaged, setLoginItemSettings: (o) => loginCalls.push(o) };
  const api = new Function("store", "app", "process", code + "\nreturn { getPrefs, setPref };")(store, app, { platform });
  return { ...api, m, loginCalls };
}
let a = make();
assert.deepStrictEqual(a.getPrefs(), { autoUpdate: true, launchAtLogin: false, loginSupported: true });
assert.strictEqual(make({ platform: "darwin" }).getPrefs().loginSupported, true);
assert.strictEqual(make({ platform: "linux" }).getPrefs().loginSupported, false);
console.log("1 defaults: updates on, login off, Linux has no launch-at-login  OK");
assert(a.setPref("autoUpdate", false)); assert.strictEqual(a.getPrefs().autoUpdate, false);
assert(a.setPref("autoUpdate", true)); assert.strictEqual(a.getPrefs().autoUpdate, true);
console.log("2 auto-update preference persists both ways                      OK");
a = make(); assert(a.setPref("launchAtLogin", true));
assert.deepStrictEqual(a.loginCalls, [{ openAtLogin: true }]); assert.strictEqual(a.getPrefs().launchAtLogin, true);
a.setPref("launchAtLogin", false); assert.deepStrictEqual(a.loginCalls[1], { openAtLogin: false });
console.log("3 launch-at-login is passed to the OS when packaged              OK");
a = make({ packaged: false }); a.setPref("launchAtLogin", true);
assert.strictEqual(a.loginCalls.length, 0); assert.strictEqual(a.getPrefs().launchAtLogin, true);
console.log("4 dev run never registers electron.exe as a startup item         OK");
a = make(); const before = [...a.m.keys()].length;
assert.strictEqual(a.setPref("rateLimit", true), false); assert.strictEqual(a.setPref("__proto__", 1), false);
assert.strictEqual([...a.m.keys()].length, before);
console.log("5 unknown keys are refused and store nothing                     OK");
a = make(); a.setPref("autoUpdate", 0); assert.strictEqual(a.getPrefs().autoUpdate, false);
a.setPref("launchAtLogin", "yes"); assert.strictEqual(a.getPrefs().launchAtLogin, true);
console.log("6 values are coerced to booleans                                 OK");
assert(/maybeCheck\s*=\s*\(\)\s*=>\s*\{\s*if \(store\.get\("autoUpdate", true\) !== false\)/.test(src));
console.log("7 the updater actually reads the preference                      OK");
console.log("ALL 7 PREFS CHECKS PASSED (real main.js functions)");
