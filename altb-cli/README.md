# ALTB CLI

Terminal orqali ALTB tunnel ochish.

## O'rnatish (lokal)

```bash
cd altb-cli
npm install
node bin/altb.js --help
```

Global o'rnatish:

```bash
cd altb-cli
npm install
npm install -g .
```

Shundan keyin istalgan joydan:

```bash
altb --help
```

## Tez start: ALTB manzil (`*.altb.bbroot.com`)

Bu rejim desktop ilovadagi ALTB relay?dan foydalanadi: siz tanlagan nom `https://myapp.altb.bbroot.com` ko?rinishida bo?ladi.

### 1) Login tokenni saqlash (bir marta)

Desktop ALTB ilovasida: **Settings -> CLI login token -> Copy CLI token**.

Keyin terminalda:

```bash
altb login-token
```

Tokenni yopishtiring (token chatga/ekranga tarqatilmasin).

Xavfsizroq variant (token shell tarixiga yozilmasligi uchun stdin):

```bash
altb login-token -
```

Holatni tekshirish (token maskalanadi):

```bash
altb status
```

### 2) Tunnel ochish

1-cmd (loyiha):

```bash
python manage.py runserver 8000
```

2-cmd (tunnel):

```bash
altb https 8000
```

CLI so?raydi:

```text
Nom yozing (masalan: myapp). URL: https://<nom>.altb.bbroot.com
Nom: myapp
Tekshirilmoqda...
Tayyor!
Public URL: https://myapp.altb.bbroot.com
```

Nom band bo?lsa, CLI xabar beradi va yangi nom so?raydi.

Nomni oldindan berish:

```bash
altb https 8000 --name=myapp
```

To?xtatish: `Ctrl+C`.

## Boshqa rejimlar

### Tasodifiy trycloudflare URL (login shart emas)

```bash
altb http 3000
```

### O'z domeningiz bilan (Cloudflare tunnel)

```bash
altb login
altb http 8000 --domain=api.mysite.dev
```

## Muhim eslatmalar

- `altb https` ALTB hisob tokenini talab qiladi (`altb login-token` yoki `ALTB_TOKEN` env).
- Token lokal saqlanadi: `~/.altb-cli/config.json`.
- Birinchi ishga tushirishda `cloudflared` avtomatik yuklab olinadi (bir martalik).
- `Requests` inspector va parol himoyasi hozircha desktop ilovada to?liqroq.

## Test

```bash
npm test
```
