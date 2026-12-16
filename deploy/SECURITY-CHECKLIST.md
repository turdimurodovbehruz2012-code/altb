# ALTB xavfsizlik checklist (brauzerda qilinadigan ishlar)

> Kod, test va deploy tomonini agent qildi. Quyidagilar faqat sizning hisoblaringizga
> login talab qiladi. Parol/token/secret qiymatlarini hech kimga yubormang.

## Bajarilgan (agent, kod tomoni)
- [x] Kod xavfsizligi: auth/admin/tunnel/license/referral rate-limit, email-code brute-force lock,
      `ORIGIN_SECRET` (orqaga mos, /connect buzilmaydi), abuse limitlari, xavfsizlik headerlari,
      API no-store/nosniff middleware, input length checks, CI testlari.
- [ ] **GitHub Desktop orqali Push origin qiling** (lokalda yangi commitlar bor: `0d66d7e`..`8dc6245`).
      Push qilinmasa Render auto-deploy yangi backend himoyalarini olmaydi.
- [x] Lokal testlar: `python backend-auth/tests/run_all.py` PASS, `altb-relay npm test` 31/31 PASS.
- [x] Jonli tekshiruv: backend `/api/health/` va relay `/_health` -> OK.

## 1) Admin va akkaunt himoyasi
- [ ] Render > `altb-backend` > Environment > `ADMIN_PASSWORD` ni kuchli qiling:
      https://dashboard.render.com
- [ ] Google 2FA: https://myaccount.google.com/security
- [ ] (Tavsiya) chatda oshkor bo'lgan eski GitHub tokenni bekor qiling:
      https://github.com/settings/tokens . Yangi tokenni hech kimga yubormang.

## 2) Cloudflare delegated subzone (eng katta bepul himoya)
Qo'llanma: `deploy/cloudflare/SETUP.md`
- [ ] https://dash.cloudflare.com -> Add a site -> `altb.bbroot.com` -> Free
- [ ] Cloudflare DNS: `A`/`CNAME` `@` -> `altb-relay.onrender.com`, **Proxied ON**
- [ ] Cloudflare DNS: `CNAME` `*` -> `altb-relay.onrender.com`, **Proxied ON**
- [ ] DNSHE https://www.dnshe.com/ da `altb` uchun eski CNAMElarni o'chirib,
      Cloudflare bergan 2 ta NS yozuvni qo'ying:
      `nicolas.ns.cloudflare.com`, `sierra.ns.cloudflare.com`
- [ ] SSL/TLS: Full (ishlasa Full strict), Always Use HTTPS ON, Bot Fight Mode ON
- [ ] Cache rule: `*.altb.bbroot.com/*` -> Cache Bypass
- [ ] MUHIM: `/connect` va `*.altb.bbroot.com/*` ga Access/challenge/captcha QO'YMANG.
      Cloudflare Access faqat `/api/admin/*` uchun (ixtiyoriy).
- [ ] Under Attack rejimini doimiy YOQMANG (WebSocket uziladi).

## 3) Origin-lock (ORIGIN_SECRET)
- [ ] Cloudflare > `altb.bbroot.com` zonasi > Rules > Transform Rules >
      Modify Request Header > har so'rovga `X-Altb-Origin: <uzun-maxfiy-random>` qo'shing.
- [ ] Render > `altb-backend` > Environment: `ORIGIN_SECRET` = o'sha qiymat
- [ ] Render > `altb-relay` > Environment: `ORIGIN_SECRET` = o'sha qiymat
- [ ] Kodda `/connect` (ilovaning o'z ulanishi), `/_health` va `/_domain-check`
      origin-tekshiruvdan ozod qilingan — shuning uchun ilova ishlayveradi.
      Transform Rule faqat `*.altb.bbroot.com` ga ta'sir qiladi; ilova
      `altb-relay.onrender.com/connect` ga to'g'ridan-to'g'ri ulanadi.
- [ ] Tekshiruv: https://altb-backend.onrender.com/api/health/ -> `{"ok":true}`
      va https://altb-relay.onrender.com/_health -> `ok`, keyin ilovada yangi tunnel oching.

## 4) DNS anti-spoofing
Agar 2-qadamda `altb.bbroot.com` Cloudflare'ga delegatsiya qilingan bo'lsa —
bu TXT yozuvlarni **Cloudflare DNS** ichida qo'shing, aks holda DNSHE da.
- [ ] `@` TXT: `v=spf1 -all`
- [ ] `_dmarc` TXT: `v=DMARC1; p=reject; adkim=s; aspf=s`

## 5) GitHub repo himoyasi
- [ ] https://github.com/turdimurodovbehruz2012-code/altb/settings/security_analysis
      (Dependabot alerts, security features, private vulnerability reporting)

## Tekshiruv linklari
- Backend: https://altb-backend.onrender.com/api/health/
- Relay: https://altb-relay.onrender.com/_health
- Sayt: https://altb-project.vercel.app
- Changelog: https://altb-project.vercel.app/changelog.html
- Abuse: https://altb-project.vercel.app/abuse.html
- security.txt: https://altb-project.vercel.app/.well-known/security.txt
- Relizlar: https://github.com/turdimurodovbehruz2012-code/altb/releases/latest
- Repo: https://github.com/turdimurodovbehruz2012-code/altb

