/**
 * ALTB same-origin status proxy (Vercel serverless, free tier).
 * Faqat ikkita ruxsat etilgan health URL'ga murojaat qiladi — foydalanuvchi
 * kiritmasi ishlatilmaydi (SSRF yo'q). Hech qanday maxfiy qiymat qaytarmaydi.
 */
const ENDPOINTS = Object.freeze({
  backend: "https://altb-backend.onrender.com/api/health/",
  relay: "https://altb-relay.onrender.com/_health?json=1",
});
const TIMEOUT_MS = 4000;
const CACHE_MS = 30000;
let cache = { at: 0, payload: null };

async function probe(url) {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), TIMEOUT_MS);
  try {
    const r = await fetch(url, { signal: ac.signal, headers: { Accept: "application/json" } });
    if (!r.ok) return { ok: false, data: null };
    const data = await r.json().catch(() => null);
    if (!data || data.ok !== true) return { ok: false, data: null };
    return { ok: true, data };
  } catch (e) {
    return { ok: false, data: null };
  } finally {
    clearTimeout(timer);
  }
}

module.exports = async function handler(req, res) {
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.setHeader("Cache-Control", "public, max-age=30, s-maxage=30");
  res.setHeader("X-Content-Type-Options", "nosniff");
  if (req.method !== "GET" && req.method !== "HEAD") {
    res.status(405).end(JSON.stringify({ error: "Method not allowed" }));
    return;
  }
  const now = Date.now();
  if (cache.payload && now - cache.at < CACHE_MS) {
    res.status(200).end(JSON.stringify(cache.payload));
    return;
  }
  const [backend, relay] = await Promise.all([probe(ENDPOINTS.backend), probe(ENDPOINTS.relay)]);
  const active = relay.ok && Number.isFinite(relay.data.active_tunnels)
    ? Math.max(0, Math.min(100000, Math.floor(relay.data.active_tunnels)))
    : null;
  const payload = {
    checked_at: new Date(now).toISOString(),
    backend: backend.ok ? "operational" : "degraded",
    relay: relay.ok ? "operational" : "degraded",
    active_tunnels: active,
  };
  cache = { at: now, payload };
  res.status(200).end(JSON.stringify(payload));
};
