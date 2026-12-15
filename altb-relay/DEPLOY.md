# ALTB Relay — `*.altb.bbroot.com` tizimi

Relay — foydalanuvchi kompyuteridagi ilovaga tashqi dunyodan kirishni
ochadigan kichik Node.js server. Har bir ilova unga WebSocket orqali
ulanadi, nomini so'raydi va shu nomga kelgan so'rovlarni qabul qiladi.

```
Internet → Cloudflare (*.altb.bbroot.com) → relay (Render)
                                                ↕ WebSocket
                                      foydalanuvchi ilovasi
```

Har bir ulanishni **backend tekshiradi**: token haqiqiymi, nom kimga
tegishli, muddati tugamaganmi, egasi bloklanmaganmi. Relay o'zi qaror
qabul qilmaydi.

## Muhit o'zgaruvchilari

| O'zgaruvchi | Ma'nosi |
|---|---|
| `PUBLIC_DOMAIN` | Asosiy domen, portsiz: `altb.bbroot.com` (lokal: `localhost`) |
| `PUBLIC_DOMAINS` | Vergul bilan qo'shimcha domenlar (ixtiyoriy) |
| `BACKEND_API` | Django backend: `https://<backend>.onrender.com/api` |
| `RELAY_API_KEY` | Backend'dagi `RELAY_API_KEY` bilan **aynan bir xil** kalit |
| `ORIGIN_SECRET` | Ixtiyoriy, lekin Cloudflare oldida **tavsiya etiladi**. Cloudflare Transform Rule shu qiymatni `X-Altb-Origin` sarlavhasi sifatida qo'shadi; relay maxfiy noto'g'ri/yo'q bo'lsa so'rovni rad etadi (origin bypass himoyasi). `/_health` ochiq qoladi. |
| `ALLOW_ANON=1` | **Faqat lokal sinov:** backend/kalitsiz ishlash. Productionda yoqmang |
| `MAX_REQ_PER_MIN` | Har tunnel uchun daqiqalik so'rov limiti (standart 600) |
| `PORT` | Standart 4000 |

Kalitlar yo'q bo'lsa relay **fail-closed**: hech kimni kiritmaydi
(`relay_misconfigured`), faqat `ALLOW_ANON=1` bilan ochiladi.

## Render'da joylashtirish

1. Repozitoriyda `render.yaml` bor — Render'da **New → Blueprint** qilib
   repo'ni tanlang. `altb-backend` va `altb-relay` birga yaratiladi.
   `RELAY_API_KEY` ikkala xizmatga bir xil qiymat bilan beriladi.
2. Relay'ga `*.altb.bbroot.com` domenini qo'shing (blueprintda bor).
3. Cloudflare DNS: `*` CNAME → `altb-relay.onrender.com`, **Proxied**.
4. Tekshirish: `https://altb-relay.onrender.com/_health` → `ok`.

⚠️ Render'ning **bepul** tarifi 15 daqiqa trafiksiz uxlaydi — birinchi
ulanish ~1 daqiqa kutishi mumkin, uxlaganda tunnellar uziladi. Doimiy
ishlatish uchun pullik tarif yoki arzon VPS + `Caddyfile` kerak.

## Lokal sinov (domen va internet shart emas)

Brauzerlar `*.localhost`ni o'zi `127.0.0.1` deb biladi.

```powershell
# 1-oyna: backend
cd backend-auth
$env:RELAY_API_KEY="demo-key"; $env:ALTB_PUBLIC_DOMAIN="localhost:4000"
python manage.py migrate; python manage.py runserver

# 2-oyna: relay
cd altb-relay; npm install
$env:BACKEND_API="http://localhost:8000/api"; $env:RELAY_API_KEY="demo-key"
$env:PUBLIC_DOMAIN="localhost"; $env:PORT="4000"; npm start

# 3-oyna: tunnel qilinadigan sayt boshqa portda (masalan 3000)
```

Ilovada: kiring → **New tunnel** → port → **Use an ALTB address** → nom.
So'ng `http://nom.localhost:4000` ni oching.

## Shikoyat sahifasi

Har bir tunnel o'zining shikoyat sahifasini beradi:

```
https://nom.altb.bbroot.com/__altb/abuse
```

- Tunnel o'chiq yoki manzil to'xtatilgan bo'lsa ham ochiladi (relay o'zi beradi).
- Forma to'g'ridan-to'g'ri backend'dagi `/abuse/report/` ga yuboriladi;
  manzil va tashrif buyuruvchi IP'si relay tomonidan qo'shiladi (soxtalashtirib bo'lmaydi).
- Relay har javobga `X-ALTB-Report-Abuse` sarlavhasini qo'shadi.
- 24 soatda 3 xil IP'dan shikoyat kelsa, manzil avtomatik to'xtatiladi;
  admin panelda **Abuse reports** bo'limi bor.
- Sahifa `noindex`, CSP va `X-Frame-Options: DENY` bilan beriladi.

## Cheklovlar (halol)

- Trafik oqim emas, to'liq buferga olinadi (10 MB gacha). Katta fayl,
  SSE va WebSocket-ichi-WebSocket to'liq ishlamaydi.
- Wildcard domen va HTTPS talab qilinadi; `*.vercel.app` bilan bo'lmaydi.
- Kontentni avtomatik skanerlash yo'q — himoya: login majburiyligi,
  tez shikoyat, avtomatik va admin to'xtatishi.
- Bir xil nom ikki oynada ochilmaydi; uzilganda backend'ga release yuboriladi.

## Testlar

```bash
npm install && npm test     # haqiqiy server + haqiqiy ws mijozlari + soxta backend
```
