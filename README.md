# ALTB — To'liq loyiha

> Bu fayl faqat **joriy holatni** tasvirlaydi. Eski bosqichlar yozuvi `docs/HISTORY.md`da (ba'zi joylari eskirgan, unga tayanmang).

## 🚀 Jonli deployment (2026-12-14, v1.0.21)

| Nima | Manzil |
| --- | --- |
| Sayt | https://altb-project.vercel.app |
| Kirish / taklif | https://altb-project.vercel.app/join.html |
| Shikoyat | https://altb-project.vercel.app/abuse.html |
| Windows (portable, o'rnatishsiz) | https://github.com/turdimurodovbehruz2012-code/altb/releases/latest/download/ALTB-Portable.exe |
| Windows installer | https://github.com/turdimurodovbehruz2012-code/altb/releases/latest/download/ALTB-Setup.exe |
| Backend | https://altb-backend.onrender.com (`/api/health/`) |
| Relay | `wss://altb-relay.onrender.com/connect` (`/_health`) |
| Admin panel | https://altb-backend.onrender.com/api/admin/ |
| Manba kodi | https://github.com/turdimurodovbehruz2012-code/altb |

- **Arxitektura (bepul, kartasiz):** backend va relay — Render Free, baza — Neon Free,
  domen — `altb.bbroot.com` (DNSHE), sayt — Vercel. Backend, baza va admin panel kompyuter
  o'chiq bo'lsa ham ishlaydi; **tunnellar** faqat ALTB ilovasi va foydalanuvchi kompyuteri
  yoniq turganda ochiq bo'ladi.
- **Google bilan kirish:** OAuth Client ID/Secret `desktop-app-electron/google-config.json`da
  (repo'ga commit qilinmaydi). Google loyihasi `banded-oven-517001-i8`. Consent screen
  **2026-12-12 da Published** — istalgan Google hisobi bilan kirish mumkin (test users cheklovi
  yo'q). Boshqarish:
  https://console.cloud.google.com/auth/audience?project=banded-oven-517001-i8
- **7 ta bepul manzil:** har bir hisob 7 ta `yourname.altb.bbroot.com` manzilini oladi.
  Ilovadagi **Sozlamalar → Mening ALTB manzillarim** bo'limida nusxalash, ochish, QR, o'chirish
  va "Asosiy qilish" mavjud. Admin panel har bir foydalanuvchiga 7 tagacha bonus manzil beradi.
- **Kirish — faqat Google:** v1.0.17 dan boshlab desktop ilovada email-kod bilan kirish
  bo'limi olib tashlandi (Google'siz kirish yo'q). Sabab: Render Free SMTP portlarini bloklaydi,
  kod ekranda ko'rinib qolardi. Google hisobi hisobni yaratadi, tarifni yoqadi va takliflarni
  sinxronlaydi. Saytdagi `join.html` email-kod oqimi backend'da saqlanib qolgan (kelajakda
  Brevo/Resend ulansa ishlaydi), lekin ilova endi unga bog'lanmaydi.
- **GitHub bilan kirish:** `Continue with GitHub` device flow orqali ishlaydi ? brauzerda
  8 belgili kod tasdiqlanadi, Client Secret kerak emas. `desktop-app-electron/github-config.json`
  ichida `{"client_id": "..."}` bo'lishi kerak (repo'ga commit qilinmaydi). Tugma faqat
  Client ID sozlangan build'da ko'rinadi; backend tokenni GitHub'ning o'zidan tekshiradi.
- **Email yuborish (kelajak uchun):** `accounts/mailer.py` Brevo/Resend/SendGrid HTTPS API'ni
  qo'llab-quvvatlaydi; Render'ga `BREVO_API_KEY` va `BREVO_SENDER_EMAIL` qo'shilsa, email
  kodlari haqiqiy yuboriladi. Hozir hech qanday provayder sozlanmagan.
- **Ilova yangilanishi:** Sozlamalarda haqiqiy versiya, "Tekshirish" va server/relay uchun
  "Sinash" (kechikish bilan) bor. Ilova ochilganda server/relay bir marta avtomatik uyg'onadi
  (5 daqiqalik keep-alive emas).
- **Xavfsizlik:** demo email kodlari faqat allowlist'ga qaytadi; admin panelda 5 ta xato urinish /
  15 daqiqa / IP limiti; claim limiti soatiga 120 ta; HSTS, CSP, `X-Frame-Options: DENY`,
  `nosniff`, `Permissions-Policy`, `Referrer-Policy` yoqilgan. Admin panel paroli Render'dagi
  `ADMIN_PASSWORD` env orqali beriladi (repo'da saqlanmaydi).
- **v1.0.21 (kirish animatsiyasi + welcome):** Google hisobi tanlangach ALTB belgisi ekran
  markaziga "uchib" o'tadi, login kartasi so'nadi va ilova ortdan yumshoq chiqadi (transform +
  opacity, ~0.7 s). Yangi hisobga bir marta "ALTB'ga xush kelibsiz" kartasi ko'rsatiladi (avatar,
  email, uchta qisqa afzallik, "ALTB'ni ochish"); keyingi ochilishlarda to'g'ridan-to'g'ri ilova.
  `prefers-reduced-motion` bo'lsa animatsiyasiz. Relay: har tunnel o'z `/__altb/abuse` shikoyat
  sahifasini beradi va `X-ALTB-Report-Abuse` sarlavhasini qaytaradi (tunnel o'chiq bo'lsa ham).
- **v1.0.20 (GitHub tugmasi):** kirish kartasida Google ostida “Continue with GitHub”
  turadi. GitHub kirish hali yoqilmagani uchun bosilganda “hali qo’shilmagan, hozircha
  Google orqali davom eting” degan yumshoq eslatma chiqadi; yonida “Soon” belgisi bor.
- **v1.0.19 (ikki panelli kirish ekrani):** kirish sahifasi endi chapda brend paneli
  (katta sarlavha, uchta qisqa afzallik va yumshoq amber glow), o'ngda esa kirish kartasi.
  Tor oynada avtomatik bitta kartaga yig'iladi; EN/UZ matnlari va Google tugmasi o'z joyida.
- **v1.0.18 (yangi login dizayni):** kirish ekrani bitta kartaga yig'ildi ? ALTB belgisi,
  yumshoq amber glow, katta va aniq "Continue with Google" tugmasi, burchakda ixcham UZ/EN
  pill'i. Kichik oynada ham sig'adi, klaviatura fokusi va kontrast saqlangan.
- **v1.0.17 (faqat Google kirish):** login ekranidan "Continue with email" va kod kiritish
  bosqichi olib tashlandi — endi faqat "Continue with Google". Email-only yorliqlar, tarjimalar
  va IPC handler'lar tozalandi; Google kirishda server uyg'onayotgani haqidagi eslatma ham
  ko'rsatiladi. Eski sessiyalar saqlanadi, qayta kirish shart emas.
- **v1.0.16 (jonli trafik boshqaruvi):** Requests oqimini \"Pause/Resume\" bilan to'xtatish
  (pauza paytida yangi so'rovlar navbatda saqlanadi va \"N new while paused\" ko'rsatiladi),
  \"Clear history\", Ctrl+1/2/3 va Ctrl+K klaviatura yorliqlari; so'rov tafsilotida JSON'ni
  pretty/raw ko'rinishida almashtirish, tana nusxalash, hajmi va 3 000 belgi chegarasi; header va
  yo'llar to'liq escape qilinadi (XSS himoyasi); kod oynalari klaviatura bilan fokuslanadi.
- **v1.0.15 (so'rovlar filtri):** Requests bo'limida jonli qidiruv, metod va status filtrlari;
  umumiy so'rovlar/xatolar/o'rtacha javob vaqti qatori; "12s ago" kabi nisbiy vaqtlar avtomatik
  yangilanadi; yo'l matn sifatida render qilinadi (HTML inyeksiyasiga qarshi); oynada 200 ta
  so'rov saqlanadi; filtrlar EN/UZ.
- **v1.0.14 (accessibility + UZ):** klaviatura fokusi ko'rinadi (barcha tugma/input/switch), `Esc`
  so'rov tafsiloti, QR va yangi tunnel oynalarini yopadi; ikonka-tugmalar, maydonlar va 4 ta
  switch ekran o'quvchi uchun yorliqlangan (`role="switch"`, `aria-checked`), sahifa sarlavhalari
  haqiqiy `h1`; ikkinchi darajali matn kontrasti WCAG AA (4.5:1) ga yetkazildi; reduced-motion
  qo'llab-quvvatlanadi. O'zbekchada "Username" → *Foydalanuvchi nomi*, "Deactivate" →
  *Faolsizlantirish*; manzillar ro'yxatidagi holat qatori ("Oflayn · So'rovlar: 3 · Oxirgi
  ishlatilgan: …") endi til almashtirishda ham to'g'ri tarjima qilinadi.
- **Admin panel UZ (v1.0.14):** butun interfeys o'zbekcha (navigatsiya, jadvallar, filtrlar,
  tugmalar, dialoglar), eslatma oynasi select'i yorliqlangan, `lang="uz"`.
- **Admin panel (2026-12-12):** ro'yxatlarda filtrlar (manzillar: holat/tarif, foydalanuvchilar: tarif, shikoyatlar: matn qidiruvi) va to'rt xil **CSV eksport** (`tunnels.csv`, `users.csv`, `licenses.csv`, `abuse.csv`). CSV joriy filtrga mos barcha qatorlarni beradi, UTF-8 BOM va Excel formula himoyasi bilan; yuklash `X-Admin-Session` sarlavhasi orqali (token URL'da ko'rinmaydi).
- **Sayt (2026-12-12):** `troubleshooting.html` (diagnostika, 404/502, relay qayta ulanish, kirish, limitlar, yangilanish),
  `changelog.html` (v1.0.11–v1.0.21), `sitemap.xml`, `robots.txt`; bosh sahifadagi eski mojibake ("???") tuzatildi.
- **v1.0.13:** Sozlamalarda to'liq diagnostika: bitta tugmada ALTB serveri, relay (health + WebSocket),
  DNS, ochiq HTTPS va mahalliy port tekshiriladi; natijani "Copy report" bilan nusxalab yuborish mumkin.
  Manzil va port ixtiyoriy ? tunnel ishlab turgan bo'lsa o'zi to'ldiriladi.
- **v1.0.12:** relay ulanishi uzilsa (Render bepul tarifda uxlab qolsa) ilova o'zi qayta ulanadi:
  “Relay connection lost — reconnecting…” xabari, tunnel kartasi saqlanib qoladi, ulangach havola yana ishlaydi.
  Pong 65 s kelmasa ulanish o'lik hisoblanadi (half-open himoyasi).
- **v1.0.11:** kirgan foydalanuvchida "ALTB manzili" standart yoqiladi va relay tunneli
  cloudflared yuklab olmasdan ishlaydi. O'z domeni — Pro: Sozlamalarda Cloudflare'ni bir marta
  ulash kifoya (eski "CNAME → relay" varianti Render bepul tarifida ishlamaydi, olib tashlandi).
- **Installer/portable:** GitHub Release `v1.0.21` (one-click NSIS + portable). Eski qotib qolgan
  ALTB jarayonlari bo'lsa, avval kompyuterni qayta yoqing.

```
jprq-full-project/
├── .github/workflows/       ← Windows/Mac/Linux avtomatik build
├── landing-page/            ← sayt, join.html (taklif sahifasi), CLI hujjatlari, Shartlar/Maxfiylik
├── desktop-app-electron/    ← Electron ilova (+ tests/)
├── backend-auth/            ← Django ilovasi: kirish, litsenziya, taklif, ADMIN API
│   ├── accounts/            ← views.py, admin_api.py, tokens.py, models.py
│   ├── admin_panel/         ← admin panel (backend o'zi taqdim etadi: /api/admin/)
│   └── tests/, smoke_test.py, check_deploy.py, render_settings.py
├── altb-relay/              ← *.altb.bbroot.com relay (Render'da jonli)
├── altb-cli/                ← terminal versiyasi
├── i18n/                    ← o'zbekcha lug'atlar + tarjima dvigateli
├── tests/                   ← brauzer va qo'riqchi testlar
├── render.yaml
├── edutizim-pwa/            ← BOSHQA loyiha (EduTizim PWA), ALTB'ga aloqasi yo'q
└── docs/HISTORY.md          ← eski yozuvlar
```

## 🧰 Admin panel (haqiqiy) — `/api/admin/`

Avvalgi panel soxta ma'lumot ko'rsatardi, "Security/2FA/Audit log" bo'limlari esa ko'rinishdan boshqa hech narsa
emas edi. **U o'chirildi** (eski `admin-panel/` papkangiz bo'lsa, qo'lda o'chiring). Yangisi backend bilan birga keladi.

- **Ochish:** `python manage.py runserver` → http://localhost:8000/api/admin/ · Render: `https://<nom>.onrender.com/api/admin/`.
  Kirish paroli = serverdagi `ADMIN_PASSWORD` (Gmail emas). `X-Admin-Key` (`ADMIN_API_KEY`) ham API uchun ishlaydi. Panelni backend o'zi beradi (bir manzil), shuning uchun CORS sozlash kerak emas.
- **Overview:** haqiqiy sonlar (foydalanuvchilar, 14 kunlik o'sish, faol Pro/Team, manba: pullik/sinov/taklif mukofoti),
  7 kunda muddati tugaydiganlar (`+30 days` tugmasi bilan), **eslatma xatlari** (Preview va Send now).
- **Licenses:** qidirish (email/kalit), holat filtri, **Extend**, **Revoke/Restore**, kalitni nusxalash, **Grant license**
  (email, plan, kun, izoh, "email orqali xabar ber", "free 1-month trial" tugmasi), **Export CSV**.
- **Users:** qidirish, tarif filtri, joriy tarif, manzillar/limit va **+ Domains** (har bir foydalanuvchiga 0–7 ta bonus manzil), qatordan to'g'ridan-to'g'ri Grant, **Export CSV**.
- **ALTB addresses:** qidirish, holat (online/offline/suspended/banned) va tarif filtri, **Export CSV**.
- **Abuse reports:** holat filtri, matn bo'yicha qidirish (manzil/sabab/izoh/email), **Export CSV**.
- **CSV eksport:** har bir ro'yxat uchun `…/tunnels.csv`, `…/users.csv`, `…/licenses.csv`, `…/abuse.csv`.
  Fayl joriy filtrga mos **barcha** qatorlarni oladi (ekrandagi 100/200/300 ta cheklovi emas), UTF-8 BOM bilan
  yoziladi (Excel'da o'zbek/kirill harflari to'g'ri ochiladi) va `=`/`+`/`-`/`@` bilan boshlanadigan katak oldiga
  `'` qo'yiladi (Excel formula in'ektsiyasiga qarshi). Sessiya tokeni URL'ga tushmaydi — yuklash `X-Admin-Session`
  sarlavhasi bilan `fetch` orqali bo'ladi.
- **Kundalik oqim:** foydalanuvchi karta orqali to'laydi → siz **Grant** (uning email'i bilan) → u ilovaga shu email bilan
  kiradi → Pro o'zi yoqiladi. Keyingi oy: **Extend**.
