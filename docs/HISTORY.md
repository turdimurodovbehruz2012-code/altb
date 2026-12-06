# ALTB — eski bosqichlar yozuvi

> ⚠️ **Eskirgan.** Bu yerda oldingi bosqichlarda yozilganlar saqlangan, ularning bir qismi endi to'g'ri emas (masalan eski soxta admin panel, `localStorage` bilan API manzili, jprq.io'dan ko'chirilgan iboralar, soxta fikrlar bo'limi, yo'q xususiyatlar haqidagi da'volar). Joriy holat uchun `README.md`ga qarang.

## 🔴 SIZ TO'LDIRISHINGIZ KERAK (1 ta narsa)

`landing-page/index.html` ichida "Getting Pro" oynasida karta raqami
hozircha **to'ldirilmagan**:

```html
<code id="payCard">0000 0000 0000 0000</code>
```

Shu joyga o'zingizning Humo/Uzcard raqamingizni yozing. Men uni o'zim
qo'ya olmayman — sizning shaxsiy ma'lumotingiz.

Shuningdek `mailto:` havolalari hozir `turdimurodovbehruz2012@gmail.com`
ga ketadi (3 joyda: Contact, Team plan, Getting Pro). Keyinchalik
brendlangan pochtaga (`hello@altb.dev`) o'zgartirsangiz bo'ladi.

---

## ✅ Tugmalar — hammasi endi ishlaydi

Avval saytda **16 ta o'lik havola va 3 ta ishlamaydigan tugma** bor edi.
Har biri brauzerda sinovdan o'tkazildi:

| Element | Avval | Endi |
|---|---|---|
| Nav (Features, Use cases, Pricing, Testimonials, FAQ) | `href="#"` | tegishli bo'limga silliq scroll |
| Mobil menyu (5 ta havola) | `href="#"` | xuddi shunday |
| Footer: Features, Pricing | `href="#"` | bo'limlarga |
| Footer: Changelog | `href="#"` | GitHub Releases |
| Footer: About/Blog/Contact | `href="#"` | What it does / Source / mailto |
| "Get started" (Free) | hech narsa | yuklash bo'limiga scroll |
| "Upgrade to Pro" | hech narsa | **to'lov oqimi oynasi** (3 qadam + karta nusxalash) |
| "Contact sales" | hech narsa | mailto (Team plan) |
| "All downloads" | yo'q edi | **yangi oyna** — 3 ta platforma + hajmi |

### Yangi: "Getting Pro" oynasi
To'lov hali avtomatik emasligini **yashirmaydi** — aksincha, 3 qadamli
aniq yo'riqnoma beradi: pul yuboring → yozing → kalit oling. Pastida
"pul to'lashni istamasangiz — 3 do'st taklif qiling, bir oy bepul"
degan eslatma ham bor.

### Animatsiya
- Sticky nav — scroll qilganda orqa fon blur bilan paydo bo'ladi
- Oynalar `opacity` + `transform` bilan ochiladi (GPU, qotmaydi)
- `will-change` faqat animatsiya paytida yoqiladi, keyin o'chadi
- `prefers-reduced-motion` hurmat qilinadi
- Anchor scroll `scroll-margin-top` bilan — sarlavha nav ostida qolmaydi

---

## ✅ Bu bosqichda tekshirilgan va tuzatilgan

Har bir ekran brauzerda haqiqatan ishga tushirilib, JS xatolari qidirildi:

- **Admin paneldagi sintaksis xatosi tuzatildi** — `generateLicense` funksiyasi
  noto'g'ri yopilgan edi (`});` o'rniga `}`). Bu **butun admin panel JS'ini**
  ishdan chiqarib turgan edi: login, jadvallar, grafik — hech biri ishlamasdi
- Admin paneldagi qolgan `jprq` brendi `ALTB`ga o'zgartirildi
- Login oqimi (email → kod → parol → 2FA) uchidan uchiga sinovdan o'tkazildi
- Litsenziya yaratish oynasi, Users jadvali, grafik — hammasi ishlaydi
- Desktop ilovaning barcha ekranlari (Tunnels, Requests, Settings, New tunnel)
  xatosiz ishlaydi

---

## 🆕 Bu bosqichda qo'shilgan

### Saytning bosh ekrani — marshrut dizayni
Yuklab olish endi kartochkalar to'plami emas, **marshrut**:
`sizning kompyuteringiz → altb relay → jonli URL`. Bu mahsulotning mohiyatining
o'zi. Yuklash tugmasi "kompyuter" uchida, manzil kartochkasida esa haqiqiy
so'rovlar oqimi ko'rinadi.

Harakat bitta joyda: chiziq bir marta chiziladi, paketlar oqadi. Boshqa
joyda hover-animatsiya yo'q.

### Ilovaning bo'sh ekrani endi eng foydali ekran
"No active tunnels" degan o'lik matn o'rniga — ilova kompyuteringizni
skanerlab, **topilgan serverlarni bir bosishlik tugma** sifatida ko'rsatadi:

```
● localhost:8000   Django      Share this
● localhost:5173   Vite        Share this
```

Foydalanuvchi port raqamini bilishi ham shart emas.

### "New tunnel" oynasi qayta tartiblandi
Port endi birinchi (asosiy narsa), ruxsat haqidagi eslatma pastga —
kichik izoh sifatida ko'chirildi.

### Custom domen — Cloudflare hisobisiz
Relay serverga CNAME-asosidagi domen qo'llab-quvvatlashi qo'shildi:
- Foydalanuvchi o'z domenida CNAME yozuvi qo'shadi → tayyor
- `Caddyfile` — istalgan domenga **avtomatik bepul HTTPS**
- `_domain-check` — faqat haqiqatan ulangan domenlarga sertifikat beriladi

---

```
jprq-full-project/
├── .github/workflows/       ← YANGI: Mac/Windows/Linux avtomatik build
├── landing-page/            ← sayt, Download tugmalari GitHub Releases'ga ulangan
├── desktop-app-electron/    ← HAQIQIY Electron ilova (cloudflared bilan)
├── admin-panel/             ← admin boshqaruv paneli (demo, real emas)
├── backend-auth/            ← email-kod backend (SIZ ALLAQACHON SINAB ISHGA TUSHIRDINGIZ ✅)
├── altb-relay/              ← markazlashtirilgan *.altb.dev tunnel-server
├── altb-cli/                ← GUI'siz, terminal orqali ishlaydigan versiya
└── edutizim-pwa/            ← EduTizim uchun PWA fayllar
```

---

## 🆕 YANGI: Taklif qilish tizimi (Referral) + CLI docs sahifasi

### Buzilgan "CLI docs" havolasi tuzatildi
`landing-page/cli-docs.html` — to'liq CLI hujjatlar sahifasi (o'rnatish,
buyruqlar, misollar). Sayt'dagi 3 ta joydagi "CLI docs" havolasi endi
shu sahifaga olib boradi (avval `#` bo'sh havola edi).

### Taklif qilish tizimi (referral)
Endi har bir email tasdiqlangan foydalanuvchi **o'ziga xos taklif
kodi** oladi. Tasdiqlash tugagach, `auth-gate.html` avtomatik ravishda
"Your invite link" ekranini ko'rsatadi — foydalanuvchi shu havolani
do'stlariga yuboradi.

**Qanday ishlaydi:**
1. Foydalanuvchi o'z havolasini ulashadi: `auth-gate.html?ref=ABC123`
2. Do'sti shu havola orqali kirib, email'ini tasdiqlaydi
3. Backend avtomatik ravishda "kim kimni taklif qilgani"ni yozib boradi
4. **Har 3 ta muvaffaqiyatli taklif** uchun, taklif qilgan odamga
   **avtomatik 1 oylik bepul Pro litsenziya** beriladi (hech kim qo'lda
   hech narsa qilishi shart emas — bu to'liq avtomatik)

**Backend'da nima qo'shildi:**
- `Referral` va `ReferredUser` modellari (`models.py`)
- `POST /api/referral/status/` — foydalanuvchining kodi va necha kishi
  taklif qilinganini qaytaradi
- `verify_code` endpointi endi `referral_code` parametrini ham qabul
  qiladi va avtomatik hisoblashni amalga oshiradi

**O'rnatish:** `models.py`, `views.py`, `urls.py`ni yangilaganingizdan
keyin:
```bash
python manage.py makemigrations accounts
python manage.py migrate
```

### Kelajakda qo'shsa bo'ladigan narsa
Hozircha bu tizim faqat backend + veb-sahifada (`auth-gate.html`)
ishlaydi. Kelajakda buni desktop ilovaning Settings bo'limiga ham
qo'shish mumkin (foydalanuvchi ilova ichidan ham o'z havolasini
ko'rishi uchun) — bu keyingi qadam bo'lishi mumkin.

---

## 🆕 YANGI: Mac/Ubuntu uchun ham .dmg/.AppImage — Mac kompyuterisiz

Siz Mac kompyuterga ega emassiz, lekin **GitHub Actions** orqali GitHub'ning
o'zi bepul "bulutdagi Mac"da build qilib beradi. `.github/workflows/build.yml`
qo'shildi — bu ishga tushganda, bir vaqtning o'zida:

- **Windows**da → `.exe`
- **haqiqiy Mac**da (GitHub'ning serveri) → `.dmg`
- **Linux**da → `.AppImage`

yasab, avtomatik ravishda GitHub Release'ga yuklab qo'yadi.

### Qanday ishga tushirish

1. `.github` papkasini ham GitHub'ga yuklaganingizga ishonch hosil qiling:
   ```bash
   cd Desktop\jprq-full-project
   git add .
   git commit -m "Cross-platform build workflow"
   git push
   ```
2. GitHub'da repositoriyangizga o'ting → **"Actions"** bo'limi
3. "Build ALTB Desktop App" workflow'ini ko'rasiz → **"Run workflow"** tugmasini bosing
4. 5-10 daqiqa kuting (uchala platforma parallel build bo'ladi)
5. Tugagach, **Releases** bo'limida yangi `.dmg` va `.AppImage` fayllari
   avtomatik paydo bo'ladi (avvalgi `.exe` bilan bir qatorda)

Bundan keyin, har safar yangi versiya chiqarmoqchi bo'lsangiz, shunchaki:
```bash
git tag v1.0.1
git push --tags
```
— uchala platforma **o'zi avtomatik** build bo'lib, Release'ga qo'shiladi.
Endi qo'lda `npm run dist:win` qilish shart emas.

### Landing page allaqachon tayyor

`landing-page/index.html`dagi Mac/Linux tugmalari allaqachon
`ALTB.dmg` va `ALTB.AppImage`ga ulangan edi — yangi fayllar Release'ga
qo'shilgach, ular avtomatik ishlaydi.

---

## 🆕 YANGI: Narx $9 → $5, va admin panelda bepul sinov berish

### Narx pasaytirildi
Pro tarif endi **$5/oy** (avval $9) — sayt, ilova, va admin paneldagi
barcha joylarda yangilandi.

### Admin panelda "bepul 1 oylik sinov"
"Generate license key" oynasida yangi ko'k tugma: **"Give free 1-month
trial (no payment)"**. Bosilsa:
- Plan avtomatik "Pro" qilib tanlanadi
- Payment note'ga "Free trial — no payment received" deb yoziladi
  (shunda keyinchalik qaysi litsenziyalar pullik, qaysilari bepul
  berilganini eslab qolasiz)
- Bir bosishda litsenziya kaliti yaratiladi

Bu — to'lamagan, lekin sizga yoqqan yoki sinab ko'rishni istagan
foydalanuvchilarga tezkor sovg'a berish uchun.

---

## 🆕 YANGI: Menyu paneli (File/Edit/View/Window/Help) olib tashlandi

Ilova oynasining yuqorisidagi standart Electron menyusi endi ko'rinmaydi
— Windows va Linux'da butunlay yo'q, Mac'da faqat "Quit" bilan minimal
holatda qoladi (Mac'ning o'zi buni talab qiladi). Bu ilovani yanada
professional va "tayyor mahsulot" kabi ko'rsatadi.

---

## 🆕 YANGI: ALTB CLI — terminal orqali ishlaydigan versiya

`altb-cli/` — bu desktop ilovaning **GUI'siz** versiyasi. Serverlarda,
CI/CD tizimlarida, yoki terminalni yaxshi ko'radigan dasturchilar uchun.

### Men buni haqiqatan sinab ko'rdim

`cloudflared`ni avtomatik yuklab olishi va ishga tushirishi **haqiqiy
sinovdan o'tdi** — bu eng murakkab qism edi, va u ishlaydi.

### Sinab ko'rish

```bash
cd altb-cli
node bin/altb.js http 3000
```

Yoki butunlay o'rnatib, istalgan joydan `altb` deb ishlatish uchun:

```bash
cd altb-cli
npm install -g .
altb http 3000
```

To'liq qo'llanma `altb-cli/README.md`da.

### Hozircha nima yo'q (kelajakda qo'shsa bo'ladi)

- Requests bo'limi (so'rovlarni ko'rish) — hozircha faqat desktop ilovada
- Parol-himoya — hozircha faqat desktop ilovada
- ALTB relay (*.altb.dev) — hozircha faqat `trycloudflare.com` yoki o'z domeningiz

---

## 🆕 YANGI: Ijtimoiy tarmoq uchun link ko'rinishi + spam himoyasi

### Telegram/Facebook'da chiroyli link ko'rinishi
Endi saytingiz linkini Telegram, Instagram yoki Facebook'ga tashlaganda,
**sarlavha, tavsif va rasm** bilan chiroyli karta chiqadi (avval yalang'och
link chiqardi). Buning uchun `landing-page/og-image.png` (qora-yashil
brendlangan rasm) yaratdim va meta-teglarni qo'shdim.

**MUHIM:** hozircha `og:image`, `og:url` teglari sizning joriy Netlify
manzilingizga (`steady-gnome-747a0f.netlify.app`) ishora qiladi. Domen
sotib olganingizda (`altb.dev` yoki qaysi bo'lsa), `landing-page/index.html`
faylining `<head>` qismidagi shu 4 ta qatorni yangi domeningizga
almashtirishni unutmang.

### Backend spam'dan himoyalandi
Avval faqat "bitta email 1 daqiqada 1 marta" tekshiruvi bor edi. Endi
qo'shimcha 2 ta himoya qatlami:

1. **Kunlik email limiti** — bitta email manzili kuniga ko'pi bilan 10
   marta kod so'rashi mumkin
2. **Soatlik IP limiti** — bitta internet manzilidan (IP) soatiga ko'pi
   bilan 15 marta so'rov yuborish mumkin — bu kimdir minglab soxta
   email bilan Gmail'ning kunlik yuborish limitini "yeb qo'yishining"
   oldini oladi

**Nima qilish kerak:** `models.py` va `views.py`ni yangilagach, migratsiya
qiling:
```bash
python manage.py makemigrations accounts
python manage.py migrate
```

---

## 🆕 YANGI: Sayt ishonchliligi + xato kuzatuvi

### Terms of Service va Privacy Policy
`landing-page/legal/terms.html` va `legal/privacy.html` — footer'dagi
"Privacy"/"Terms" havolalari endi haqiqiy sahifalarga olib boradi
(avval `#` bo'sh havola edi). Bu — foydalanuvchi ishonchini oshiradi
va litsenziya/to'lov jarayoni uchun ham kerak bo'ladi.

**Eslatma:** bular oddiy, tushunarli tilda yozilgan matn — professional
yuridik hujjat emas. Loyiha haqiqiy pullik foydalanuvchilarga chiqqach,
yurist bilan ko'rib chiqish tavsiya etiladi (matnning o'zida ham shu
eslatma bor).

### Testimonials haqida halollik
Sayt'dagi fikr-mulohazalar hozircha **xayoliy** (dizayn uchun namuna) —
kodga shuni eslatib turadigan izoh qo'shdim. Haqiqiy foydalanuvchilaringiz
paydo bo'lgach, ularning roziligi bilan almashtirishni unutmang.

### Xato kuzatuvi (crash reporting)
Endi ilova xato yoki qulab tushish holatlarini **mahalliy faylga**
yozib boradi (`Settings → Report a problem → Open log folder`).

- Hech narsa **avtomatik ravishda tashqariga yuborilmaydi** — bu
  foydalanuvchi maxfiyligini hurmat qilish uchun ataylab shunday
  qilingan
- Kimdir "ilova ishlamayapti" deb shikoyat qilsa, undan shu jurnal
  faylini (`error.log`) so'rab, muammoni aniq ko'rishingiz mumkin
- Qamrab olingan holatlar: asosiy jarayon xatolari, renderer (UI)
  qulab tushishi, va JavaScript xatolari

---

## 🆕 YANGI: Haqiqiy avtomatik yangilanish (electron-updater)

Endi ilova **haqiqatan** o'zini yangilashni biladi — avvalgi "6 soniyada
soxta xabar chiqadi" o'rniga:

- Ilova ishga tushganda GitHub Releases'ni tekshiradi (keyin har 4 soatda bir)
- Yangi versiya topilsa, **fonda avtomatik yuklab oladi** (foydalanuvchi
  hech narsa qilishi shart emas)
- Yuklab bo'lgach, pastki chap burchakda **"Update vX.X.X ready — click to
  restart"** tugmasi chiqadi
- Bosilsa, ilova yopilib, yangi versiya bilan qayta ochiladi

### Qanday ishlaydi (texnik)

`package.json`ga `"publish": { "provider": "github", ... }` qo'shildi —
bu `electron-builder`ga build qilinganda GitHub Releases'ga mos
metadata fayllar ham yaratishni buyuradi.

### Yangi versiya chiqarish tartibi (kelajakda)

1. `package.json`da `"version": "1.0.0"` ni `"1.0.1"`ga oshiring
2. `npm run dist:win` bilan qayta build qiling
3. `dist/` papkasidagi **barcha** fayllarni (nafaqat `.exe`, balki
   `latest.yml` va `.blockmap` fayllarini ham) yangi GitHub Release'ga
   yuklang — bularsiz avtomatik yangilanish ishlamaydi
4. Shu qadar — barcha o'rnatilgan ilovalar keyingi safar ochilganda
   o'zi yangilanadi

**Eslatma:** bu funksiya faqat **build qilingan** (`.exe` orqali
o'rnatilgan) versiyada ishlaydi — `npm start` orqali sinaganingizda
(development rejimida) ishlamaydi, bu — normal holat.

---

## ⚠️ "Upgrade" tugmasi haqida halol tushuntirish

Saytdagi va ilovadagi "Upgrade"/pricing tugmalari hozircha **to'g'ridan-
to'g'ri to'lov qabul qilmaydi** — chunki Click/Payme merchant hisobingiz
hali yo'q (YaTT ro'yxatdan o'tish kutilmoqda). Hozirgi oqim:

1. Foydalanuvchi sizga to'g'ridan-to'g'ri kartaga pul o'tkazadi
   (Telegram/WhatsApp orqali kelishib)
2. Siz admin panelda litsenziya kaliti yaratib, unga yuborasiz
3. U ilovada Settings → License key'ga kiritib faollashtiradi

Bu — **vaqtinchalik, lekin ishlaydigan** yechim. Merchant hisob
ochilgach, "Upgrade bosilganda to'lov, keyin avtomatik yuklanish" degan
haqiqiy oqimni ulaymiz — bu uchun kod tuzilmasi (litsenziya tizimi)
allaqachon tayyor, faqat to'lov integratsiyasi qo'shiladi.

---

## ⚠️⚠️ MUHIM: 2 ta jiddiy tuzatish (albatta o'qing)

### 1) Landing page matni — mualliflik huquqi muammosi tuzatildi

Aniqlandi: sayt matnining bir qismi (bosh sahifadagi sarlavha va tagline)
**jprq.io** nomli haqiqiy, mavjud mahsulotning o'z matnidan deyarli
so'zma-so'z olingan ekan (bu — biz uchun "raqib misoli" sifatida
ko'rsatilgan skrinshotdan kelib chiqqan). Bu tuzatildi — endi bosh
sahifa sarlavhasi original matn bilan.

**Nima qilish kerak:** `landing-page/index.html`ni Netlify'ga qayta
yuklang (avval qilganingizdek — faylni Netlify saytiga sudrab tashlash
yoki "browse files to upload"). Boshqa hech narsa o'zgartirish shart
emas.

### 2) Litsenziya yaratish endpointi endi himoyalangan

Avval **har kim** `generate_license` endpointini chaqirib, o'ziga
bepul Pro/Team litsenziya yarata olardi. Endi bu **maxfiy kalit**
bilan himoyalangan.

**Nima qilish kerak:**

1. `backend-auth/accounts/views.py` faylini (yangilangan versiyasini)
   loyihangizga ko'chiring
2. Django loyihangizning `settings.py` fayliga shu qatorni qo'shing
   (`.env`dan o'qiladigan qilib):

   ```python
   ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY")
   ```

3. `.env` faylingizga (Gmail sozlamalari turgan joyga) yangi qator
   qo'shing — o'zingiz o'ylab topgan, uzun va murakkab maxfiy kalit:

   ```
   ADMIN_API_KEY=shu-yerga-uzun-tasodifiy-parol-yozing-12345xyz
   ```

   (Masalan, buni generatsiya qilish uchun terminalda:
   `python -c "import secrets; print(secrets.token_hex(24))"`)

4. Serverni qayta ishga tushiring (`python manage.py runserver`)

5. Admin panelda birinchi marta "Generate license key" bosganingizda,
   ilova sizdan shu kalitni so'raydi — bir marta kiritsangiz, brauzeringizda
   saqlanib qoladi (boshqa hech kimga aytmang, faqat siz bilishingiz kerak)

---

## 🆕 YANGI: Mening g'oyam — Recent Tunnels + global tezkor tugma

**Recent Tunnels:** Tunnels bo'limining pastida, oxirgi 6 marta
ishlatilgan tunnel sozlamalari (port, domen) chiqadi. Ustiga bosilsa —
xuddi shu sozlamalar bilan bir zumda qayta ishga tushadi, portni qayta
kiritish yoki chip qidirish shart emas.

**Global tezkor tugma:** `Ctrl+Shift+T` (Mac'da `Cmd+Shift+T`) — ilova
yashiringan yoki fonda ishlab tursa ham, istalgan joydan (boshqa
dastur ustida ishlab turgan bo'lsangiz ham) shu tugmalarni bossangiz,
ALTB darhol oldinga chiqib, "New tunnel" oynasini ochadi. Bu — ngrok'da
ham yo'q, professional dasturchilar juda qadrlaydigan tezkorlik.

---

## 🆕 YANGI: 4 ta so'ralgan xususiyat

### 1) Tizim tray belgisi
Ilova oynasini yopganda endi **butunlay o'chmaydi** — tunnellar fonda
ishlashda davom etadi. Yuqori tray'da (Windows'da soat yonida, Mac'da
menyu barida) ALTB belgisi paydo bo'ladi:
- Bosilsa — oynani ko'rsatadi/yashiradi
- O'ng tugma bilan bosilsa — barcha faol tunnellar ro'yxati va ularga
  to'g'ridan-to'g'ri o'tish, "Quit ALTB" (haqiqatan chiqish va barcha
  tunnellarni to'xtatish)

### 2) Birinchi ochilishda qo'llanma (onboarding)
Ilova birinchi marta ochilganda 3 slaydli tanishtiruv chiqadi — ALTB
nima qilishi, qanday tunnel yaratish, va tray haqida. "Skip" yoki
oxirigacha o'tish mumkin. Bir marta ko'rilgach, boshqa chiqmaydi
(`electron-store`da saqlanadi).

### 3) Loyiha nomini avtomatik aniqlash
Tunnel yaratilganda, ilova mahalliy serverning bosh sahifasidan
`<title>` tegini o'qishga urinadi. Topilsa, tunnel kartasida
`localhost:8000` o'rniga masalan **"My Django Project"** deb chiqadi —
qaysi loyiha ekanini eslab qolish osonlashadi.

### 4) Admin panelda o'sish grafigi
Overview bo'limiga **so'nggi 14 kunlik o'sish grafigi** qo'shildi (yangi
foydalanuvchilar va yangi tunnellar, ikkita chiziq bilan). Hozircha
**illyustrativ ma'lumot** bilan ishlaydi (backend hali ulanmagani uchun) —
tashqi kutubxonasiz, sof SVG orqali chizilgan, shuning uchun juda tez
ishlaydi.

---

## 🆕 YANGI: Portni avtomatik aniqlash

"New tunnel" oynasi ochilishi bilan, ilova orqa fonda eng ko'p
ishlatiladigan dasturlash portlarini (Django=8000, React=3000, Vite=5173,
Flask=5000, va h.k. — jami 12 ta) tekshiradi. Qaysi portda haqiqatan
server ishlab turgan bo'lsa, **yashil signal-belgili tugma** sifatida
chiqadi — foydalanuvchi port raqamini bilishi shart emas, shunchaki
bosadi.

Agar faqat **bitta** server topilsa, u avtomatik tanlanadi — foydalanuvchi
hech narsa qilmasdan to'g'ridan-to'g'ri "Start tunnel" bosishi mumkin.

Bu, sayt xuddi sizning kompyuteringizni "o'qib" turgandek tuyg'u beradi
— aynan siz so'ragan "wow" effekti.

---

## 🆕 YANGI: Webhook Replay (Pro xususiyat) + dizayn yangiligi

**Requests bo'limida endi har bir qatorni bosish mumkin** — o'ngdan
chiroyli slide-in panel ochiladi, unda:

- To'liq so'rov/javob sarlavhalari (headers)
- So'rov va javob tanasi (body) — JSON, matn, har qanday format
- **"Replay this request"** tugmasi (Pro) — bir bosishda aynan shu
  so'rovni qayta yuboradi, yangi natijani darhol ko'rsatadi. Bu —
  webhook'larni debug qilishda juda foydali (masalan Stripe/Telegram
  webhook kelib, xato bergan bo'lsa, kodni tuzatib, qayta yuborish shart
  emas — shu tugma bilan qayta sinab ko'rasiz)
- **"Copy as cURL"** tugmasi (hammaga ochiq, Free ham) — so'rovni
  terminalda ishlatsa bo'ladigan `curl` buyrug'iga aylantirib, buferga
  nusxalaydi

Bu ishlashi uchun mahalliy proxy endi so'rov/javob tanasini **butunlay
saqlaydigan** qilib qayta yozildi (avval faqat method/status/vaqt
saqlanardi).

### Bonus tuzatish

Avvalgi "link ochilmayapti" muammosi uchun ikkita narsa qildim:
1. Proxy kodidagi kichik xatoni (javobni ikki marta o'qishga urinish) tuzatdim
2. DNS tayyorligini kutish vaqtini 12 soniyadan ~21 soniyagacha uzaytirdim

Agar hali ham xato chiqsa, bu Windows'ning DNS keshi bilan bog'liq
bo'lishi mumkin — `ipconfig /flushdns` buyrug'ini administrator sifatida
ishga tushiring va brauzerni qayta oching.

---

## 🆕 YANGI: Markazlashtirilgan *.altb.dev tunnel tizimi (ngrok modeli)

Bugun tushundik: ngrok/jprq.io har bir foydalanuvchidan domen sotib
olishni talab qilmaydi — ular **o'zlari bitta domenga** egalik qiladi,
foydalanuvchilar shu domen ostidan nom oladi. Shu modelni qurdik.

**`altb-relay/`** — bu doim ishlab turadigan (24/7) markaziy server.
Domeningizni ertaga sotib olganingizda, `altb-relay/DEPLOY.md`dagi
4 qadamni bajarsangiz, tizim to'liq ishga tushadi.

Ilovada endi "New tunnel" oynasida **"Use an ALTB address"** toggle
paydo bo'ldi — yoqilsa, foydalanuvchi `nom.altb.dev` manzilini oladi,
hech qanday domen yoki Cloudflare hisobi kerak emas (bu — sizning
domeningiz orqali ishlaydi, ularning emas).

**Hozirgi holat**: kod tayyor, lekin relay server hali joylashtirilmagan
(domen yo'qligi uchun). Ertaga domen olganingizda `altb-relay/DEPLOY.md`
ga qarang.

---

## 🆕 YANGI: Mahsulot nomi endi "ALTB"

Barcha foydalanuvchi ko'radigan matnlar (sayt, ilova, admin panel, email)
endi "jprq" o'rniga **"ALTB"** deb ko'rinadi. Ilova ikonkasi ham yangilandi
— endi standart Electron belgisi emas, qora fonda yashil chaqmoq belgisi.

### Qayta build qilish kerak

Ikonka va nom o'zgargani uchun `.exe` faylni **qayta yasashingiz** kerak:

```bash
cd desktop-app-electron
npm install
npm run dist:win
```

Bu safar `dist\ALTB-Setup.exe` nomli fayl chiqadi (probelsiz, versiyasiz —
tozaroq nom, GitHub'ga yuklaganda qayta nomlash shart emas).

### GitHub Release'ni yangilang

1. Eski release'dagi eski `.exe` faylni o'chiring (yoki yangi release
   yarating, masalan `v1.0.1`)
2. Yangi `ALTB-Setup.exe` faylni yuklang — **nomini o'zgartirmang**, u
   allaqachon to'g'ri nom bilan chiqadi
3. Nashr qiling

`landing-page/index.html` allaqachon shu nomga ulangan:
```
https://github.com/turdimurodovbehruz2012-code/jprq2/releases/latest/download/ALTB-Setup.exe
```

### Backend'da bitta qo'lda o'zgartirish kerak

Sizning kompyuteringizda ishlab turgan `backend-auth`dagi `settings.py`
faylida (Django loyihangizda, avval qo'lda qo'shgan qismda) shu qatorni:

```python
DEFAULT_FROM_EMAIL = f"jprq <{os.environ.get('EMAIL_HOST_USER')}>"
```

shunga almashtiring:

```python
DEFAULT_FROM_EMAIL = f"ALTB <{os.environ.get('EMAIL_HOST_USER')}>"
```

Bu — Gmail orqali kelgan tasdiqlash kodida "kimdan kelgani" ko'rsatiladigan
ism, hozircha "jprq" deb ko'rinyapti.

---

## 🆕 YANGI: Pro/Team litsenziya tizimi (to'lovsiz, qo'lda)

Click/Payme merchant hisobi hali yo'qligi uchun, hozircha **qo'lda**
litsenziya berish tizimi qurdik. Foydalanuvchi sizga to'g'ridan-to'g'ri
kartaga pul o'tkazadi, siz esa admin paneldan bir necha soniyada kalit
yaratib, unga yuborasiz.

### Nima qo'shildi

**Backend** (`backend-auth/accounts/`):
- `License` modeli — kalit, email, plan (pro/team), muddat (30 kun), qurilma bog'lash
- 3 ta yangi endpoint:
  - `POST /api/license/generate/` — admin uchun, kalit yaratadi
  - `POST /api/license/activate/` — foydalanuvchi ilovada kalitni faollashtiradi
  - `POST /api/license/status/` — kalit hali amaldami, tekshiradi

**Desktop ilova** (`desktop-app-electron/`):
- Settings bo'limida litsenziya kaliti kiritish maydoni
- **Tunnel limiti avtomatik majburlanadi**: Free=1, Pro=4, Team=cheksiz
- **Parol bilan himoyalangan tunnel** (Pro xususiyati) — "New Tunnel" oynasida
  toggle, HTTP Basic Auth orqali ishlaydi
- **So'rovlar tarixini CSV eksport qilish** (Pro xususiyati) — Requests
  bo'limida "Export" tugmasi

**Admin panel** (`admin-panel/`):
- Users jadvalida har bir foydalanuvchi qatorida yangi 🔒 tugma —
  bosilganda "Generate license key" oynasi ochiladi, plan tanlab
  ("Pro" yoki "Team"), to'lov eslatmasini yozib (masalan "Humo ***1234"),
  kalit yaratasiz — ekranda chiqadi, shuni foydalanuvchiga yuborasiz

### O'rnatish qadamlari

1. `backend-auth/accounts/models.py`, `views.py`, `urls.py` fayllaringiz
   sizning ishlab turgan Django loyihangizga (avval `startapp accounts`
   qilgan joyingizga) **ustidan yozib** ko'chiring

2. Migratsiya qiling:
   ```bash
   python manage.py makemigrations accounts
   python manage.py migrate
   ```

3. **MUHIM XAVFSIZLIK ESLATMASI**: `generate_license` endpointi
   hozircha **himoyalanmagan** — har kim uni chaqirsa kalit yaratib
   beradi! Bu hozircha faqat sinov uchun shunday. Buni haqiqiy odamlar
   ishlata boshlashidan oldin, albatta `views.py`dagi `generate_license`
   funksiyasiga staff-tekshiruv qo'shing (kodda `# TODO` deb belgilab
   qo'yilgan joy bor) — aks holda istalgan odam o'ziga bepul Pro
   litsenziya yarata oladi.

4. Electron ilovani qayta build qiling:
   ```bash
   cd desktop-app-electron
   npm install
   npm run dist:win
   ```

### Qanday ishlaydi (butun oqim)

1. Foydalanuvchi sizga kartaga pul o'tkazadi (Telegram/WhatsApp orqali kelishasiz)
2. Siz admin panelda uning email'i yonidagi 🔒 tugmani bosasiz
3. Plan tanlaysiz (Pro/Team), "Generate key" bosasiz
4. Ekranda chiqqan kalitni (masalan `ALTB-7K2M-9XPQ-3RTL`) nusxalab, foydalanuvchiga yuborasiz
5. Foydalanuvchi ilovada Settings → License key'ga shu kalitni kiritib "Activate" bosadi
6. Shu zahoti uning tunnel limiti 4 taga ko'tariladi, parol-himoya va eksport ochiladi

### Keyingi qadam (kelajakda)

YaTT/merchant hisob ochilgach, `generate_license`ni qo'lda chaqirish
o'rniga, Payme/Click'ning "to'lov muvaffaqiyatli" webhook'i avtomatik
chaqiradigan qilib almashtirish mumkin — bu strukturaning o'zi shunga
tayyor, faqat webhook endpoint qo'shiladi.

---

## ✅ Nima allaqachon ISHLAYDI (siz sinab ko'rdingiz)

- `backend-auth` — Gmail'ingizga haqiqiy tasdiqlash kodi keladi, kod tekshiriladi
- Kod to'g'ri bo'lsa, sessiya ochiladi va foydalanuvchi avtomatik yaratiladi

---

## 🆕 Bu safar YANGI qo'shilgan — HAQIQIY desktop ilova

`desktop-app-electron/` — bu endi shunchaki HTML ko'rinish emas. Bu ishlaydigan
Electron ilovasi:

- "New tunnel" bosilganda **chinakam `cloudflared` jarayonini** ishga tushiradi
- Kompyuteringizda `cloudflared` bo'lmasa, **avtomatik yuklab oladi** (GitHub'dan)
- Sizga **real, ishlaydigan URL** beradi (masalan `https://mumbling-tiger-42.trycloudflare.com`)
- Bu URL'ni istalgan odam brauzerda ochsa, sizning `localhost:3003` (yoki qaysi
  port bo'lsa) portingizga ulanadi — xuddi siz avval `cloudflared.exe` ni
  qo'lda ishga tushirganingizdek, lekin endi tugma orqali

### Ishga tushirish (sinov uchun, hoziroq)

```bash
cd desktop-app-electron
npm install
npm start
```

Bu buyruqlar **Node.js** talab qiladi. Agar kompyuteringizda yo'q bo'lsa:
https://nodejs.org dan yuklab o'rnating (LTS versiyasini tanlang).

`npm install` bir necha daqiqa vaqt olishi mumkin (Electron o'zi ~150MB).
Tugagach, `npm start` bilan ilovani oching va "New tunnel" tugmasini sinang.

### Haqiqiy .exe fayl yasash (odamlar yuklab olishi uchun)

```bash
npm run dist:win
```

Bu `dist/` papkasida `jprq Setup 1.0.0.exe` faylini yaratadi — aynan shu
faylni odamlar "Download" tugmasidan bosib yuklab olishlari kerak.

**Bu faylni qayerga qo'yish kerak?** Eng oson yo'l — **GitHub Releases**:

1. `jprq2` repositoriyangizga kiring (github.com/turdimurodovbehruz2012-code/jprq2)
2. "Releases" bo'limiga o'ting → "Create a new release"
3. `dist/jprq Setup 1.0.0.exe` faylini shu yerga yuklang
4. Nashr qiling

Shundan keyin `landing-page/index.html`dagi Download tugmasi (allaqachon
shu manzilga ulangan) haqiqiy faylni beradi:
```
https://github.com/turdimurodovbehruz2012-code/jprq2/releases/latest/download/jprq-Setup.exe
```

Agar fayl nomini boshqacha qo'ysangiz, `landing-page/index.html` ichidagi
`OS_DATA` obyektidagi `url` qiymatlarini shunga mos yangilang.

---

## Hali TUGAMAGAN ishlar (ochiq aytaman, halollik uchun)

1. **Custom subdomain** (masalan `behruzdd.jprq.dev`) — hozircha faqat
   tasodifiy `trycloudflare.com` domenlari ishlaydi. O'zingiz xohlagan
   nomni berish uchun sizga **haqiqiy domen** (masalan `jprq.dev`ni sotib
   olish) va Cloudflare'da "Named Tunnel" sozlash kerak. Bu — alohida,
   qo'shimcha sozlash bosqichi. Xohlasangiz, keyingi safar shuni ham
   to'liq yozib beraman.

2. **Requests bo'limi** (jonli so'rovlar oqimi) — hozircha bo'sh, chunki
   cloudflared Quick Tunnel so'rovlarni avtomatik log qilmaydi. Buni
   yoqish uchun mahalliy proxy qatlami kerak bo'ladi.

3. **Admin panel** hali `backend-auth`ning haqiqiy email-kod tizimiga
   ulanmagan — u hali alohida, demo login ekrani bilan ishlaydi.

4. **Auto-update** (`electron-updater`) — ilova o'zini avtomatik
   yangilashni hali bilmaydi.

---

## 🆕 YANGI: Jonli so'rovlar (Requests) va ALLOWED_HOSTS avtomatik hal qilindi

Ilova endi **mahalliy proxy** orqali ishlaydi:

```
Internet → cloudflared → jprq proxy → sizning localhost:PORT
```

Bu ikkita narsani beradi:
1. **Requests bo'limi endi jonli ishlaydi** — har bir GET/POST so'rov real vaqtda ko'rinadi
2. **`ALLOWED_HOSTS`ni endi umuman o'zgartirish shart emas** — proxy tashqi
   so'rovning "Host" sarlavhasini avtomatik `127.0.0.1:PORT` ga almashtiradi,
   shuning uchun Django (yoki boshqa framework) buni oddiy mahalliy so'rov
   deb qabul qiladi

### Muhim: qayta o'rnatish kerak

Bu yangilanish yangi kutubxona (`http-proxy`) qo'shdi. Shuning uchun
`desktop-app-electron` papkasini yangilaganingizdan keyin:

```bash
cd desktop-app-electron
npm install
```

buyrug'ini **qayta** ishga tushiring (bu safar `electron` allaqachon
o'rnatilgan bo'lsa, faqat yangi kichik kutubxonani qo'shadi — antivirus
muammosi endi chiqmasligi kerak, chunki `http-proxy` juda kichik va
sof JavaScript, binary fayl emas).

---

## ⚠️ Agar baribir DisallowedHost xatosi chiqsa (zaxira yechim)

Yuqoridagi proxy avtomatik hal qiladi, lekin agar biror sababdan xato
chiqsa, `settings.py`dagi `ALLOWED_HOSTS` qatorini shu bilan almashtiring:

```python
ALLOWED_HOSTS = ['*'] if DEBUG else ['127.0.0.1', 'localhost']
```

Bu tuzatishni **har bir yangi Django loyihangizda bir marta** qiling —
shunda tunnel domeni har safar o'zgarsa ham, qayta sozlash kerak bo'lmaydi.

---

## 🌐 O'z domeningizni ulash (custom domain)

Standart holatda tunnel manzili tasodifiy va uzun bo'ladi. O'zingiz
xohlagan doimiy manzil (masalan `behruzdd.jprq.dev`) olish uchun
`desktop-app-electron/CUSTOM_DOMAIN_SETUP.md` faylini o'qing.

---

## Nima qilishni tavsiya qilaman (keyingi safar uchun)

Uyga qaytganingizda, birinchi navbatda shuni sinab ko'ring:

```bash
cd desktop-app-electron
npm install
npm start
```

Agar bu ishlasa (ilova ochiladi, "New tunnel" bosib real URL olsangiz) —
bu katta yutuq, chunki bu **haqiqiy, ishlaydigan mahsulot** degani.

Keyin menga qaytib, natijani ayting — xato chiqsa, birga tuzatamiz. Ishlasa,
custom domain sozlashga yoki .exe yasab GitHub'ga yuklashga o'tamiz.
