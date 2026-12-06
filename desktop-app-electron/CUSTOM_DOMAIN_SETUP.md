# jprq — O'z domeningizni ulash (Custom Domain)

## Bu nima uchun kerak

Standart holatda (domen kiritmasangiz) jprq sizga bepul, lekin tasodifiy
manzil beradi: `https://margin-devon-stephanie-approximately.trycloudflare.com`
kabi. Bu **ishlaydi**, lekin chiroyli emas va har safar tunnel qayta
ochilganda nom o'zgaradi.

O'zingiz xohlagan doimiy manzil (masalan `behruzdd.jprq.dev` yoki
`app.sizningdomeningiz.uz`) olish uchun quyidagilar kerak:

## Talablar (avval bular bo'lishi kerak)

1. **Haqiqiy domen** — buni Namecheap, GoDaddy va shu kabi joylardan sotib
   olishingiz mumkin (yiliga ~$10-15), yoki agar allaqachon domeningiz
   bo'lsa, o'shani ishlatsangiz bo'ladi.

2. **Cloudflare hisobi** (bepul) — https://dash.cloudflare.com/sign-up

3. **Domeningizni Cloudflare'ga qo'shish:**
   - Cloudflare dashboard'da "Add a site" bosing
   - Domeningizni kiriting
   - Cloudflare sizga 2 ta nameserver manzil beradi (masalan
     `alice.ns.cloudflare.com`)
   - Domeningizni sotib olgan joyingizga (Namecheap va h.k.) kirib,
     nameserver'larni shularga almashtiring
   - Bu o'zgarish kuchga kirishi bir necha soatgacha vaqt olishi mumkin
     (odatda tezroq)

## jprq ilovasida ulash

1. jprq ilovasini oching
2. **Settings** bo'limiga o'ting
3. **"Custom domain"** qatorida **"Connect Cloudflare"** tugmasini bosing
4. Brauzer avtomatik ochiladi — Cloudflare hisobingizga kiring va qaysi
   domenga ruxsat berishni tanlang
5. Ruxsat berilgach, jprq ilovasiga qaytib kelasiz — "Connected" deb
   yozilishi kerak

## Tunnel yaratishda ishlatish

Endi "New tunnel" oynasida **"Custom domain"** maydoniga to'liq domeningizni
yozishingiz mumkin, masalan:

```
behruzdd.jprq.dev
```

(bu yerda `jprq.dev` — sizning Cloudflare'ga ulagan domeningiz, `behruzdd` —
o'zingiz tanlagan subdomen)

Tugmani bosganingizda jprq avtomatik ravishda:
1. Shu nom bilan tunnel yaratadi
2. DNS yozuvini avtomatik qo'shadi (Cloudflare'da qo'lda DNS sozlash shart emas)
3. Tunnelni ishga tushiradi

Birinchi safar bu 5-10 soniya vaqt olishi mumkin (DNS tarqalishi tufayli),
keyingi safarlarda tezroq bo'ladi.

## Muammolar chiqsa

- **"Not connected to Cloudflare yet"** — Settings'da "Connect Cloudflare"
  bosilmagan yoki brauzerda ruxsat berish tugallanmagan
- **"DNS routing failed"** — domeningiz hali Cloudflare'da to'liq faollashmagan
  bo'lishi mumkin (nameserver o'zgarishi hali kuchga kirmagan) — bir necha
  soat kutib qayta urinib ko'ring
- Domen egaligini Cloudflare dashboard'da "Overview" bo'limida tekshirishingiz
  mumkin — u yerda "Active" deb yozilgan bo'lishi kerak
