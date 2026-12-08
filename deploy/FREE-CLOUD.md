# ALTB — bepul bulutga joylashtirish (0 so'm, karta kerak emas)

Bu hujjat ALTB'ni **shaxsiy kompyuterdan** bulutga ko'chirish rejasi.
Kompyuter o'chiq bo'lsa ham panel, baza va domen ishlaydi.

```
Foydalanuvchi brauzeri
        │  https://nom.altb.dev
        ▼
Cloudflare (DNS + SSL + wildcard Worker)      ← bepul
        │
        ▼
Render: altb-relay  (WebSocket, Node)         ← bepul, 750 soat/oy
        │  wss:// (faqat tunnel ochiq turganda)
        ▼
ALTB desktop ilovasi (sizning kompyuteringiz)
        │
        ▼
localhost:5173 (sizning saytingiz)
```

Backend alohida ishlaydi:

```
https://api.altb.dev  ->  Render: altb-backend (Django)  ->  Neon Postgres
```

## 0. Kerakli bepul akkauntlar

| Xizmat | Nima uchun | Karta |
|---|---|---|
| GitHub Student Pack | 1 yilga bepul `.me` / `.dev` domen | yo'q |
| Cloudflare | DNS, SSL, wildcard Worker | yo'q |
| Render | backend + relay | yo'q |
| Neon | Postgres baza (muddatsiz) | yo'q |

> Render'ning o'z Postgres'i 30 kundan keyin o'chadi — shuning uchun Neon.

## 1. Domen

Student Pack tasdiqlangach:

- **Namecheap** → `altb.me` (1 yil bepul, keyin $4.88/yil), yoki
- **Name.com** → `altb.dev` (1 yil bepul, keyin ~$12/yil)

`.dev` HSTS zonasi — faqat HTTPS ishlaydi, Cloudflare buni avtomatik beradi.

## 2. Cloudflare zonasи

1. Cloudflare → **Add a site** → `altb.dev` → **Free**.
2. Registrar'da (Namecheap/Name.com) NS'ni Cloudflare bergan 2 nomga o'zgartirish.
3. Zone **Active** bo'lgach DNS:

| Type | Name | Value | Proxy |
|---|---|---|---|
| A | `@` | `192.0.2.1` | Proxied |
| A | `*` | `192.0.2.1` | Proxied |
| CNAME | `api` | `altb-backend.onrender.com` | Proxied |
| CNAME | `relay` | `altb-relay.onrender.com` | Proxied |

`192.0.2.1` — ataylab "bo'sh" IP: bu yozuvlar faqat Worker route'ini yoqish uchun.
Haqiqiy trafik Worker orqali relay'ga ketadi.

## 3. Neon (baza)

Neon → New Project → Postgres 17 → **Connect** → connection string nusxalash:

```
postgresql://user:pass@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require
```

## 4. Render — backend (Django)

New → **Web Service** → GitHub repo `altb`:

| Sozlama | Qiymat |
|---|---|
| Root Directory | `backend-auth` |
| Runtime | Python |
| Build Command | `bash build.sh` |
| Start Command | `gunicorn jprqbackend.wsgi:application --bind 0.0.0.0:$PORT` |
| Health Check Path | `/api/health/` |
| Plan | Free |

Env vars:

```
DATABASE_URL      = <Neon connection string>
SECRET_KEY        = <uzun tasodifiy>
ADMIN_API_KEY     = <uzun tasodifiy>
RELAY_API_KEY     = <uzun tasodifiy>
ADMIN_PASSWORD    = salom12@
GOOGLE_CLIENT_ID  = 778279795173-2tlppnri359nfojs7tcdh7no7fqg9270.apps.googleusercontent.com
ALTB_PUBLIC_DOMAIN  = altb.dev
ALTB_PUBLIC_DOMAINS = altb.dev
EXTRA_ALLOWED_HOSTS = api.altb.dev
CORS_ORIGINS = https://altb-project.vercel.app,https://jprq-frontend.vercel.app
ALTB_DEMO_CODE = true
DB_SSL_REQUIRE = true
```

Keyin Render → Settings → **Custom Domain** → `api.altb.dev`.

## 5. Render — relay (Node)

New → **Web Service** → bir xil repo:

| Sozlama | Qiymat |
|---|---|
| Root Directory | `altb-relay` |
| Runtime | Node |
| Build Command | `npm install` |
| Start Command | `npm start` |
| Health Check Path | `/_health` |
| Plan | Free |

Env vars:

```
PUBLIC_DOMAIN  = altb.dev
PUBLIC_DOMAINS = altb.dev
BACKEND_API    = https://api.altb.dev/api
RELAY_API_KEY  = <backend bilan bir xil>
ABUSE_URL      = https://altb-project.vercel.app/abuse.html
```

Keyin **Custom Domain** → `relay.altb.dev`.

> Render bepul xizmati 15 daqiqa trafiksiz uxlaydi. Ilova tunnel ochiq
> turganda har 25 soniyada ping yuboradi (main.js), shuning uchun tunnel
> ishlayotganda relay uxlamaydi. Tunnel yo'q bo'lsa uxlaydi — bu normal va
> 750 soat/oy limitini tejaydi.

## 6. Cloudflare Worker (wildcard)

```bash
cd deploy/cloudflare-worker
npx wrangler login
npx wrangler deploy
```

`wrangler.toml` dagi `RELAY_HOST` / `BACKEND_HOST` ni Render bergan
haqiqiy hostlar bilan almashtirish kerak.

## 7. Ilova sozlamalari

`site-config.json` (GitHub raw orqali ilova o'qiydi):

```json
{ "api_base": "https://api.altb.dev/api", "relay_url": "wss://relay.altb.dev/connect" }
```

Desktop ilova:

- `RELAY_URL` → `wss://relay.altb.dev/connect`
- `DEFAULT_API_BASE` → `https://api.altb.dev/api`
- versiya `1.0.5`, yangi release + sayt havolalari

## 8. Tekshirish ro'yxati

```bash
curl https://api.altb.dev/api/health/
curl https://relay.altb.dev/_health
curl -I https://altb.dev                     # 302 -> landing
curl -I https://nom.altb.dev                 # 404 "No active tunnel..." (tunnel yo'q)
```

Keyin ilovada tunnel ochib `https://nom.altb.dev` ni brauzerda ochish.

## 9. Ma'lum cheklovlar

- Free Render ~1 daqiqada uyg'onadi; birinchi API so'rovi sekin bo'ladi.
- Cloudflare bepul reja WebSocket'ni 100 s bo'sh turganda uzadi — 25 s ping buni yopadi.
- 750 soat/oy: relay faqat tunnel ochiq turganda ishlaydi, backend esa so'rov bo'lganda.
- Render free xizmatni istalgan payt qayta ishga tushirishi mumkin — ilova avtomatik qayta ulanadi.
