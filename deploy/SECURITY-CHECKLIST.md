# ALTB xavfsizlik checklist

> **Cloudflare ishlatilmaydi.** Himoya to‘liq o‘z kodimizda: qoidalar asosidagi
> lokal WAF + risk-scoring + rate-limit + anomaly detection. Tashqi pullik xizmat yo‘q.
>
> Kod, test va deploy tomonini agent qildi. Quyidagilar faqat sizning hisoblaringizga
> login talab qiladi. Parol/token/secret qiymatlarini hech kimga yubormang.

## Bajarilgan (agent, kod tomoni)
- [x] **Lokal himoya qatlami (Cloudflare'siz):**
  - `backend-auth/accounts/middleware.py` -> `ApiGuardMiddleware`: IP bo‘yicha
    10 daqiqalik oynada so‘rov soni (400), scanner path'lar uchun risk ball (+8),
    60 ballga yetganda 10 daqiqaga blok, `/api/*` ga xavfsizlik headerlari.
  - `altb-relay/server.js`: `ipGuard()` — IP risk-scoring, scanner path'lar,
    flood limiti (400/10min), shikoyat va register limitlari; soxtalashtirilgan
    `CF-Connecting-IP` / `X-Forwarded-For` hisobga olinmaydi (`TRUST_PROXY=1` va
    `TRUST_CLOUDFLARE=1` faqat aniq yoqilganda ishlaydi).
  - `netutil.py`: Cloudflare header'iga ishonmaydi, XFF ning oxirgi (proxy qo‘shgan)
    qiymatini oladi.
- [x] Kod xavfsizligi: auth/admin/tunnel/license/referral/send-code/verify-code/
      google/github rate-limit, email-code 5 urinishdan keyin blok,
      `ORIGIN_SECRET` (ixtiyoriy, orqaga mos; `/connect` buzilmaydi), abuse limitlari,
      input uzunligi cheklovlari, constant-time tekshiruvlar, CI testlari.
- [x] Lokal testlar: `python backend-auth/tests/run_all.py` PASS (barcha fayl),
      `python backend-auth/check_deploy.py` OK, `altb-relay npm test` 34/34 PASS.
- [x] Jonli tekshiruv (oldin): backend `/api/health/` va relay `/_health` -> OK.
- [ ] **GitHub Desktop orqali Push origin qiling** (lokalda yangi commitlar bor).
      Push qilinmasa Render auto-deploy yangi himoyalarni olmaydi.

## 1) Admin va akkaunt himoyasi
- [ ] Render > `altb-backend` > Environment > `ADMIN_PASSWORD` ni kuchli qiling:
      https://dashboard.render.com
- [ ] Google 2FA: https://myaccount.google.com/security
- [ ] (Tavsiya) chatda oshkor bo‘lgan eski GitHub tokenni bekor qiling:
      https://github.com/settings/tokens . Yangi tokenni hech kimga yubormang.

## 2) Kod tomonidagi himoya (Cloudflare'siz — amalda)
Agent yozgan qoidalar allaqachon kodda va test qilingan. Qo‘shimcha sozlash shart emas:
- Relay: ularning `TRUST_PROXY=1` (Render `RENDER` env borligida avtomatik yoqiladi).
- Backend: `TRUST_CLOUDFLARE` yoqilmaguncha `CF-Connecting-IP` e'tiborga olinmaydi.
- Ixtiyoriy tuning (Render > `altb-relay` > Environment):
  `MAX_IP_REQ_PER_10MIN=400`, `IP_RISK_BLOCK_SCORE=60`.
- Eslatma: bu deterministik risk-scoring — “sun’iy aql” emas, lekin barqaror,
  bepul va tashqi servisga bog‘liq emas. 100% xavfsizlik yo‘q; maqsad —
  oldini olish + aniqlash + tez to‘xtatish.

## 3) Origin-lock (ORIGIN_SECRET — ixtiyoriy)
Hech qanday Cloudflare talab qilmaydi; tashqi servisga bog‘liq emas. Xohlasangiz qo‘shimcha qatlam:
- [ ] Render > `altb-backend` > Environment: `ORIGIN_SECRET` = uzun maxfiy random qiymat
- [ ] Render > `altb-relay` > Environment: `ORIGIN_SECRET` = o‘sha qiymat
- [ ] Kodda `/connect`, `/_health`, `/_domain-check` origin-tekshiruvdan ozod —
      ilova ishlayveradi. Sekret yo‘q bo‘lsa ham tizim ishlaydi (faqat qo‘shimcha qatlam yo‘q).

## 4) DNS anti-spoofing (ixtiyoriy, DNSHE da)
Domen boshqaruv panelida qo‘shing:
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
