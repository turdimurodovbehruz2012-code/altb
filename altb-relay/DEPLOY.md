# ALTB Relay — markazlashtirilgan *.altb.dev tizimi

Bu — ngrok/jprq.io qanday ishlaganining aynan o'zi. Siz domenni sotib
olganingizdan keyin, quyidagi qadamlarni bajarsangiz, **har bir
foydalanuvchi hech qanday sozlashsiz** `nom.altb.dev` (yoki tanlagan
domeningiz) manzilini olishi mumkin bo'ladi.

## Qanday ishlaydi

```
Internet → Cloudflare (*.altb.dev wildcard) → SIZNING relay serveringiz
                                                        ↕ WebSocket
                                              Har bir foydalanuvchi ilovasi
```

Relay server — bu doim ishlab turadigan (24/7) kichik Node.js dasturi.
Har bir ALTB ilova unga WebSocket orqali ulanadi, o'zining nomini
so'raydi, va shu nomga kelgan barcha so'rovlarni qabul qiladi.

## 1-qadam: Relay serverni joylashtirish (Render.com, bepul)

1. https://render.com da bepul hisob oching (GitHub bilan kirsangiz tez)
2. Bu `altb-relay/` papkasini **alohida GitHub repositoriyaga** yuklang
   (yoki asosiy `jprq2` repo ichida subfolder sifatida qoldirib, Render'da
   "Root Directory" ni `altb-relay` qilib ko'rsatsangiz ham bo'ladi)
3. Render'da "New +" → "Web Service"
4. Repository'ni tanlang
5. Sozlamalar:
   - **Root Directory**: `altb-relay`
   - **Build Command**: `npm install`
   - **Start Command**: `npm start`
   - **Instance Type**: Free
6. "Create Web Service" bosing

Bir necha daqiqadan keyin sizga manzil beriladi, masalan:
```
https://altb-relay.onrender.com
```

## 2-qadam: Domenni Cloudflare'ga ulash

1. Domeningizni (masalan `altb.dev`) sotib olgan joyingizdan (aHost va h.k.)
   Cloudflare'ga nameserver'larni almashtiring (avvalgi
   `CUSTOM_DOMAIN_SETUP.md` faylida bosqichma-bosqich yozilgan)
2. Cloudflare DNS bo'limida **wildcard CNAME** yozuvi qo'shing:
   - Type: `CNAME`
   - Name: `*`
   - Target: `altb-relay.onrender.com` (Render bergan manzil)
   - Proxy status: **Proxied** (turuncha bulut yoqilgan bo'lsin)

Endi `*.altb.dev`ga kelgan har qanday so'rov Render'dagi relay
serveringizga boradi.

## 3-qadam: Ilovada relay manzilini yangilash

`desktop-app-electron/main.js` faylida:

```javascript
const RELAY_URL = store.get("relayUrl", "ws://localhost:4000/connect");
const RELAY_PUBLIC_DOMAIN = store.get("relayDomain", "jprq.run");
```

Bu qatorlarni **production** manzilingizga moslang:

```javascript
const RELAY_URL = store.get("relayUrl", "wss://altb-relay.onrender.com/connect");
const RELAY_PUBLIC_DOMAIN = store.get("relayDomain", "jprq.run");
```

(Diqqat: `ws://` emas, `wss://` — chunki Render HTTPS orqali ishlaydi)

Yoki ilovani qayta build qilmasdan, ilova ichida **Settings → ALTB relay
server** bo'limidan ham o'zgartirish mumkin — bu maydon aynan shu maqsad
uchun tayyorlangan.

## 4-qadam: Sinab ko'rish

1. Relay serverni sinash uchun brauzerda oching:
   ```
   https://altb-relay.onrender.com/_health
   ```
   `ok` deb chiqishi kerak.

2. ALTB ilovasida "New tunnel" oynasini oching, port kiriting, **"Use an
   ALTB address"** toggle'ni yoqing, xohlasangiz o'z nomingizni yozing
   (masalan `behruzdd`), "Start tunnel" bosing.

3. Bir necha soniyadan keyin `https://behruzdd.altb.dev` manzili chiqishi
   kerak — buni istalgan qurilmadan ochib ko'rish mumkin.

## Cheklovlar (halol aytib qo'yaman)

- Bu relay **oddiy, streaming bo'lmagan** implementatsiya — katta fayl
  yuklash/yuklab olish yoki uzoq ochiq turadigan ulanishlar (masalan
  Server-Sent Events, WebSocket ichida WebSocket) to'liq ishlamasligi
  mumkin. Oddiy API so'rovlar, webhook'lar, veb-sahifalar uchun to'liq
  yetarli.
- Render'ning **bepul** tarifi — foydalanilmasa "uxlab qoladi", birinchi
  so'rovda 30 soniyagacha kutish kerak bo'lishi mumkin. Agar bu muammo
  bo'lsa, kelajakda pullik tarifga ($7/oy atrofida) o'tish kerak bo'ladi.
- Litsenziya (Pro/Team) bilan bog'lab, **doimiy nom** (reserved subdomain)
  berish hali qo'shilmagan — bu keyingi qadam bo'lishi mumkin.