- **Eslatmalar:** `POST /api/admin/reminders/` (sarlavha `X-Admin-Key`) kuniga **bir marta** chaqirilsin, masalan bepul
  cron-job.org orqali. Takror chaqirilsa xat takrorlanadi. Panelda Preview avval kimga ketishini ko'rsatadi.
- **Xavfsizlik:** kalit faqat shu brauzer tabining `sessionStorage`ida (tab yopilsa o'chadi). Server kalitsiz ishga tushsa
  hech kim kira olmaydi. **Hamma matn faqat `textContent` bilan chiziladi.** Bu muhim: email `<svg/onload=...>@x.co` ko'rinishida
  ham tekshiruvdan o'tadi, `innerHTML` ishlatilsa har bir foydalanuvchi sizning panelingizda kod ishga tushira olardi
  (testda aniq tekshirilgan). Kalit **uzun va tasodifiy** bo'lsin: noto'g'ri urinishlar cheklanmagan.
- **Cheklovlar:** ro'yxatlar 5000 tagacha foydalanuvchi va 2000 tagacha litsenziyani Python'da qayta ishlaydi,
  undan katta hajmda agregatsiyani bazaga ko'chirish kerak (CSV ham shu yuqori chegaraga tayanadi); panel tarjima
  qilinmagan; eski `license/generate/` endpointi hali ishlaydi (panel uni ishlatmaydi). Admin API va CSV eksport
  haqiqiy Django + SQLite bilan `tests/test_tunnels_django.py`da sinaladi.

---

## 🌐 ALTB manzillar: `nom.altb.dev` — 7 kun bepul (jprq.io modeli)

**Avval haqiqat:** har foydalanuvchiga alohida bepul `.uz`/`.com` domen berib bo'lmaydi (har biri pullik), `.vercel.app`
esa faqat Vercel'ga deploy qilingan saytlar uchun, tunnelni u orqali o'tkazib bo'lmaydi. jprq.io (Azim Pulat) ham
shunday qiladi: **egasi BITTA domen sotib oladi** (jprq.site), hamma foydalanuvchi uning subdomenini oladi. Bizda ham
xuddi shu: siz bitta domen olasiz (masalan `altb.dev`, yiliga taxminan $10–15), foydalanuvchilar `nom.altb.dev` oladi.

**Qanday ishlaydi:**
- Ilovada "Use an ALTB address" yoqiladi, nom yoziladi (ixtiyoriy) → relay backend'dan so'raydi → `https://nom.altb.bbroot.com`.
- **Login majburiy:** tokensiz relay hech kimni kiritmaydi. Har manzil egasi admin panelda ko'rinadi.
- **Free:** **7 ta nom bepul, muddatsiz** (admin har bir foydalanuvchiga +7 tagacha bonus bera oladi). **Pro:** 5 ta,
  **Team:** 20 ta (bonus bilan birga). Har bir nom 30 kun ishlatilmasa bo'shatiladi.
- **Nom band bo'lsa** — o'xshash bo'sh nomlar taklif qilinadi (`ali-dev` → `ali-dev-17`, `ali-dev-uz`, `my-ali-dev`),
  ilovada bosiladigan chip bo'lib chiqadi. 30 kun ishlatilmagan nom boshqaga o'tadi.
- **Noqonuniy narsalarga qarshi:** bank/to'lov/brend/kirish sahifasiga o'xshash nomlar rad etiladi (`paypal-login`,
  `kapitalbank-uz`, `my-bank`, `payme`...), har tunnelga daqiqasiga 600 so'rov limiti, har javobda shikoyat havolasi
  (`X-ALTB-Report-Abuse`), har tunnelning o'z sahifasi `https://nom.altb.bbroot.com/__altb/abuse` (tunnel o'chiq
  bo'lsa ham ochiladi) va ommaviy `landing-page/abuse.html`, **24 soatda 3 xil IP'dan shikoyat →
  manzil avtomatik to'xtatiladi**, to'xtatilgan/bloklangan manzillar relay'da 60 soniya ichida uziladi.
  Bu kontentni o'qib tekshirmaydi (tunnel trafigini skanerlash maxfiylik va texnik jihatdan to'g'ri emas):
  himoya — egasi ma'lumligi + tez shikoyat + bloklash.
- **Admin panel:** yangi **ALTB addresses** (kim, qaysi manzil, onlayn, 7 ta bepul manzil limiti, so'rovlar, shikoyatlar;
  Suspend / Ban owner / Restart trial / Release) va **Abuse reports** (Resolve / Dismiss / Suspend) bo'limlari.

**Ishga tushirish tartibi:**
1. Domen sotib oling, Cloudflare'ga ulang (`altb-relay/DEPLOY.md`, 2-qadam): `*` CNAME → relay manzili.
2. Backend: `python manage.py makemigrations accounts && python manage.py migrate` (3 ta yangi model:
   `TunnelAccount`, `Subdomain`, `AbuseReport`). `settings.py`ga: `RELAY_API_KEY = os.environ.get("RELAY_API_KEY")`,
   `ALTB_PUBLIC_DOMAIN = os.environ.get("ALTB_PUBLIC_DOMAIN", "altb.dev")` (Render blokida allaqachon bor).
3. Render: `render.yaml` endi relay'ni ham yaratadi va `RELAY_API_KEY`ni ikkalasiga bir xil beradi.
   Relay'ga `BACKEND_API=https://<backend>.onrender.com/api` kiriting. ⚠️ Bepul relay 15 daqiqada uxlaydi —
   tunnellar uchun doim yoqiq tarif kerak (Render Starter yoki arzon VPS + `altb-relay/Caddyfile`).
4. `desktop-app-electron/main.js`: `DEFAULT_API_BASE`, `RELAY_URL` (`wss://.../connect`), `RELAY_PUBLIC_DOMAIN`.
   `landing-page/abuse.html` va `join.html`: `API_BASE`.
5. Ilovani qayta build: `git tag v1.1.0 && git push origin v1.1.0` → GitHub Actions `.exe/.dmg/.AppImage`ni Release'ga
   yuklaydi. Sayt (Vercel) yuklab olish havolalari `releases/latest`ga qarasa, o'zi yangilanadi.

**Testlar:** `python backend-auth/tests/test_tunnels_django.py` (haqiqiy Django + SQLite, 42 tekshiruv),
`node altb-relay/tests/relay.test.js` (soxta backend + soxta ilova, 25 tekshiruv; shikoyat sahifasi ham),
`node desktop-app-electron/tests/relay-reconnect.test.js` (real WebSocket server, 4 tekshiruv),
`node desktop-app-electron/tests/diagnostics.test.js` (real TCP/HTTPS/WebSocket, 5 tekshiruv). Admin panelni soxta
ma'lumot bilan ko'rish: `python backend-auth/tests/dev_admin_server.py` → http://localhost:8765/api/admin/ (kalit `admin-key`).
**Sinalgan (v1.0.13):** Electron ilova real Render relay orqali, relayni qayta ishga tushirganda avtomatik qayta ulanish,
`*.altb.bbroot.com` HTTPS, Neon Postgres, admin panel. Cloudflare o'z domeni va Google "Publish" hali hisob egasini kutmoqda.

---

## 🆕 Bu bosqich: noto'g'ri da'volar tuzatildi, hisobga bog'langan Pro, telefon, o'zbekcha tarjima

### 1) Topilgan va tuzatilgan noto'g'ri da'volar (avval buni o'qing)
Tarjima paytida inglizcha manbaning o'zida kodda **yo'q** narsalar sotilayotgani chiqdi. Tarjima
qilish xatoni ko'paytirardi, shuning uchun avval tuzatdim. Quyidagilar sizning qaroringiz, xohlasangiz qaytaring:

| Oldin (saytda/ilovada) | Haqiqat | Nima qildim |
|---|---|---|
| "Built-in rate limiting" + Settings'dagi 2 ta tugma | Hech qayerda amalga oshirilmagan | Saytdan **"Replay any request"** (haqiqiy, Pro) bilan almashtirdim; soxta tugmalar olib tashlandi |
| "Auth-gated / private by default" | Noto'g'ri: havolasi bor har kim kiradi, parol faqat Pro va qo'lda | "Password protection (Pro)" + FAQ'da halol javob |
| Team: SSO, rollar, umumiy workspace, "priority speed" | Yo'q | "(coming soon)" deb belgilandi / olib tashlandi |
| "A few words from people running ALTB every day" + 3 ta ismli iqtibos | O'zim o'ylab topganman, haqiqiy odamlar emas | **Bo'lim va menyu havolalari olib tashlandi.** Haqiqiy fikrlar paydo bo'lganda qaytaring |
| Footerda doim yonib turgan "All systems operational" | Orqasida monitoring yo'q | Olib tashlandi |
| "CLI is a single binary with no dependencies" | Node.js 16+ kerak | FAQ to'g'rilandi |
| jprq.io'dan olingan iboralar (OG tavsif, footer, "Every request in view" x3) | Avvalgi tozalashda tanlab qidirgan edim, qolib ketgan | Qayta yozildi |
| Kirish ekrani: "sync … tunnels", "We only store the email" | Tunnellar sinxronlanmaydi; backend IP va qurilma ID'sini ham saqlaydi | To'g'rilandi |
| Litsenziya muddati ilovada tekshirilmasdi | 30 kunlik Pro abadiy Pro bo'lib qolardi | **Tuzatildi** (muddati o'tgan = Free) |
| "Deactivate" kalitni serverda bo'shatmasdi | Boshqa qurilmada qayta faollashtirib bo'lmasdi | Server endpointi qo'shildi |
| Settings: "Auto-update", "Launch at login" | Tugmalar hech narsa qilmasdi | **Haqiqatan ulandi** |
| Maxfiylik siyosati | IP manzillar va taklif bog'lanishlari ro'yxatda yo'q edi | Qo'shildi; Shartlardan relay'dagi "rate limit" olib tashlandi |

