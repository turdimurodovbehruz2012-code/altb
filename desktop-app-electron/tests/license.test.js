// node desktop-app-electron/tests/license.test.js — main.js dagi HAQIQIY litsenziya funksiyalari
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8");
const grab = (sig) => { const s = src.indexOf(sig); assert(s >= 0, sig + " not found"); return src.slice(s, src.indexOf("\n}\n", s) + 3); };
const consts = ["PLAN_LIMITS", "LICENSE_RANK"].map((n) => src.match(new RegExp("const " + n + " = [^;]+;"))[0]).join("\n");
const fns = ["function freeLicense()", "function getLicenseState()", "function getDeviceId()", "function pickBetterLicense(",
             "function signOutLocal()", "async function syncLicenseFromAccount()"].map(grab).join("\n");

function make(initial, http) {
  const m = new Map(Object.entries(initial || {}));
  const store = { get: (k, d) => (m.has(k) ? m.get(k) : d), set: (k, v) => m.set(k, v), delete: (k) => m.delete(k) };
  const calls = [];
  const httpPostJson = async (url, body) => { calls.push({ url, body }); return http(url, body); };
  const api = new Function("store", "httpPostJson", "apiBase", "require", "Date",
    consts + "\n" + fns + "\nreturn { freeLicense, getLicenseState, getDeviceId, pickBetterLicense, signOutLocal, syncLicenseFromAccount };"
  )(store, httpPostJson, () => "http://x/api", require, Date);
  return { ...api, m, calls };
}
const DAY = 86400000, iso = (d) => new Date(Date.now() + d * DAY).toISOString();
const PRO_KEY = { source: "key", plan: "pro", tunnelLimit: 4, key: "K-1", expiresAt: iso(10) };
const PRO_ACC = { source: "account", plan: "pro", tunnelLimit: 4, key: "K-2", expiresAt: iso(10) };
const ok = (license, token) => async () => ({ status: 200, body: { license, token } });
const remote = (plan, days, key = "K-R") => ({ key, plan, tunnel_limit: plan === "team" ? 9999 : 4, expires_at: iso(days) });

(async () => {
  // 1 expiry
  let a = make({}, null);
  assert.strictEqual(a.getLicenseState().plan, "free"); assert.strictEqual(a.getLicenseState().tunnelLimit, 1);
  a = make({ license: PRO_KEY }, null); assert.deepStrictEqual(a.getLicenseState(), PRO_KEY);
  const expired = { ...PRO_KEY, expiresAt: iso(-1) };
  a = make({ license: expired }, null);
  const st = a.getLicenseState();
  assert(st.plan === "free" && st.tunnelLimit === 1 && st.expired === true && st.key === "K-1");
  assert.deepStrictEqual(a.m.get("license"), expired);
  console.log("1 expired Pro is treated as Free (record kept)           OK");

  // 2 no token
  a = make({}, async () => { throw new Error("must not be called"); });
  assert.deepStrictEqual(await a.syncLicenseFromAccount(), { synced: false, reason: "no-token" }); assert.strictEqual(a.calls.length, 0);
  console.log("2 no token -> no network call at all                     OK");

  // 3 account license applied, token refreshed, only the token is sent
  a = make({ accountToken: "old" }, ok(remote("pro", 20), "fresh"));
  let r = await a.syncLicenseFromAccount();
  assert(r.synced && r.changed && r.plan === "pro");
  assert.strictEqual(a.m.get("license").source, "account"); assert.strictEqual(a.m.get("accountToken"), "fresh");
  assert.deepStrictEqual(a.calls[0], { url: "http://x/api/license/mine/", body: { token: "old" } });
  console.log("3 account Pro applied; token refreshed; only token sent  OK");

  // 4/5 server says "no license"
  a = make({ accountToken: "t", license: PRO_KEY }, ok(null, "t2"));
  r = await a.syncLicenseFromAccount(); assert(r.synced && !r.changed && r.plan === "pro");
  a = make({ accountToken: "t", license: PRO_ACC }, ok(null, "t2"));
  r = await a.syncLicenseFromAccount(); assert(r.synced && r.changed && r.plan === "free");
  console.log("4 no account license: key-based Pro kept, account Pro revoked OK");

  // 6 401
  a = make({ accountToken: "t", accountEmail: "e", accountName: "n", accountPicture: "p", license: PRO_KEY }, async () => ({ status: 401, body: {} }));
  r = await a.syncLicenseFromAccount();
  assert.deepStrictEqual(r, { synced: false, reauth: true });
  for (const k of ["accountToken", "accountEmail", "accountName", "accountPicture"]) assert(!a.m.has(k), k);
  assert.deepStrictEqual(a.m.get("license"), PRO_KEY);
  a = make({ accountToken: "t", license: PRO_ACC }, async () => ({ status: 401, body: {} }));
  await a.syncLicenseFromAccount(); assert.strictEqual(a.getLicenseState().plan, "free");
  console.log("5 401 -> signed out; key Pro kept, account Pro dropped    OK");

  // 7 offline / 8 server error keep everything
  a = make({ accountToken: "t", accountEmail: "e", license: PRO_ACC }, async () => { throw new Error("ECONNRESET"); });
  r = await a.syncLicenseFromAccount(); assert(r.offline && !r.synced);
  assert(a.m.get("accountToken") === "t" && a.getLicenseState().plan === "pro");
  a = make({ accountToken: "t", license: PRO_ACC }, async () => ({ status: 500, body: { error: "boom" } }));
  r = await a.syncLicenseFromAccount(); assert(!r.synced && r.error === "boom" && a.m.get("accountToken") === "t" && a.getLicenseState().plan === "pro");
  console.log("6 offline / 500 -> nothing lost, still signed in          OK");

  // 9 pick-better matrix
  const p = make({}, null).pickBetterLicense;
  const lic = (plan, d, src = "key") => ({ source: src, plan, expiresAt: iso(d) });
  assert.strictEqual(p(lic("team", 5), lic("pro", 30)).plan, "team");
  assert.strictEqual(p(lic("pro", 5), lic("team", 1)).plan, "team");
  assert.strictEqual(p(lic("pro", 5), lic("pro", 30, "account")).source, "account");
  assert.strictEqual(p(lic("pro", 30), lic("pro", 5, "account")).source, "key");
  assert.strictEqual(p(lic("pro", -3), lic("pro", 1, "account")).source, "account");
  assert.strictEqual(p(null, lic("pro", 1, "account")).source, "account");
  assert.strictEqual(p({ plan: "free" }, lic("pro", 1, "account")).source, "account");
  console.log("7 better-license choice: plan, then later expiry          OK");

  // 10 sign out
  a = make({ accountToken: "t", license: PRO_ACC }, null); a.signOutLocal();
  assert(!a.m.has("accountToken") && a.getLicenseState().plan === "free");
  a = make({ accountToken: "t", license: PRO_KEY }, null); a.signOutLocal();
  assert(!a.m.has("accountToken") && a.getLicenseState().plan === "pro");
  console.log("8 sign-out: account Pro cleared, key Pro stays           OK");

  // 11 device id stable
  a = make({}, null); const d1 = a.getDeviceId(); assert(d1 && a.getDeviceId() === d1 && a.m.get("deviceId") === d1);
  console.log("9 device id generated once and persisted                 OK");
  console.log("ALL 9 LICENSE CHECKS PASSED (real main.js functions)");
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
