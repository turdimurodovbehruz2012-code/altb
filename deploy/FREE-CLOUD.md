# ALTB — bepul bulut arxitekturasi (0 so'm, karta kerak emas)

Bu hujjat **amalda ishlab turgan** tizimni tavsiflaydi.
Kompyuter o'chiq bo'lsa ham backend, baza va admin panel ishlaydi.
Tunnel qilingan saytlar esa faqat ALTB ilovasi va kompyuter yoniq turganda ochiladi.

```
Foydalanuvchi brauzeri
        │  https://nom.altb.bbroot.com
        ▼
Render edge (Cloudflare, TLS)                  ← bepul
        │
        ▼
Render: altb-relay (Node + WebSocket)          ← bepul, 750 soat/oy
        │  wss:// (faqat tunnel ochiq turganda)
        ▼
ALTB desktop ilovasi (foydalanuvchi kompyuteri)
        │
        ▼
localhost:5173 (foydalanuvchi sayti)
```

Backend alohida ishlaydi:

```
https://altb-backend.onrender.com  ->  Render: altb-backend (Django)  ->  Neon Postgres
```

## Tayyor manzillar

| Nima | Manzil |
|---|---|
| Backend API | `https://altb-backend.onrender.com/api/` |
| Relay (WebSocket) | `wss://altb-relay.onrender.com/connect` |
| Foydalanuvchi manzillari | `https://nom.altb.bbroot.com` |
| Admin panel | `https://altb-backend.onrender.com/api/admin/` |
| Sayt | `https://altb-project.vercel.app` |
| Domen boshqaruvi | DNSHE — `altb.bbroot.com` (2036-yilgacha) |

Admin panel paroli `/api/admin/login/` orqali kiritiladi. **Parol hech qayerda yozilmaydi** —
faqat Render env `ADMIN_PASSWORD` da saqlanadi (Django hash tavsiya etiladi).

## 1. DNS (DNSHE)

`altb.bbroot.com` uchun quyidagi yozuvlar **majburiy**:

| Type | Name | Value | TTL |
|---|---|---|---|
| CNAME | `*` | `altb-relay.onrender.com` | 600 |
| CNAME | `@` | `altb-relay.onrender.com` | 600 |
| CNAME | `_acme-challenge` | `altb-relay.verify.renderdns.com` | 600 |
| CNAME | `_cf-custom-hostname` | `altb-relay.hostname.renderdns.com` | 600 |