`python tests/test_claims_guard.py` shu da'volar qaytib kelsa yiqiladi.

### 2) Smoke-skript — haqiqiy backend'ni bir buyruqda tekshiradi
```bash
python backend-auth/smoke_test.py                                  # http://localhost:8000/api
python backend-auth/smoke_test.py https://NOM.onrender.com/api
ADMIN_API_KEY=... python backend-auth/smoke_test.py URL            # litsenziya oqimini ham tekshiradi
python backend-auth/smoke_test.py URL --read-only                  # bazaga yozmaydi
```
Tekshiradi: health, admin endpoint kalitsiz yopiqligi, Google endpoint soxta tokenni rad etishi,
token soxtalashtirib bo'lmasligi, CORS, bazaga yozish (referral), litsenziya hayot sikli
(yaratish, 1-qurilmada faollashtirish, 2-qurilmada rad etilishi, bo'shatish, qayta faollashtirish).
**Eslatma:** yozuvchi tekshiruvlar bazada 1 ta referral yozuvi va (kalit bilan) 1 ta sinov litsenziyasi
(`smoke+...@example.com`) qoldiradi, uni admin panelda bekor qiling.
Skriptning o'zi to'g'ri va 4 xil nosoz soxta serverga qarshi sinalgan, lekin **haqiqiy Django'ga qarshi hali ishga tushirilmagan**.

### 3) Hisobga bog'langan Pro (kalit ko'chirib qo'yish shart emas)
Admin panelda litsenziyani **email'ga** berasiz, egasi ilovaga kirgach Pro o'zi yoqiladi
(ilova ochilganda ham har safar tekshiriladi). Muddati o'tsa yoki bekor qilinsa Free'ga qaytadi.
- Kirishda backend **imzolangan token** beradi (HMAC-SHA256, 30 kun, har sinxronizatsiyada yangilanadi).
  `/api/license/mine/` email'ni so'rovdan emas, **faqat token ichidan** oladi, shuning uchun birovning
  litsenziyasini so'rab bo'lmaydi. `SECRET_KEY` almashsa hamma qayta kiradi.
- Hisob litsenziyasi **qurilmaga bog'lanmaydi** (kalitli litsenziya esa avvalgidek 1 qurilmaga bog'liq).
  Kalitni ulashish oson, hisobni ulashish uchun pochta qutisiga kirish kerak. Bu ongli tanlov.
