/**
 * EduTizim Service Worker
 * -------------------------------------------------
 * Vazifasi:
 *  1. Video va darslarni foydalanuvchi qurilmasida keshlash
 *     (qayta ko'rganda internet/server kerak emas)
 *  2. Statik fayllarni (CSS/JS/rasm) tezkor yuklash
 *  3. Yangi versiya chiqqanda foydalanuvchiga signal berish
 *     (admin panelda yangi narsa qo'shsang -> versiya raqami oshadi)
 */

// Har safar admin panelda katta o'zgarish qilinganda shu raqamni oshirasan.
// Bu raqam o'zgarganda brauzer "yangi versiya bor" deb tushunadi.
const CACHE_VERSION = "v1.0.0";

const STATIC_CACHE = `edutizim-static-${CACHE_VERSION}`;
const VIDEO_CACHE = `edutizim-video-${CACHE_VERSION}`;
const API_CACHE = `edutizim-api-${CACHE_VERSION}`;

// Ilova birinchi ochilganda darhol keshlanadigan fayllar (shell)
const APP_SHELL = [
  "/",
  "/static/manifest.json",
  "/static/css/base.css",
  "/static/js/app.js",
  "/offline/", // internet bo'lmasa ko'rsatiladigan sahifa (pastda tushuntiraman)
];

// -----------------------------------------------------
// O'RNATISH (install) — app shell'ni oldindan keshlash
// -----------------------------------------------------
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => cache.addAll(APP_SHELL))
  );
  // Yangi service worker darhol faollashishini kutmasdan tayyor bo'ladi
  self.skipWaiting();
});

// -----------------------------------------------------
// FAOLLASHTIRISH (activate) — eski keshlarni tozalash
// -----------------------------------------------------
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter(
            (key) =>
              key.startsWith("edutizim-") &&
              ![STATIC_CACHE, VIDEO_CACHE, API_CACHE].includes(key)
          )
          .map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

// -----------------------------------------------------
// SO'ROVLARNI USHLASH (fetch) — asosiy mantiq shu yerda
// -----------------------------------------------------
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // Faqat GET so'rovlarni keshlaymiz
  if (event.request.method !== "GET") return;

  // 1) VIDEO / DARS FAYLLARI — "Cache First" strategiya
  //    Bir marta yuklangan video qayta internetdan olinmaydi.
  //    Django'da video URL'lari /media/videos/... yoki /media/lessons/... bo'lsin
  if (isVideoRequest(url)) {
    event.respondWith(cacheFirstVideo(event.request));
    return;
  }

  // 2) API / KURS MA'LUMOTLARI ? Network First, fallback Cache
  // Faqat ommaviy GET endpointlar keshlanadi (auth/profil/progress leak bo'lmasin).
  if (url.pathname.startsWith("/api/")) {
    const sensitive = /auth|login|logout|profile|progress|admin|me|token|session/i.test(url.pathname);
    if (event.request.method !== "GET" || sensitive) {
      event.respondWith(fetch(event.request).catch(() => new Response(JSON.stringify({ error: "offline" }), { status: 503, headers: { "Content-Type": "application/json" } })));
    } else {
      event.respondWith(networkFirstApi(event.request));
    }
    return;
  }

  // 3) STATIK FAYLLAR (CSS, JS, rasm, font) — "Stale While Revalidate"
  if (isStaticAsset(url)) {
    event.respondWith(staleWhileRevalidate(event.request));
    return;
  }

  // 4) QOLGAN HTML SAHIFALAR — internet bo'lmasa offline sahifa
  event.respondWith(
    fetch(event.request).catch(() => caches.match("/offline/"))
  );
});

// -----------------------------------------------------
// YORDAMCHI FUNKSIYALAR
// -----------------------------------------------------

function isVideoRequest(url) {
  return (
    /\.(mp4|webm|m3u8|ts)$/i.test(url.pathname) ||
    url.pathname.includes("/media/videos/") ||
    url.pathname.includes("/media/lessons/")
  );
}

function isStaticAsset(url) {
  return /\.(css|js|png|jpg|jpeg|svg|woff2?|ico)$/i.test(url.pathname);
}

// Video: keshda bormi? bo'lsa o'shandan ber. yo'q bo'lsa yukla va keshla.
async function cacheFirstVideo(request) {
  const cache = await caches.open(VIDEO_CACHE);
  const cached = await cache.match(request);
  if (cached) {
    return cached;
  }

  try {
    const response = await fetch(request);
    // Faqat muvaffaqiyatli javoblarni keshlaymiz
    if (response.ok) {
      // Katta fayllar uchun kesh chegarasini nazorat qilish (pastga qarang)
      cache.put(request, response.clone());
      await enforceVideoCacheLimit(cache);
    }
    return response;
  } catch (err) {
    // Internet yo'q va video ham keshda yo'q
    return new Response("Video offline holatda mavjud emas", {
      status: 503,
      statusText: "Offline",
    });
  }
}

// API: avval tarmoqdan urinib ko'r, muvaffaqiyatsiz bo'lsa keshdan ber
async function networkFirstApi(request) {
  const cache = await caches.open(API_CACHE);
  try {
    const response = await fetch(request);
    if (response.ok) cache.put(request, response.clone());
    return response;
  } catch (err) {
    const cached = await cache.match(request);
    return cached || new Response(JSON.stringify({ error: "offline" }), {
      status: 503,
      headers: { "Content-Type": "application/json" },
    });
  }
}

// Statik fayllar: keshdan darhol ber, orqa fonda yangilab qo'y
async function staleWhileRevalidate(request) {
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(request);

  const networkFetch = fetch(request)
    .then((response) => {
      if (response.ok) cache.put(request, response.clone());
      return response;
    })
    .catch(() => cached);

  return cached || networkFetch;
}

// Video keshi cheksiz o'smasligi uchun limit (masalan, 15 ta oxirgi video)
// Buni telefon xotirasini portlatib yubormaslik uchun qo'ydim.
async function enforceVideoCacheLimit(cache, maxItems = 15) {
  const keys = await cache.keys();
  if (keys.length > maxItems) {
    // Eng eski yozuvni o'chiramiz (oddiy FIFO)
    await cache.delete(keys[0]);
  }
}

// -----------------------------------------------------
// YANGILANISH XABARI — admin panelda narsa qo'shilganda
// -----------------------------------------------------
// app.js (front tomon) shu xabarni tinglab, "Yangilash" tugmasini chiqaradi
self.addEventListener("message", (event) => {
  if (event.data === "SKIP_WAITING") {
    self.skipWaiting();
  }
});
