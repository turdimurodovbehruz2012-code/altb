# ALTB xavfsizlik checklist (siz qilasiz - brauzerda)

> Men (agent) kod/deploy/test tomonini qildim. Quyidagilar tashqi panelga kirishni talab qiladi,
> shuning uchun buni faqat siz qilasiz. Token/parol/secret qiymatlarini hech kimga yubormang.

## 1) Token/parol rotatsiya (DARHOL)
- [ ] GitHub tokenlarni bekor qiling/yangilang: https://github.com/settings/tokens
      (eng kam ruxsat: public repo uchun `public_repo`.)
- [ ] Vercel token: https://vercel.com/account/settings/tokens
- [ ] Render API key (bo'lsa): https://dashboard.render.com/u/settings#api-keys
- [ ] Admin parolni kuchli qiling (Render > altb-backend > Environment > ADMIN_PASSWORD):
      https://dashboard.render.com
- [ ] Google 2FA yoqing: https://myaccount.google.com/security

## 2) Lokal commitlarni GitHub'ga chiqarish (terminalsiz)
Lokalda tayyor commitlar bor (5b9cc76, 4796bee, e6ada93). Push uchun GitHub login kerak.
- [ ] GitHub Desktop o'rnating: https://desktop.github.com
- [ ] Repo papkani oching va "Push origin" bosing.
  (Yoki VS Code > Source Control > Sync/Push va GitHub'ga sign-in.)

## 3) Cloudflare delegated subzone (bepul, eng katta himoya)
Qo'llanma: deploy/cloudflare/SETUP.md
- [ ] https://dash.cloudflare.com -> Add a site -> `altb.bbroot.com` (Free)
- [ ] DNS: `@` va `*` CNAME -> `altb-relay.onrender.com`, Proxy ON
- [ ] DNSHE'da `altb` uchun NS yozuvlarini Cloudflare bergan NS ga almashtiring: https://www.dnshe.com/
- [ ] SSL/TLS: Full (keyin Full strict), Always Use HTTPS ON, Bot Fight Mode ON
- [ ] Cache rule: `*.altb.bbroot.com/*` -> Cache Bypass
- [ ] MUHIM: `/connect` va `*.altb.bbroot.com/*` ga Access/challenge QO'YMANG.
      Access faqat `/api/admin/*` uchun (ixtiyoriy).

## 4) Origin-lock (Cloudflare'dan keyin)
- [ ] Cloudflare Transform Rule: har so'rovga `X-Altb-Origin: <uzun-random-maxfiy>` qo'shing.
- [ ] Render env (backend `altb-backend`): `ORIGIN_SECRET=<o'sha maxfiy>`
- [ ] Render env (relay `altb-relay`): `ORIGIN_SECRET=<o'sha maxfiy>`
- [ ] Tekshiruv: https://altb-backend.onrender.com/api/health/ va https://altb-relay.onrender.com/_health

## 5) DNS anti-spoofing (DNSHE)
- [ ] `altb.bbroot.com` TXT: `v=spf1 -all`
- [ ] `_dmarc.altb.bbroot.com` TXT: `v=DMARC1; p=reject; adkim=s; aspf=s`

## 6) GitHub repo xavfsizlik sozlamalari
- [ ] https://github.com/turdimurodovbehruz2012-code/altb/settings/security_analysis
      (Dependabot alerts / security features / private vuln reporting yoqing)

## Tekshiruv linklari
- Backend: https://altb-backend.onrender.com/api/health/
- Relay: https://altb-relay.onrender.com/_health
- Sayt: https://altb-project.vercel.app
- Abuse: https://altb-project.vercel.app/abuse.html
- Security.txt: https://altb-project.vercel.app/.well-known/security.txt
- Relizlar: https://github.com/turdimurodovbehruz2012-code/altb/releases/latest