- Kalitli va hisobdagi litsenziyadan yaxshisi tanlanadi (Team > Pro, teng bo'lsa muddati uzoqrog'i).
- Chiqib ketganda hisobdan kelgan Pro o'chadi (umumiy kompyuterda qolib ketmasin), kalitli qoladi.
- Offline bo'lsa mavjud litsenziya saqlanadi.

### 4) Telefon va planshet
360 / 390 / 768 px kenglikda **o'lchandi** (Chromium): gorizontal siljish, 36 px dan kichik bosish joylari,
11 px dan kichik matn, iOS'da input'ga bosganda sahifa kattalashishi (16 px), menyu, past ekranda oyna.
Topilgan va tuzatilganlar: `cli-docs.html` telefonda siljirdi (493 px), havolalar 15 px balandlikda edi,
yuqori panel to'lib ketgan edi (telefonda panel tugmasi yashirildi, katta tugma hero'da), "altb relay"
belgisi yetim qolgan edi (endi vertikal marshrut chizig'i), `join.html` input'lari 15 px edi.
**Haqiqiy iPhone/Android'da sinalmagan**, faqat brauzer o'lchovi. Notch/safe-area va haqiqiy sensor
xatti-harakatini o'zingiz bir ko'rib chiqing.

### 5) O'zbekcha tarjima (sayt, join sahifasi, desktop ilova)
Eski tizim faqat 22 ta sarlavhani almashtirardi. Yangi dvigatel (`i18n/engine.js`) **hamma matnni**,
placeholder/aria-label/title'ni va keyin dinamik hosil bo'ladiganlarni ham tarjima qiladi; inglizchaga
qaytganda **asl matn aynan tiklanadi** (testlangan). Til tugmasi: saytda `🌐 UZ/EN`, ilovada kirish
ekranida va Sozlamalar → Til. Brauzer tili o'zbekcha bo'lsa avtomatik o'zbekcha ochiladi.
- Qamrab olingan: landing, `join.html`, ilovaning hamma ekrani (kirish, tunnellar, so'rovlar, tafsilot paneli,
  sozlamalar, modallar, onboarding) va xato xabarlari.
- **Tarjima qilinmagan:** Shartlar/Maxfiylik sahifalari va CLI hujjatlari (yuridik matnni o'zim tarjima
  qilmadim), admin panel, tray menyusi va o'rnatuvchi (asosiy jarayon/OT matnlari), sana formati,
  cloudflared'dan kelgan xabarlar, Google oynalari.
- ⚠️ **Tarjimani o'zbek tilida so'zlashuvchi odam o'qib chiqishi kerak.** Men yozdim, ona tilida so'zlashuvchi
  tekshirmagan. Atamalar (tunnel, relay, webhook, "reliz") va uslub sizning didingizga mos bo'lmasligi mumkin.
- Tahrirlash: `i18n/landing.json`, `join.json`, `app.json` → `python i18n/build.py`.
  `python tests/test_i18n_coverage.py` tarjimasiz qolgan har bir matnni topadi.

### 6) Barcha testlar
```bash
python backend-auth/tests/run_all.py                    # backend (soxta Django bilan)
node desktop-app-electron/tests/http.test.js            # + license.test.js, prefs.test.js
python tests/test_i18n_coverage.py && python tests/test_claims_guard.py
python tests/browser_i18n.py && python tests/browser_join.py && python tests/browser_app.py && python tests/browser_mobile.py
python tests/browser_admin.py                           # admin panel + haqiqiy admin_api.py
```
Brauzer testlari Playwright talab qiladi. **Hammasi shu bosqichda yashil o'tgan.**

**Sinalmaganlar (birinchi haqiqiy ishga tushirishda ko'rasiz):** haqiqiy Django + baza (internet yo'q edi,
Django soxta), haqiqiy Render deploy, haqiqiy Google kirishi, haqiqiy qurilmalar, Electron'ning o'zi
(testlar renderer va `main.js` funksiyalarini alohida ishga tushiradi, to'liq ilovani emas).

---

## 🚀 Render'ga chiqarish tayyorligi

### Avval: 3 ta xato topilib tuzatildi (bularni men yozgan edim)
1. **Invite havolasi 404 berardi.** Ilova `auth-gate.html` ga yo'naltirardi, lekin u fayl
   Netlify'ga yuklanadigan papkada emas, backend papkasida edi. Endi
   `landing-page/join.html` bor va ilova shu sahifaga yo'naltiradi. Do'st kod bilan
   ro'yxatdan o'tgach "Download ALTB" tugmasini ko'radi (avval 404 ga tushardi).
2. **Server uxlaganda kirish ekrani qotib qolardi.** `httpPostJson`da timeout yo'q edi.
   Endi 75 soniyada uziladi, uxlab turgan serverning HTML 503 javobi tushunarli xabarga
   aylanadi, 4 soniyadan ko'p kutilsa "server uyg'onmoqda" deb yoziladi.
3. **`.env` (Gmail App Password bilan) har bir zip ichida yuborilgan.** Endi zip ichida
   yo'q, o'rniga `backend-auth/.env.example` bor. Sizning lokal `.env` faylingiz joyida
   qoladi (zip uni o'chirmaydi).

### ⚠️ Render'ning bepul Postgres bazasi 30 kunda tugaydi
Render hujjatiga ko'ra bepul baza yaratilganidan 30 kun o'tgach muddati tugaydi, 14 kunlik
imkondan keyin **o'chiriladi**. Bunda foydalanuvchilar va **pullik litsenziyalar**
yo'qoladi. Men avval "Render'da bepul Postgres bor" deb to'liq bo'lmagan ma'lumot
bergan edim, shuni tuzataman. Shu sababli `render.yaml` bazani yaratmaydi: `DATABASE_URL`
ni o'zingiz berasiz. Muddatsiz bepul tarif beradigan tashqi Postgres xizmatlari bor
(masalan Neon), lekin ularning joriy shartlarini men tekshira olmadim, o'zingiz tekshiring.
SQLite ham yaramaydi: Render'da fayl tizimi vaqtinchalik.

Bepul web servis 15 daqiqa trafiksiz qolsa uxlaydi, uyg'onishi ~30–60 soniya, oylik bepul
soat limiti ham bor. Uxlamasligi uchun pullik Starter (taxminan $7/oy, Render sahifasida
tekshiring) kerak. Hozircha ilova bu kutishni foydalanuvchiga tushuntiradi.

### Bepul bulut rejasi (0 so'm)

To'liq bepul zanjir tayyorlandi: Student Pack domeni (`altb.dev` / `altb.me`) +
Cloudflare (DNS/SSL/wildcard Worker) + Render (backend va relay) + Neon (baza).
Qadamlar: [`deploy/FREE-CLOUD.md`](deploy/FREE-CLOUD.md), wildcard Worker:
[`deploy/cloudflare-worker`](deploy/cloudflare-worker).

Muhim: relay bepul tarifda uxlab qolmasligi uchun ilova tunnel ochiq turganda
har 25 soniyada `{"type":"ping"}` yuboradi; Cloudflare'ning 100 soniyalik bo'sh
WebSocket uzilishi ham shu bilan yopiladi. Relay manzili endi `site-config.json`
dagi `relay_url` orqali build qilmasdan ham almashadi.

### Qadamlar (tartib bilan)
0. **Gmail App Password'ni almashtiring.** Tekshiruv paytida uning qiymati mening tool
   natijamda chiqib qoldi. Yangisi 1 daqiqa: https://myaccount.google.com/apppasswords
   Shuningdek `git ls-files | findstr /i "\.env"` ishga tushiring, hech narsa chiqmasligi kerak.
   `backend-auth/.env` chiqsa: `git rm --cached backend-auth/.env`, commit, push, va parolni
   albatta almashtiring (tarixda qoladi).
1. Zip'dagi fayllarni loyihangiz ustiga ko'chiring.
2. `jprqbackend/settings.py` ning **eng oxiriga** `backend-auth/render_settings.py` ichidagi
   blokni qo'shing. Lokal ishlaganda u hech narsani o'zgartirmaydi (testlangan).
3. `python backend-auth/check_deploy.py` ni ishga tushiring va "Hammasi joyida" chiqquncha
   tuzating. U `manage.py`, migratsiyalar (Referral, ip_address, License), settings bloki,
   `render.yaml` ichidagi loyiha nomi va `.env` kuzatilayotganini tekshiradi.
   Migratsiya yetishmasa: `python manage.py makemigrations accounts`
4. Postgres yarating va `DATABASE_URL` ni oling (yuqoridagi ogohlantirishga qarang).
5. `git add . && git commit -m "deploy" && git push`
6. Render: **New → Blueprint** → repozitoriy. So'ralganda `DATABASE_URL`,
   `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `GOOGLE_CLIENT_ID` ni kiriting.
   `SECRET_KEY` ni Render o'zi yaratadi. `ADMIN_API_KEY` (master API kaliti) va `ADMIN_PASSWORD` (panel paroli) ni Environment bo'limiga qo'shing.
7. Deploy tugagach `https://<nom>.onrender.com/api/health/` ochilsa `{"ok": true}` chiqishi kerak. Admin panel: `https://<nom>.onrender.com/api/admin/`
8. Olingan manzilni **2 joyga** yozing:
   - `desktop-app-electron/main.js` → `DEFAULT_API_BASE` = `https://<nom>.onrender.com/api`
   - `landing-page/join.html` → `API_BASE` = `https://<nom>.onrender.com/api/auth`
9. `landing-page` ni Netlify'ga qayta yuklang, ilovani qayta build qiling.
10. Sinab ko'ring: `join.html?ref=KOD` → email → kod → "You're in".
    Dev'da manzilni qayta build'siz almashtirish: `ALTB_API_BASE=http://localhost:8000/api`

### Sinovlar
`python backend-auth/tests/run_all.py` · `node desktop-app-electron/tests/http.test.js` ·
`python tests/browser_join.py` · `python tests/browser_app.py` (oxirgilari Playwright talab qiladi)

**Sinovdan o'tdi (hammasi shu sessiyada ishga tushirilgan):**
- `main.js` ning haqiqiy `httpPostJson`/`apiBase` funksiyalari mahalliy serverga qarshi: oddiy javob,
  4xx, HTML 503, JSON bo'lmagan 200, jim server (timeout), env bilan almashtirish
- `join.html` haqiqiy Chromium'da, soxta backend bilan: 10 holat (jim server, 503, 429, tarmoq uzilishi,
  noto'g'ri `?ref=`, referral kodi yuborilishi)
- Ilova kirish ekrani va invite havolasi (Electron API soxta). Admin panel alohida: `tests/browser_admin.py`
- `render_settings.py` bloki: lokalda hech narsani o'zgartirmaydi; productionda host, DB, SSL, cookie,
  CORS, WhiteNoise; `SECRET_KEY`/`DATABASE_URL` yo'q bo'lsa ochiq xato; ikki marta ishlatilsa takrorlanmaydi
- `check_deploy.py`: to'liq bo'lmagan loyiha, to'liq loyiha, settings bloki yo'qligi, eski migratsiya,
  git'da kuzatilayotgan `.env`

**Sinovdan O'TMADI (bularni birinchi deploy'da ko'rasiz):**
- Haqiqiy Render'ga deploy. `render.yaml` sintaksisi (`rootDir`, `generateValue`, `sync: false`,
  `healthCheckPath`), `PYTHON_VERSION`, paket versiyalari va `ssl_require` ning Render bazasi bilan
  ishlashi mening bilimimga tayanadi, ishga tushirib ko'rilmagan
- `render.yaml` Django loyihangiz `backend-auth/` ichida (`manage.py` shu yerda) va nomi `jprqbackend`
  ekanini faraz qiladi. `check_deploy.py` buni tekshiradi
- Haqiqiy Django va bazada `establish_session`/referral (sinov muhitida internet yo'q edi, Django soxta)
- Haqiqiy Google bilan kirish (oldingi bo'limga qarang)

---

## 🆕 Hisob tizimi: Google bilan kirish + email-kod

Ilova endi ochilganda **kirish ekrani** chiqadi. Ikki yo'l:
- **Continue with Google** — brauzer ochiladi, Google'da hisobni tanlaysiz, ilovaga qaytasiz
- **Continue with email** — email → 6 xonali kod → kirish (Google hisobi bo'lmaganlar uchun)

Kirgandan keyin chap pastda ism, email va **Sign out** ko'rinadi. Invite
(referral) bo'limidagi email avtomatik to'ldiriladi. Ikkala kirish usuli
backend'dagi bitta `establish_session()` funksiyasidan o'tadi.

### Xavfsizlik: nima uchun `tokeninfo` tekshiruvi bor
Faqat "token Google'dan ekanini" tekshirish yetmaydi: boshqa biror ilovaga
berilgan Google token'ini bizga yuborib, o'sha foydalanuvchi nomidan kirish
mumkin bo'lardi. Shuning uchun backend token **aynan bizning `GOOGLE_CLIENT_ID`
uchun** berilganini (`aud`) tekshiradi. Kalit sozlanmagan bo'lsa — hech
kimni kiritmaydi (fail-closed). Token URL'da emas, POST body/header'da yuboriladi.

### Nima sinovdan o'tdi, nima o'TMADI (halol)

**Sinovdan o'tdi:**
- *Kirish ekrani* — haqiqiy brauzerda (Chromium) 8 ta tekshiruv: noto'g'ri email
  xatosi, qisqa kod rad etilishi, kod bosqichi, ilovaga kirish, sidebar'da email,
  Sign out, Google tugmasi, JS xatosi yo'qligi. **Eslatma:** bunda Electron API
  soxta (stub) edi — ya'ni ekran mantiqi sinaldi, `main.js`dagi handlerlar emas
- *Backend `google_auth`* — **haqiqiy `views.py`** kodi 9 ta holatda: kalit
  sozlanmagan → rad; token yo'q → 400; **boshqa ilova tokeni → 401**;
  tasdiqlanmagan email → 401; Google ishlamasa → 401; to'g'ri token → email
  kichik harfga o'tadi, yangi/eski foydalanuvchi; token hech qachon URL'da emas;
  profil olinmasa ham kirish ishlaydi; referral faqat yangi foydalanuvchiga,
  o'ziga emas. **Eslatma:** sinov muhitida internet yo'q edi (Django o'rnatilmadi),
  shuning uchun Django va ma'lumotlar bazasi soxta bilan almashtirildi. Ya'ni
  xavfsizlik shoxlari haqiqiy kodda sinaldi, lekin DB bilan ishlashi emas

**Sinovdan o'TMADI:**
- `main.js`dagi Google OAuth oqimi (`google-login`, mahalliy server, token
  almashinuvi) va email-kod handlerlari — faqat sintaksis tekshirildi, ishga
  tushirilmadi
- Haqiqiy Google bilan to'liq aylanish (menda sizning kalitlaringiz yo'q)
- Haqiqiy Django + ma'lumotlar bazasida `establish_session` va referral hisobi

Birinchi haqiqiy urinishda xato chiqishi mumkin. Eng ehtimoli:
`client_secret is missing` — pastdagi 4-qadamga qarang.

### 🔴 Sizdan kerak (Google kalitlari, ~5 daqiqa)

**Loyiha allaqachon bor:** `banded-oven-517001-i8` (project number `778279795173`).
Bu ikki qiymat loyihani bildiradi, lekin Google tugmasi uchun yana bitta narsa —
**OAuth Client ID** — kerak. Usiz Google "qaysi ilova?" ekanini bilmaydi.

1. https://console.cloud.google.com/apis/credentials/consent?project=banded-oven-517001-i8
   → "Get started" → App name: `ALTB`, support email: o'z Gmail'ingiz,
   Audience: **External**, contact email: o'zingiz → Create.
2. https://console.cloud.google.com/auth/clients/create?project=banded-oven-517001-i8
   → Application type: **Desktop app** → Name: `ALTB Desktop` → Create.
3. Chiqqan **Client ID**'ni (`...apps.googleusercontent.com`) nusxalab, shu chatga yuboring.
   Desktop turida Client Secret shart emas.
4. Men uni `main.js` + backend `.env`ga yozib, yangi build (`v1.0.4`) chiqaraman va saytga qo'yaman.

Eslatma: agar loyihada allaqachon "Desktop" turidagi OAuth client bo'lsa, 2-qadamni
o'tkazib yuborib, o'sha Client ID'ni yuboring. Web turidagi client bo'lsa, Client Secret
ham kerak bo'ladi.

---

---

## 🎨 Dizayn tizimi (yangi — butun loyiha bo'ylab bir xil)

Sayt, desktop ilova va admin panel endi **bitta dizayn tilida**:

| Token | Qiymat | Vazifasi |
|---|---|---|
| `--bg` | `#141A22` | ko'k-kulrang asos (qora emas) |
| `--bg-card` | `#1B232D` | kartochka yuzasi |
| `--border` | `#2E3B4A` | chiziqlar |
| `--amber` | `#F5A524` | **asosiy harakat** — yuklash, saqlash, yaratish |
| `--accent` | `#34D399` | **faqat jonli holat** — tirik tunnel, 200 javob |

**Shrift:** Space Grotesk (sarlavha/matn) + JetBrains Mono (port, URL, kod).

**Nega shunday:** avvalgi "qora fon + kislotali yashil" — AI generatsiya qilgan
saytlarning eng keng tarqalgan andozasi. Yashil endi bezak emas, **ma'no**
tashiydi: yashil ko'rsangiz — bu tirik narsa.
