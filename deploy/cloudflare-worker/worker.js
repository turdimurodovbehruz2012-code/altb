/**
 * ALTB wildcard edge — Cloudflare Worker (bepul reja)
 * ---------------------------------------------------
 * Vazifasi: *.altb.dev (yoki *.altb.me) ning HAMMA subdomenini bitta
 * Render relay'ga uzatish, chunki Render wildcard custom domain qo'llamaydi.
 *
 *   nom.altb.dev      -> relay  (X-Altb-Host: nom.altb.dev)
 *   relay.altb.dev    -> relay  (WebSocket /connect ham shu yerdan)
 *   api.altb.dev      -> Django backend (Render)
 *   altb.dev, www.*   -> landing sahifaga redirect
 *
 * Muhim: Worker Host header'ni o'zgartira olmaydi, shuning uchun asl host
 * X-Altb-Host header'ida yuboriladi. Relay server.js shuni o'qiydi.
 */

const STRIP_HEADERS = ["host", "x-altb-host", "x-forwarded-host", "x-forwarded-proto", "x-forwarded-for"];

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const zone = String(env.PUBLIC_DOMAIN || "altb.dev").toLowerCase().trim();
    const host = url.hostname.toLowerCase();
    const landing = env.LANDING_URL || "https://altb-project.vercel.app";

    // Apex va www -> landing sayt
    if (host === zone || host === `www.${zone}`) {
      return Response.redirect(landing, 302);
    }

    if (!host.endsWith(`.${zone}`)) {
      return new Response("Unknown host for this ALTB edge.", { status: 421 });
    }

    const label = host.slice(0, -(zone.length + 1));
    let origin = String(env.RELAY_HOST || "").trim();
    if (label === "api") origin = String(env.BACKEND_HOST || "").trim();
    else if (label === "relay") origin = String(env.RELAY_HOST || "").trim();

    if (!origin) return new Response("ALTB edge: origin host is not configured.", { status: 500 });

    const target = new URL(request.url);
    target.protocol = "https:";
    target.hostname = origin;
    target.port = "";

    const headers = new Headers(request.headers);
    for (const h of STRIP_HEADERS) headers.delete(h);
    headers.set("X-Altb-Host", host);
    headers.set("X-Forwarded-Host", host);
    headers.set("X-Forwarded-Proto", "https");
    const ip = request.headers.get("cf-connecting-ip");
    if (ip) headers.set("X-Forwarded-For", ip);

    const init = { method: request.method, headers, redirect: "manual" };
    if (request.method !== "GET" && request.method !== "HEAD") init.body = request.body;

    const upstream = await fetch(target.toString(), init);

    // WebSocket upgrade javobi (101) qanday bo'lsa shundayligicha qaytadi.
    if (upstream.status === 101 || upstream.webSocket) return upstream;

    const out = new Headers(upstream.headers);
    out.set("X-Altb-Edge", "cloudflare-worker");
    return new Response(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: out,
    });
  },
};
