# Cloudflare-ni `altb.bbroot.com` oldiga qo'yish (bepul, to'g'ri usul)

## Nima uchun bu eng kuchli qadam
Cloudflare cheti (edge) sizning domeningizga kelgan trafikni o'ziga oladi:
DDoS, bots, ko'p so'rov, soxta manzillardan kelgan hujum shu yerda to'xtaydi;
as-server (Render) IP-i yashirinadi; admin panelga qo'shimcha Google-login
(Cloudflare Access) qo'yish mumkin. Lekin **hech bir tizim 100% xavfsiz emas** —
bular xavfni keskin kamaytiradi, yo'q qilmaydi.

## Muhim: qaysi zona?
Tunnellar `nom.altb.bbroot.com` manzilida ishlaydi. Cloudflarening **bepul**
Universal SSL faqat `bbroot.com` va `*.bbroot.com` ni qoplaydi —
`*.altb.bbroot.com` (ikki daraja chuqur) **qoplanmaydi**.

Shuning uchun bepul va to'g'ri yo'l — **`altb.bbroot.com` ni alohida zona
(delegated subzone) sifatida Cloudflare'ga qo'shish**:

- `bbroot.com` zoningiz DNSHE'da qoladi (pochta va boshqa yozuvlar buzilmaydi).
- DNSHE'da `altb.bbroot.com` uchun NS yozuvlari Cloudflare'nikiga o'zgartiriladi.
- Cloudflare'da `altb.bbroot.com` zonasi yaratiladi; uning bepul sertifikati
  `altb.bbroot.com` **va** `*.altb.bbroot.com` ni qoplaydi.

❌ Noto'g'ri: butun `bbroot.com` ni Cloudflare'ga o'tkazib, `*.altb.bbroot.com`
uchun sertifikat kutish — buning uchun pullik *Advanced Certificate Manager* kerak.

## 1-bosqich — Cloudflare tarafi
1. https://dash.cloudflare.com → **Add a site** → `altb.bbroot.com` → **Free** plan.
2. DNS yozuvlarini skanerlasin; keyin ularni quyidagicha o'rnating:

   | Tipo | Name | Target | Proxy |
   |---|---|---|---|
   | CNAME | `@` (altb.bbroot.com) | `altb-relay.onrender.com` | **Proxied** 🟠 |
   | CNAME | `*` | `altb-relay.onrender.com` | **Proxied** 🟠 |

   Render'da `*.altb.bbroot.com` custom domain allaqachon `render.yaml` da bor.
3. Cloudflare sizga 2 ta nameserver beradi (masalan `xxx.ns.cloudflare.com`).
   Ularni ko'chirib oling.

## 2-bosqich — DNSHE tarafi (siz qilasiz)
DNSHE'da `altb.bbroot.com` uchun mavjud CNAME yozuvlarini **o'chiring** va o'rniga:

| Type | Name | Value |
|---|---|---|
| NS | `altb` | `<cloudflare-ns-1>` |
| NS | `altb` | `<cloudflare-ns-2>` |

⚠️ CNAME va NS bir vaqtda turmasin. DNSSEC yoqilgan bo'lsa, DS yozuvini ham
moslashtirish kerak (DNSHE'da odatda yo'q). Tarqalish 1–24 soat olishi mumkin.

## 3-bosqich — Cloudflare sozlamalari (Free)
| Bo'lim | Sozlama |
|---|---|
| SSL/TLS → Overview | **Full** (Flexible emas! ); keyin `Full (strict)` ni sinab ko'ring |
| SSL/TLS → Edge certificates | Universal SSL yoqilgan bo'lishi shart |
| Always Use HTTPS | On |
| HSTS | **Boshida OFF yoki max-age=86400 (sinov). 1 haftadan keyin `31536000`. Avval HTTPS ishlayotganini tekshiring.** |
| WAF → Managed rules | Free managed ruleset + **Bot Fight Mode: On** |
| Security Level | Medium ("Under Attack" ni faqat hujum vaqtida yoqing — WS buziladi) |
| Caching → Page Rules | `*.altb.bbroot.com/*` → **Cache Level: Bypass** |
| Rate limiting | Ehtiyotkorlik bilan: `/connect` va tunnel yo'llariga challenge qo'ymang, aks holda ilova ulanmaydi |

### Admin panelni himoyalash (eng foydali qism)
Cloudflare **Zero Trust → Access → Applications** (bepul, 50 foydalanuvchigacha):
- Application: `altb.bbroot.com/api/admin/*` (agar `api.altb.bbroot.com` qo'shsangiz, uni ham)
- Access policy: faqat sizning Google emailingiz + `Accept`.
- `/connect` yoki `/*.altb.bbroot.com/*` uchun Access **qo'ymang** — foydalanuvchilar kirish sahifasiga tushib qoladi.

## 4-bosqich — Originni yashirish (muhim!)
Hozir `https://altb-relay.onrender.com` to'g'ridan-to'g'ri ochiq. Cloudflare
oldiga o'tgandan keyin ham hujumchi origin manziliga to'g'ridan-to'g'ri kirib,
`CF-Connecting-IP` sarlavhasini soxtalashtirishi mumkin (backendning
`netutil.py` aynan shu sarlavhaga ishonadi).

Buning oldini olish uchun **ikki xil usul** bor:
1. **Tavsiya:** Cloudflare Transform Rule bilan `*.altb.bbroot.com` ga kelgan
   so'rovlarga maxfiy `X-Altb-Origin: <random-64-belgili>` sarlavhasini qo'shish
   va relay/backend tomonida shu sarlavha yo'q yoki noto'g'ri bo'lsa 403 qaytarish.
   Kod tayyor: Render'da **backend va relay** uchun bir xil `ORIGIN_SECRET` qo'yasiz.
   E'tibor: ilova `wss://altb-relay.onrender.com/connect` ga to'g'ridan-to'g'ri
   ulanadi (Cloudflare'dan o'tmaydi), shuning uchun kodda `/connect`, `/_health`
   va `/_domain-check` origin-tekshiruvdan ozod qilingan — ular ishlayveradi.
2. Cloudflare Tunnel (`cloudflared`) — origin umuman tashqi tarmoqqa chiqmaydi,
   lekin Render'da connector ishlatish murakkabroq.

## 5-bosqich — Tekshirish
```powershell
curl -I https://altb.bbroot.com/_health
curl -I https://nom.altb.bbroot.com/__altb/abuse
```
Javobda `server: cloudflare`, `cf-ray`, `cf-cache-status: DYNAMIC` bo'lishi kerak.
So'ng ilovada **New tunnel** ochib ulanishni tekshiring. Ilova hozir
`wss://altb-relay.onrender.com/connect` ga ulanadi (tunnel sahiflari esa
`*.altb.bbroot.com` orqali ochiladi). Ilova har 25 s da ping yuboradi —
Cloudflare bo'sh WS'ni ~100 s da uzadi, shuning uchun uzilish bo'lmasligi kerak.

## Eslatma
- `altb-project.vercel.app` ni Cloudflare oldiga qo'yib bo'lmaydi — u Vercel
  boshqaradigan domen; u uchun xavfsizlik header'lari `vercel.json` da qo'yilgan.
- Pochta spoofing'ining oldini olish uchun zona ko'chirilgach (Cloudflare DNS yoki DNSHE):
  `altb.bbroot.com TXT "v=spf1 -all"` va
  `_dmarc.altb.bbroot.com TXT "v=DMARC1; p=reject; adkim=s; aspf=s"`.
