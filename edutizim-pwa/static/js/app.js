/**
 * EduTizim PWA — ro'yxatdan o'tkazish va yangilanish boshqaruvi
 * -------------------------------------------------------------
 * Bu fayl har bir sahifada <script src="/static/js/app.js"></script>
 * orqali ulanadi.
 */

let refreshing = false;

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker
      .register("/static/js/service-worker.js")
      .then((registration) => {
        console.log("[EduTizim] Service worker ro'yxatdan o'tdi");

        // Yangi versiya topilganda
        registration.addEventListener("updatefound", () => {
          const newWorker = registration.installing;
          newWorker.addEventListener("statechange", () => {
            if (
              newWorker.state === "installed" &&
              navigator.serviceWorker.controller
            ) {
              // Eski versiya hali ishlayapti, yangisi tayyor turibdi
              showUpdateButton(registration);
            }
          });
        });
      })
      .catch((err) => {
        console.error("[EduTizim] Service worker xatosi:", err);
      });
  });

  // Yangi service worker faollashganda sahifani bir marta yangilaymiz
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (refreshing) return;
    refreshing = true;
    window.location.reload();
  });
}

/**
 * Ekranning pastki chekkasida "Yangilash" tugmasini chiqaradi.
 * Sen admin panelda yangi narsa qo'shib, CACHE_VERSION oshirganingda
 * foydalanuvchi wi-fi/internetga ulanganda shu tugma paydo bo'ladi.
 */
function showUpdateButton(registration) {
  if (document.getElementById("edutizim-update-btn")) return; // allaqachon ko'rsatilgan

  const btn = document.createElement("button");
  btn.id = "edutizim-update-btn";
  btn.textContent = "🔄 Yangilanish mavjud — bosing";
  btn.style.cssText = `
    position: fixed;
    bottom: 16px;
    right: 16px;
    z-index: 9999;
    background: #4f46e5;
    color: white;
    border: none;
    padding: 12px 18px;
    border-radius: 999px;
    font-size: 14px;
    font-weight: 600;
    box-shadow: 0 4px 14px rgba(0,0,0,0.25);
    cursor: pointer;
  `;

  btn.addEventListener("click", () => {
    const waitingWorker = registration.waiting;
    if (waitingWorker) {
      waitingWorker.postMessage("SKIP_WAITING");
    }
    btn.textContent = "Yangilanmoqda...";
    btn.disabled = true;
  });

  document.body.appendChild(btn);
}

/**
 * "Ilovani o'rnatish" tugmasi — Android/Windows/Mac/Chrome uchun
 * iOS Safari'da bu event ishlamaydi, u yerda foydalanuvchi
 * "Share -> Add to Home Screen" qilishi kerak (pastda template'da tushuntirilgan)
 */
let deferredPrompt;

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredPrompt = e;

  const installBtn = document.getElementById("edutizim-install-btn");
  if (installBtn) {
    installBtn.style.display = "block";
    installBtn.addEventListener("click", async () => {
      installBtn.style.display = "none";
      deferredPrompt.prompt();
      await deferredPrompt.userChoice;
      deferredPrompt = null;
    });
  }
});
