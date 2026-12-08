# ALTB wildcard edge (Cloudflare Worker)

Bepul rejada ishlaydi. `*.altb.dev` ning barcha subdomenlarini bitta Render
relay'ga uzatadi (Render wildcard custom domain qo'llamaydi).

## Nima qiladi

| Host | Manzil |
|---|---|
| `altb.dev`, `www.altb.dev` | `LANDING_URL` ga 302 redirect |
| `api.altb.dev` | `BACKEND_HOST` (Django / Render) |
| `relay.altb.dev` | `RELAY_HOST` (WebSocket `/connect`) |
| `nom.altb.dev` | `RELAY_HOST` + `X-Altb-Host: nom.altb.dev` |

## O'zgaruvchilar (`wrangler.toml` ichida)

- `PUBLIC_DOMAIN` — zona nomi, masalan `altb.dev`
- `RELAY_HOST` — relay servisining hosti, masalan `altb-relay.onrender.com`
- `BACKEND_HOST` — backend hosti, masalan `altb-backend.onrender.com`
- `LANDING_URL` — `https://altb-project.vercel.app`

## Deploy

```bash
cd deploy/cloudflare-worker
npx wrangler login          # yoki: export CLOUDFLARE_API_TOKEN=...
npx wrangler deploy
```

Route'lar `wrangler.toml` da allaqachon yozilgan:

- `altb.dev/*`
- `*.altb.dev/*`

Talab: Cloudflare zonasida `*` (wildcard) DNS yozuvi **proxied** bo'lishi shart,
masalan `A * 192.0.2.1` yoki `AAAA * 100::`. Universal SSL wildcard'ni qoplaydi.

## Tekshirish

```bash
curl -I https://nom.altb.dev/            # relay 404 yoki tunnel javobi
curl    https://relay.altb.dev/_health   # ok
curl    https://api.altb.dev/api/health/ # {"ok": true}
```
