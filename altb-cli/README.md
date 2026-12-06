# ALTB CLI

GUI'siz, faqat terminal orqali ishlaydigan ALTB versiyasi. Serverlarda,
CI/CD tizimlarida, yoki shunchaki terminalni yaxshi ko'radigan
dasturchilar uchun.

## O'rnatish

Loyiha ichida sinab ko'rish uchun:

```bash
cd altb-cli
node bin/altb.js --help
```

Kompyuteringizga **butunlay o'rnatib**, istalgan joydan `altb` deb
yozib ishlatish uchun:

```bash
cd altb-cli
npm install -g .
```

Shundan keyin terminalning istalgan joyidan:

```bash
altb --help
```

## Ishlatilishi

### Oddiy tunnel (bepul, tasodifiy manzil)

```bash
altb http 3000
```

Natija:
```
Public URL: https://sunny-fox-42.trycloudflare.com

Press Ctrl+C to stop.
```

### O'z domeningiz bilan (Pro/avvaldan sozlangan bo'lsa)

Avval bir marta:
```bash
altb login
```

Bu brauzeringizni ochib, Cloudflare hisobingizga ulanishni so'raydi
(xuddi desktop ilovadagi "Connect Cloudflare" kabi).

Keyin istalgan safar:
```bash
altb http 8000 --domain=api.mysite.dev
```

### To'xtatish

Terminalda `Ctrl+C` — tunnel darhol yopiladi.

## Bu qanday ishlaydi

CLI — desktop ilova bilan **bir xil texnologiyadan** (cloudflared)
foydalanadi, faqat grafik interfeyssiz. Birinchi ishga tushirishda
`cloudflared` avtomatik yuklab olinadi (~40MB, bir martalik), keyingi
safarlarda darhol ishlaydi.

## Cheklovlar (hozircha)

- **Requests bo'limi yo'q** — CLI orqali kelgan so'rovlarni ko'rish
  imkoni hozircha faqat desktop ilovada bor
- **Parol-himoya yo'q** — bu funksiya ham hozircha faqat desktop
  ilovada
- **ALTB relay (*.altb.dev) hali ulanmagan** — hozircha faqat
  `trycloudflare.com` (bepul) yoki o'z domeningiz ishlaydi

Bular kelajakda CLI'ga ham qo'shilishi mumkin — hozircha bu birinchi,
ishlaydigan versiya.

## npm'ga chiqarish (kelajakda, ixtiyoriy)

Agar buni haqiqiy `npm install -g altb-cli` orqali hammaga ochiq
qilmoqchi bo'lsangiz:

```bash
npm login
cd altb-cli
npm publish
```

(Bu — npmjs.com'da hisob talab qiladi, va "altb-cli" nomi band
emasligini oldindan tekshiring.)
