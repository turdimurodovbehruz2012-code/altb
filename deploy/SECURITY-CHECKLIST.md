# ALTB xavfsizlik checklist

> **Cloudflare ishlatilmaydi.** Himoya to‘liq o‘z kodimizda: qoidalar asosidagi
> lokal WAF + risk-scoring + rate-limit + anomaly detection. Tashqi pullik xizmat yo‘q.
>
> Kod, test va deploy tomonini agent qildi. Quyidagilar faqat sizning hisoblaringizga
> login talab qiladi. Parol/token/secret qiymatlarini hech kimga yubormang.

## Bajarilgan (agent, kod tomoni)
- [x] **Lokal himoya qatlami (Cloudflare'siz):**
  - `backend-auth/accounts/middleware.py` -> `ApiGuardMiddleware`: IP bo‘yicha
    10 daqiqalik oynada so‘rov soni (400), scanner path'lar uchun risk ball (+8),
    60 ballga yetganda 10 daqiqaga blok, `/api/*` ga xavfsizlik headerlari.
  - `altb-relay/server.js`: `ipGuard()` — IP risk-scoring, scanner path'lar,
    flood limiti (400/10min), shikoyat va register limitlari; soxtalashtirilgan
    `CF-Connecting-IP` / `X-Forwarded-For` hisobga olinmaydi (`TRUST_PROXY=1` va
    `TRUST_CLOUDFLARE=1` faqat aniq yoqilganda ishlaydi).
  - `netutil.py`: Cloudflare header'iga ishonmaydi; XFF faqat `TRUST_PROXY=1` yoki
    `RENDER` mavjud bo‘lganda ishonchli (oxirgi qiymat).
  - **Qo‘shimcha anomaly detection:** zararli scanner UA (sqlmap/nikto/nmap/... darhol
    429), oddiy bot UA risk balli, SQLi/XSS/traversal patternlari (query string
    decode qilinadi) -> 404 + noindex + risk ball; `plain()` javoblariga
    Referrer-Policy/Permissions-Policy/X-Frame-Options/COOP.
- [x] Kod xavfsizligi: auth/admin/tunnel/license/referral/send-code/verify-code/
      google/github rate-limit, email-code 5 urinishdan keyin blok,
      `ORIGIN_SECRET` (ixtiyoriy, orqaga mos; `/connect` buzilmaydi), abuse limitlari,
      input uzunligi cheklovlari, constant-time tekshiruvlar, CI testlari.
- [x] **Admin paroli** endi Django hash (pbkdf2/argon2/...) shaklida ham saqlanishi mumkin
      (oddiy matn ham ishlayveradi); kutubxona yo'q bo'lsa fail-closed.
- [x] **Admin API rate-limit:** `X-Admin-Key` / admin session bilan chaqiriladigan
      endpointlar ham IP bo'yicha 120 so'rov/daqiqaga cheklangan; cache ishlamasa
      jarayon-ichi zaxira hisoblagich ishlaydi.
- [x] **Desktop request privacy:** so'rov/javob tanasi va sezgir headerlar xotirada
      default saqlanmaydi; faqat `ALTB_CAPTURE_BODIES=1` va/yoki
      `ALTB_CAPTURE_SENSITIVE_HEADERS=1` bilan yoqiladi. Replay tanasiz so'rovni
      xato bilan rad etadi.
- [x] **Google OAuth public client:** desktop paketidan `client_secret` olib tashlandi;
      PKCE + public `client_id` ishlatiladi. CI'da `google-config.json` secret'
      ichermasligi tekshiriladi.
- [x] **CI supply-chain pin:** barcha GitHub Action'lar commit SHA'ga, `pip-audit`,
      `cyclonedx` tool'lari aniq versiyaga pin qilingan. Release tag'larida
      `SHA256SUMS.txt` avtomatik yaratilib Release'ga yuklanadi.
- [x] **IDN/homograph** (`xn--`) domenlar bloklangan (phishing domenlariga qarshi).
- [x] **API body limiti:** 256 KB (`ALTB_API_MAX_BODY` bilan o'zgartirish mumkin);
      katta so'rov 413 bilan rad etiladi va auditga yoziladi. `DATA_UPLOAD_MAX_MEMORY_SIZE`
      ham shunga teng.
- [x] **JSON-only API:** `/api/*` ga POST/PUT/PATCH faqat `Content-Type: application/json`
      bilan o'tadi (aks holda 415 + audit) — form-based CSRF va scanner payload'larining
      oldini oladi. Barcha mavjud client'lar (desktop/CLI/veb/admin) JSON yuboradi.
- [x] **Baseline security headerlar:** admin, health, xato sahifalari va barcha javoblarga
      `nosniff`, `no-referrer`, `Permissions-Policy`, COOP/CORP, `X-Permitted-Cross-Domain-Policies`.
- [x] **Relay request-smuggling himoyasi:** takroriy `Content-Length`, `CL`+`TE` birikmasi,
      headerlardagi CRLF va noto'g'ri/`Host` uzunligi 400 bilan rad etiladi.
- [x] **Email bomb / credential stuffing himoyasi:** bitta IP 10 daqiqada ko'pi bilan
      10 xil emailga kod yuboradi va 15 xil emailni verify qiladi (chegaradan keyin 429).
      Redis ulansa bu hisob barcha instansiyalar uchun umumiy bo'ladi.
- [x] **Audit log (maxfiysiz)** va ixtiyoriy **Redis orqali distribyutlangan rate-limit**
      qo'shildi (detail: 5c).
- [x] **Yuklab olingan ilova lokal hujumiga qarshi relay choralari:** IP ga 15 ta WS ulanish
      cheklovi, har ulanishga 3000 xabar/min, `/_domain-check` domen enumerate limiti
      (60/10min), brauzer Origin bilan cross-site WebSocket hijacking rad etiladi
      (`WS_ALLOWED_ORIGINS` orqali ruxsat berilgan hostlar bundan mustasno; desktop
      app Origin'siz ulanadi va ishlayveradi).
- [x] Lokal testlar: `python backend-auth/tests/run_all.py` PASS (barcha fayl),
      `python backend-auth/check_deploy.py` OK, `altb-relay npm test` 41/41 PASS.
- [x] Jonli tekshiruv (oldin): backend `/api/health/` va relay `/_health` -> OK.
- [ ] **GitHub Desktop orqali Push origin qiling** (lokalda yangi commitlar bor).
      Push qilinmasa Render auto-deploy yangi himoyalarni olmaydi.

## 1) Admin va akkaunt himoyasi
- [ ] Render > `altb-backend` > Environment > `ADMIN_PASSWORD` ni kuchli qiling:
      https://dashboard.render.com
- [ ] Google 2FA: https://myaccount.google.com/security
- [ ] (Tavsiya) chatda oshkor bo‘lgan eski GitHub tokenni bekor qiling:
      https://github.com/settings/tokens . Yangi tokenni hech kimga yubormang.

## 2) Kod tomonidagi himoya (Cloudflare'siz — amalda)
Agent yozgan qoidalar allaqachon kodda va test qilingan. Qo‘shimcha sozlash shart emas:
- Relay: ularning `TRUST_PROXY=1` (Render `RENDER` env borligida avtomatik yoqiladi).
- Backend: `TRUST_CLOUDFLARE` yoqilmaguncha `CF-Connecting-IP` e'tiborga olinmaydi.
- Ixtiyoriy tuning (Render > `altb-relay` > Environment):
  `MAX_IP_REQ_PER_10MIN=400`, `IP_RISK_BLOCK_SCORE=60`.
- Eslatma: bu deterministik risk-scoring — “sun’iy aql” emas, lekin barqaror,
  bepul va tashqi servisga bog‘liq emas. 100% xavfsizlik yo‘q; maqsad —
  oldini olish + aniqlash + tez to‘xtatish.

## 3) Origin-lock (ORIGIN_SECRET — ixtiyoriy)
Hech qanday Cloudflare talab qilmaydi; tashqi servisga bog‘liq emas. Xohlasangiz qo‘shimcha qatlam:
- [ ] Render > `altb-backend` > Environment: `ORIGIN_SECRET` = uzun maxfiy random qiymat
- [ ] Render > `altb-relay` > Environment: `ORIGIN_SECRET` = o‘sha qiymat
- [ ] Kodda `/connect`, `/_health`, `/_domain-check` origin-tekshiruvdan ozod —
      ilova ishlayveradi. Sekret yo‘q bo‘lsa ham tizim ishlaydi (faqat qo‘shimcha qatlam yo‘q).

## 4) DNS anti-spoofing (ixtiyoriy, DNSHE da)
Domen boshqaruv panelida qo'shing:
- [ ] `@` TXT: `v=spf1 -all`  (agar email Brevo/Google yoki boshqa xizmatdan kelsa,
      ularning `include:` qismini qo'shing — aks holda tasdiqlash kodlari spamga tushadi)
- [ ] `_dmarc` TXT: `v=DMARC1; p=none; rua=mailto:<siz@domengiz>` — avval **none** bilan
      kuzating, hisobotlarni o'qib chiqqach `p=reject` ga o'tkazing.
- [ ] DKIM: email yuboruvchi xizmat (Brevo/Google Workspace) bergan TXT yozuvini qo'ying.
- [ ] CAA: `@` CAA `0 issue "letsencrypt.org"` — faqat ruxsat etilgan CA sertifikat bera oladi.
- [ ] Tekshiruv: `dig +short TXT domen`, `dig +short CAA domen` (yoki DNSHE "DNS lookup").

## 5) GitHub repo himoyasi
- [ ] https://github.com/turdimurodovbehruz2012-code/altb/settings/security_analysis
      (Dependabot alerts, security features, private vulnerability reporting)

## 5a) Admin TOTP 2FA (ixtiyoriy, tashqi servis yo'q)
- [ ] Lokalda `python deploy/totp_setup.py` bajarib, chiqqan sekretni **faqat** Render >
      `altb-backend` > Environment > `ADMIN_TOTP_SECRET` ga kiriting.
- [ ] Sekretni authenticator ilovasiga qo'shing (skript `otpauth://` URI ham chiqaradi).
- [ ] Keyin admin login **parol + 6 xonali kod** talab qiladi; kod 30 s da almashadi, ±1 qadam oynasi.
- [ ] Sekret o'chirilsa 2FA avtomatik o'chadi (mavjud oqim buzilmaydi).
- [ ] Sekret yo'qolsa: yangi sekret yaratib env'ni yangilang — eski kodlar ishlamaydi.

## 5b) Relay ↔ backend HMAC imzosi (replay/body-tamper himoyasi)
Relay backendga har so'rovda `X-Altb-Timestamp` + `X-Altb-Signature` yuboradi:
`HMAC-SHA256(RELAY_API_KEY, "ts.METHOD./api/path.body")`. Vaxt derazasi ±300 s.
- [ ] Kod tayyor: relay imzolaydi, backend imzoni tasdiqlaydi (imzo bo'lsa).
- [ ] **Rollout tartibi (muhim):** yangi relay imzoga `X-Altb-Nonce` qo'shadi. **Avval backend'ni,
      keyin relay'ni joylashtiring** — aks holda eski backend yangi imzoni rad etadi (403).
      Yangi backend eski relay'ning nonce'siz imzosini ham qabul qiladi (backward-compatible).
      Keyin ixtiyoriy ravishda `RELAY_REQUIRE_SIGNATURE=true` qo'ying — imzosiz so'rovlar ham rad etiladi.
- [ ] Kalit `RELAY_API_KEY` ikki servisda bir xil bo'lishi shart (rotatsiya qilingach yangilang).

## 5c) Audit log va distribyutlangan rate-limit (kod tayyor)
- [x] **Audit log:** `accounts/auditlog.py` barcha sezgir voqealarni (login success/fail,
      TOTP, origin rad etish, relay kalit/imzo xatosi, rate-limit, OAuth token rad etish,
      email-kod verify) JSON ko'rinishda `security.audit` logger'iga yozadi.
      Parol/token/kod/cookie/secret **hech qachon** loglanmaydi (kalit bo'yicha qirqiladi);
      IP/email default HMAC bilan pseudonimlashtiriladi. Log Render stdout'ga chiqadi.
- [ ] Render dashboard'ida `security.audit` yozuvlarini kuzating. Kerak bo'lsa
      `AUDIT_LOG_FILE` (fayl) yoki `AUDIT_HASH_PII=0` (faqat tergov uchun ochiq IP) qo'ying.
- [x] **Distribyutlangan rate-limit:** `REDIS_URL` berilsa barcha instansiyalar umumiy
      Redis cache ishlatadi; berilmasa eski `LocMemCache` saqlanadi (hech narsa buzilmaydi).
      Cache ishlamasa ham jarayon ichidagi fail-closed fallback ishda qoladi.
- [ ] Ko'p instance ishlatsangiz Render'ga bepul Redis (masalan Upstash) ulang va
      `REDIS_URL=rediss://...` env qo'ying. `redis` paketi `requirements.txt` da bor.

## 5d) Qo'shimcha himoya qatlami (kod tayyor, 19-dekabr)
- [x] **Relay HMAC replay himoyasi:** relay har so'rovga alohida `X-Altb-Nonce` yuboradi
      va u imzoga kiritiladi; backend bir xil nonce'ni ikkinchi marta qabul qilmaydi
      (Redis bo'lmasa ham jarayon ichi zaxira ishda). Eski relay'lar nonce'siz ham ishda.
- [x] **TOTP bir marta ishlatiladi:** 30 s qadam uchun bir kod faqat bir marta login qiladi;
      ±1 qadam oynasida qayta kiritish rad etiladi.
- [x] **Session cookie xavfsizligi:** `Secure` flag endi faqat Render'da emas, istalgan
      `DEBUG=0` muhitida yoqilgan; `SESSION_COOKIE_SECURE` env bilan majburan boshqariladi.
      30 daqiqalik idle timeout, `HttpOnly`, `SameSite=Lax`, brauzer yopilsa tugash.
- [x] **Relay javob tozalash:** `Transfer-Encoding`/`Connection` kabi hop-by-hop sarlavhalar
      har xil registrda ham o'chiriladi; noto'g'ri status/body xavfsiz 504 qaytaradi;
      tunnel bizning `X-ALTB-*` sarlavhalarimizni soxtalashtira olmaydi.
- [x] **Relay register validatsiyasi:** token/nom/domain maydonlari uzunlik va belgilari
      bo'yicha tekshiriladi; katta yoki noto'g'ri payload backend'ga yetib bormaydi.
- [x] **Ijarachilararo yo'naltirish himoyasi:** `X-Forwarded-Host` faqat relay/proxy
      hostiga kelgan so'rovda inobatga olinadi; tunnel hostiga kelgan so'rov boshqa
      tunnelga yo'naltirila olmaydi. `Origin: null` WebSocket ulanishi rad etiladi.
- [x] **Audit log butunligi:** har yozuv oldingi yozuvning HMAC zanjirini saqlaydi;
      tahrir, orasiga yozuv qo'shish yoki oxirni qisqartirish aniqlanadi.
      Yangi maxfiy ko'rinishdagi qiymatlar (ya29., ghp_, sk-, rk-live-, AKIA, PEM)
      kalit nomidan qat'i nazar yashiriladi.
- [x] **CSP hash qamrovi:** `deploy/csp-hashes.py` endi `landing-page/**/*.html` ni
      (ichki papkalar bilan) skan qiladi; yangi test har inline script hash'ining
      `vercel.json` da borligini tasdiqlaydi.
- [x] **Checksum tekshiruvi:** `deploy/checksums.ps1` manifest yaratadi, yangi
      `deploy/verify-checksums.py` esa yuklab olingan faylni solishtiradi va manifest
      ichidagi `..` yo'llarini rad etadi.
- [ ] **Amaliy qadam:** audit log faylini saqlasangiz, `AUDIT_CHAIN_SECRET` env qo'ying
      va `python deploy/verify-audit.py <log-fayl> [--expect N]` bilan vaqti-vaqti bilan
      zanjirni tekshiring. `N` = joriy `audit_stats()['seq']` (qisqartirishni ham ushlaydi).

## 5e) WS/JSON parse barqarorligi va CLI token IPC (22-dekabr)
- [x] **Relay WS DoS tuzatildi:** `JSON.parse("null")` -> `null` bo'lib, `msg.type`
      o'qishda relay jarayoni ishdan chiqardi. Endi relay, desktop va CLI WS
      handlerlari obyekt bo'lmagan (`null`, `[]`, `123`) payload'larni jim rad etadi.
- [x] **Cross-WS javob soxtalashtirish oldini olindi:** relay `http-response`
      ni faqat so'rovni yuborgan WS ulanishidan qabul qiladi (`pending.ws === ws`);
      ulanish uzilganda kutayotgan so'rovlar darhol tozalanadi.
- [x] **Backend JSON shakli:** `/api/*` ga `null`/array/primitive JSON yuborilganda
      500 emas, 400 qaytariladi; audit zanjir tekshiruvi obyekt bo'lmagan satrni rad etadi.
- [x] **Desktop CLI token IPC testi:** `copy-cli-token` tokenni renderer'ga
      qaytarmasligi va loglamasligi CI'da tekshiriladi; i18n qamrovi ham CI gate'iga qo'shildi.
- [x] **CLI docs:** `landing-page/cli-docs.html` real ALTB oqimini
      (`login-token`, `status`, `altb https 8000`) ko'rsatadi.

## 5f) Resurs tugashiga qarshi cheklovlar (22-dekabr)
- [x] **Ro'yxatdan o'tish vaqti cheklovi:** `/connect` ochilib 60 s ichida
      `register` yubormasa, relay ulanishni `4008` bilan yopadi
      (`WS_REGISTER_TIMEOUT_MS` bilan sozlanadi). Ochiq qolib resursni band
      qiladigan WS ulanishlari cheklanadi.
- [x] **Umumiy faol tunnel sig'imi:** relay bir vaqtda ko'pi bilan 500 ta
      tunnel ushlab turadi (`MAX_ACTIVE_TUNNELS`); to'lganda `register-error`
      `code: "capacity"` qaytariladi va backend'dagi band nom darhol bo'shatiladi.
- [x] **Basic Auth brute-force himoyasi:** parol bilan himoyalangan tunnelda
      bitta IP 60 s da ko'pi bilan 10 marta noto'g'ri parol yubora oladi
      (HTTP va WS upgrade ikkalasida ham); keyin 429 + `Retry-After: 60`.
      Kalit relay uzatgan `X-Forwarded-For` dan olinadi, solishtirish
      `crypto.timingSafeEqual` bilan constant-time saqlanadi.

## 6) Dependency audit (CI)
- [ ] `.github/dependabot.yml` haftalik yangilanishlarni yuboradi (npm/pip/actions).
- [ ] `.github/workflows/dependency-audit.yml` **runtime** dependency'larni tekshiradi:
      `npm audit --omit=dev --audit-level=high` va `pip-audit -r requirements.txt`.
- [ ] Hozirgi holat: relay va CLI runtime 0 zaiflik; Desktop runtime 0 zaiflik
      (`electron-updater` 6.8.12 + `semver` 7.8.6 override).
- [ ] Faqat **dev/build** vaqtida ishlatiladigan `electron`/`electron-builder` eski
      versiyalarida audit ogohlantirishlari qolgan. Ular release'ga kirmaydi, lekin
      build mashinasida ishlaydi — keyingi katta yangilashda `electron@45` va
      `electron-builder@26` ga o'tish rejalashtirilgan.

## 7) Maxfiy kalit skaneri + SBOM (CI)
- [ ] `.github/workflows/secret-scan.yml` butun git tarixini gitleaks bilan tekshiradi
      (`.gitleaks.toml` da sinov fixture'lari istisno qilingan).
- [ ] **Agar skaner eski commit'larda kalit topsa — uni rotatsiya qiling** (fayldan o'chirish
      yetarli emas). Oshkor bo'lgan Google OAuth secret, `RELAY_API_KEY`, `ADMIN_PASSWORD`
      va eski GitHub token hali rotatsiya qilinmagan.
- [ ] `.github/workflows/sbom.yml` har release'da CycloneDX SBOM yaratadi (npm + pip).
      Bu "kim nimadan yig'ilganini" ko'rish imkonini beradi (SLSA/SBOM qatlamining bir qismi).

## 8) Qolgan qatlamlar (panel / keyingi bosqich)
Bularning ba'zisini agent kodda qila olmaydi — tashqi panel yoki sertifikat talab qiladi:

- [ ] **GitHub branch protection:** `main` ga to'g'ridan-to'g'ri push yo'q; CI tekshiruvlari
      (backend/relay/cli/desktop/dependency/CSP/secret-scan) majburiy; forced push taqiq.
      https://github.com/turdimurodovbehruz2012-code/altb/settings/branches
- [ ] **Signed commit/tag:** lokal `git config --global commit.gpgsign true` + GitHub'da ochiq kalit.
- [ ] **Code signing (Windows):** EV/OV sertifikati oling, electron-builder'ga `certFile`/
      `signingHashAlgorithms` bering. Hozir SHA256 manifest bor, lekin **imzo yo'q** —
      SmartScreen ogohlantirishi saqlanadi. Keyingi release'da qo'shish rejalashtirilgan.
- [ ] **2FA barcha panellarda:** GitHub, Render, Vercel, DNSHE, Brevo/Google.
- [ ] **mTLS** (relay↔backend, desktop↔relay): bepul, lekin kalit boshqaruvi murakkab.
      Hozir HMAC + origin-lock + relay key bor — mTLS qo'shimcha qatlam bo'ladi.
- [ ] **Distributed rate-limit sozlamasi:** kod tayyor (5c); faqat Redis ulanishini panelda qilish qoladi.
- [x] **Audit log monitoringi (kod qismi):** `accounts/auditlog.py` da anomaliya ogohlantirishlari
      (critical/high/medium), oyna bo'yicha deduplikatsiya va `AUDIT_ALERT_WINDOW` sozlamasi;
      `GET /api/admin/security-alerts/` va admin panelning «Xavfsizlik» bo'limi.
      Tashqi bildirishnoma (email/webhook) qo'shish ixtiyoriy keyingi bosqich.
- [ ] **Anti-tamper / ASAR integrity:** lokal fayl almashtirishni aniqlash. Foydalanuvchi
      admin huquqiga ega bo'lsa, bu qatlam yorib o'tiladi — oxirgi chora sifatida qaraladi.
- [ ] **WAF (ModSecurity/OWASP CRS):** faqat o'z VPS'ingiz bo'lganda; Cloudflare ishlatilmaydi.
- [ ] **Mustaqil pentest / bounty:** `security.txt` tayyor, lekin haqiqiy tester jalb qilish
      eng katta qo'shimcha qiymat beradi.

## Tekshiruv linklari
- Backend: https://altb-backend.onrender.com/api/health/
- Relay: https://altb-relay.onrender.com/_health
- Sayt: https://altb-project.vercel.app
- Changelog: https://altb-project.vercel.app/changelog.html
- Abuse: https://altb-project.vercel.app/abuse.html
- security.txt: https://altb-project.vercel.app/.well-known/security.txt
- Relizlar: https://github.com/turdimurodovbehruz2012-code/altb/releases/latest
- Repo: https://github.com/turdimurodovbehruz2012-code/altb
