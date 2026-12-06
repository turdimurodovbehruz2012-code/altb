# jprq Desktop App — HAQIQIY ilova (Electron)

Bu — avvalgi `desktop-app-ui.html` demo emas. Bu haqiqiy Electron ilovasi:
"New Tunnel" bosilganda **chinakam `cloudflared` jarayonini ishga tushiradi**
va sizga real, internetda ishlaydigan URL beradi (`https://xxxx.trycloudflare.com`).

## Talab qilinadigan narsalar

- **Node.js** (v18 yoki undan yuqori) — https://nodejs.org dan yuklab oling
- Internet aloqasi (birinchi ishga tushirishda `cloudflared` avtomatik yuklab olinadi)

## Ishga tushirish (sinov uchun, o'rnatilmagan holatda)

```bash
cd jprq-electron-app
npm install
npm start
```

Bu Electron oynasini ochadi. "New tunnel" tugmasini bosib, port kiritib
sinab ko'rishingiz mumkin — bu safar **haqiqiy** URL keladi.

### Birinchi marta "New tunnel" bosganingizda

Ilova ruxsat so'raydi ("Allow jprq to access your system"). "Allow access"
bosganingizda, agar kompyuteringizda `cloudflared` hali bo'lmasa, u
avtomatik ravishda GitHub'dan yuklab olinadi (bir necha soniya vaqt oladi,
internet tezligiga bog'liq). Shundan keyin har bir "New tunnel" darhol
ishlaydi.

## Haqiqiy o'rnatiladigan dastur (.exe / .dmg) yasash

Bu qism `landing-page`dagi "Download" tugmasi orqali odamlar yuklab
oladigan haqiqiy fayl (`.exe` Windows uchun, `.dmg` Mac uchun) yaratadi.

```bash
npm install
npm run dist:win     # Windows uchun .exe (faqat Windows'da yoki Wine bilan ishlaydi)
npm run dist:mac     # Mac uchun .dmg (faqat Mac'da ishlaydi)
npm run dist:linux   # Linux uchun .AppImage
```

Natija `dist/` papkasida paydo bo'ladi, masalan:
```
dist/jprq Setup 1.0.0.exe
```

**Muhim:** Windows uchun `.exe` yasash odatda **Windows kompyuterda**
ishlaydi (yoki maxsus sozlangan Wine muhitida Linux/Mac'da). Eng oson yo'l —
shu buyruqni to'g'ridan-to'g'ri o'zingizning Windows kompyuteringizda
ishga tushirish.

## Custom subdomain (masalan `behruzdd.jprq.dev`) haqida

Hozirgi holatda ilova **cloudflared Quick Tunnel** rejimidan foydalanadi —
bu bepul, lekin **tasodifiy** domen beradi (`xxxx-xxxx-xxxx.trycloudflare.com`),
o'zingiz xohlagan nomni (masalan "behruzdd") berolmaysiz.

O'zingiz xohlagan subdomenni (`behruzdd.jprq.dev` kabi) ishlatish uchun:

1. O'zingizga tegishli domen kerak (masalan `jprq.dev`ni sotib olish yoki
   allaqachon egalik qilayotgan domeningizni ishlatish)
2. Cloudflare hisobiga shu domenni ulash
3. `cloudflared tunnel login` orqali "Named Tunnel" yaratish (Quick Tunnel
   emas)

Bu — alohida, biroz murakkabroq sozlash. Xohlasangiz, keyingi safar shu
qismni ham to'liq yozib beraman (`CUSTOM_DOMAIN_SETUP.md` sifatida).

## Ma'lum cheklovlar (hali qilinmagan ishlar)

- **Requests bo'limi** hozircha bo'sh — cloudflared Quick Tunnel har bir
  so'rovni avtomatik log qilmaydi. Buni yoqish uchun tunnelni proxy orqali
  o'tkazish kerak bo'ladi (masalan mahalliy Express/Django proxy qatlami).
- **Auto-update** (`electron-updater`) hali ulanmagan — ilova yangilanishini
  tekshirmaydi. Bu uchun GitHub Releases yoki boshqa update server kerak.
- **Custom subdomain** — yuqorida tushuntirilganidek, alohida sozlash talab qiladi.

## Fayl tuzilishi

```
jprq-electron-app/
├── main.js          ← Electron main process (haqiqiy cloudflared logikasi)
├── preload.js        ← Renderer'ga xavfsiz IPC funksiyalarini ochib beradi
├── renderer/
│   └── index.html    ← Ilova UI'si (avvalgi dizayn, endi haqiqiy IPC bilan)
└── package.json       ← npm va electron-builder sozlamalari
```