- `_acme-challenge` — wildcard SSL (Let's Encrypt) uchun.
- `_cf-custom-hostname` — Cloudflare for SaaS egalik tekshiruvi uchun (u `altb-relay.hostname.renderdns.com` orqali TXT qiymat qaytaradi).
- Render'da ikkala domen ham: `altb.bbroot.com` va `*.altb.bbroot.com`.

## 2. Render — backend (Django)

| Sozlama | Qiymat |
|---|---|
| Service | `altb-backend` (`srv-dccjtjs9v7es73d2gi30`) |
| Root Directory | `backend-auth` |
| Runtime | Python 3.12 |
| Build Command | `bash build.sh` |
| Start Command | `gunicorn jprqbackend.wsgi:application --bind 0.0.0.0:$PORT` |
| Health Check Path | `/api/health/` |
| Plan / Region | Free / Frankfurt |

Env vars:

```
DATABASE_URL       = <Neon connection string>
SECRET_KEY         = <uzun tasodifiy>
ADMIN_API_KEY      = <uzun tasodifiy>
RELAY_API_KEY      = <uzun tasodifiy kalit — faqat Render env, hujjatga yozmang>
ADMIN_PASSWORD     = <kuchli parol yoki Django pbkdf2 hash — faqat Render env>
ADMIN_SESSION_MAX_AGE = 43200
GOOGLE_CLIENT_ID   = 778279795173-2tlppnri359nfojs7tcdh7no7fqg9270.apps.googleusercontent.com
ALTB_PUBLIC_DOMAIN  = altb.bbroot.com
ALTB_PUBLIC_DOMAINS = altb.bbroot.com
CORS_ORIGINS = https://altb-project.vercel.app,https://jprq-frontend.vercel.app,https://turdimurodovbehruz2012-code.github.io
ALTB_DEMO_CODE = true
ALTB_DEMO_EMAILS = turdimurodovbehruz2012@gmail.com
ADMIN_LOGIN_MAX_FAILS = 5
ADMIN_LOGIN_WINDOW_SECONDS = 900
CLAIM_MAX_PER_HOUR = 120
DB_SSL_REQUIRE = true
```

## 3. Render — relay (Node)

| Sozlama | Qiymat |
|---|---|
| Service | `altb-relay` (`srv-dccjto0ae00c739vsiqg`) |
| Root Directory | `altb-relay` |
| Runtime | Node |
| Build Command | `npm install` |
| Start Command | `npm start` |
| Health Check Path | `/_health` |
| Plan / Region | Free / Frankfurt |
| Custom domains | `altb.bbroot.com`, `*.altb.bbroot.com` |

Env vars:

```
PUBLIC_DOMAIN  = altb.bbroot.com
PUBLIC_DOMAINS = altb.bbroot.com
BACKEND_API    = https://altb-backend.onrender.com/api
RELAY_API_KEY  = <backend bilan bir xil uzun tasodifiy kalit — faqat Render env>
ABUSE_URL      = https://altb-project.vercel.app/abuse.html
```

> `BACKEND_API` sxemasiz (`altb-backend.onrender.com`) berilsa ham relay
> o'zi `https://` va `/api` ni qo'shadi.

## 4. Neon (baza)

- Projekt: `my-first-project`
- Branch: `br-holy-art-b6d4ru56` (production)
- PostgreSQL 18.7, `sslmode=require`
- Bepul: 1 GB, 5 daqiqa trafiksiz "scale to zero"

## 5. Bepul tarif cheklovlari

- Render bepul xizmat **15 daqiqa trafiksiz uxlaydi**; birinchi so'rov ~1 daqiqa.
- Oyda **750 instance-soat** (ikkala xizmat uchun umumiy).
- Ilova WebSocket orqali har 25 soniyada `ping` yuboradi — relay uxlab qolmaydi.
- Tunnel sayt ochiq bo'lishi uchun **ALTB ilovasi va kompyuter yoniq** bo'lishi shart.

## 6. Yangilash / qayta deploy

`main` branch'ga push qilinsa Render avtomatik qayta deploy qiladi
(`autoDeployTrigger: commit`). Qo'lda: Render Dashboard → service → **Manual Deploy**.

## 7. Nosozliklarni tuzatish

| Belgi | Sabab / yechim |
|---|---|
| `404 No active tunnel` | Ilova yopilgan yoki boshqa nom bilan ulangan. Ilovani ochib, tunnelni yoqing. |
| `502` / `504` | Relay uyg'onmoqda yoki lokal server javob bermayapti. 1 daqiqa kutib qayta urinib ko'ring. |
| SSL xatosi | DNS yozuvlari (`_acme-challenge`, `_cf-custom-hostname`) to'g'riligini tekshiring. |
| Ilova eski `jprq.run` ko'rsatadi | v1.0.5+ ni o'rnating; eski sozlama avtomatik tozalanadi. |
| Admin panel 403 | `ADMIN_PASSWORD` env va `X-Admin-Session` tokenini tekshiring. |

## 8. Xavfsizlik

- Sirli kalitlar faqat Render env'da; repo'ga commit qilinmaydi.
- `.env` va `google-config.json` `.gitignore` ichida.
- Admin sessiyasi 12 soat; noto'g'ri parol rad etiladi.
- **Admin login brute-force himoyasi:** bitta IP'dan 15 daqiqada 5 ta noto'g'ri
  urinishdan keyin `429` (env: `ADMIN_LOGIN_MAX_FAILS`, `ADMIN_LOGIN_WINDOW_SECONDS`).
- **Demo kod faqat allowlist'ga:** `ALTB_DEMO_CODE=true` bo'lsa ham kod API
  javobida faqat `ALTB_DEMO_EMAILS` dagi emaillarga qaytadi. Ro'yxat bo'sh
  bo'lsa — hech kimga (fail-closed). SMTP qo'shilgach `ALTB_DEMO_CODE=false`.
- **Email kod:** 6 xonali, 10 daqiqa amal qiladi, 5 xato urinishdan keyin
  kuchdan chiqadi; bir email 1 daqiqada 1 marta, kuniga 10 marta.
- **SMTP yo'q bo'lsa:** email-kod bilan kirish faqat `ALTB_DEMO_EMAILS` ga
  ishlaydi; boshqalarga `403` va "Google bilan kiring" xabari qaytadi.
- **Tunnel claim limiti:** bitta email soatiga 120 marta
  (`CLAIM_MAX_PER_HOUR`).
- **Google kirish:** `access_token` Google'ning o'zida tekshiriladi — `aud`
  (bizning client ID), `email_verified` shart.
- **HSTS:** 1 yil, `includeSubDomains` (preload yo'q).
- **IP aniqlash:** `CF-Connecting-IP`, keyin `X-Forwarded-For` ning oxirgi
  qiymati (birinchisini mijoz soxtalashtirishi mumkin).
- Relay: 10 MB tana limiti, tunnel boshiga daqiqada 600 so'rov.

