# EduTizim PWA — integratsiya qo'llanmasi

## Nima qilingan

4 ta fayl tayyor:
- `static/manifest.json` — ilova nomi, ikonkalar, "o'rnatish" sozlamalari
- `static/js/service-worker.js` — video/darslarni qurilma xotirasida keshlash
- `static/js/app.js` — ro'yxatdan o'tkazish + "Yangilash" tugmasi mantiqi
- `templates/offline.html` — internet yo'qligida ko'rinadigan sahifa

## Django loyihaga ulash (qadamma-qadam)

### 1. Fayllarni joyiga ko'chir

```
your_project/
├── static/
│   ├── manifest.json
│   └── js/
│       ├── service-worker.js
│       └── app.js
├── templates/
│   └── offline.html
```

### 2. Service worker'ni root'da ochish uchun view qo'sh

Service worker `/` scope'da ishlashi uchun uni **root URL**dan berish kerak
(faqat `/static/js/` ichida bo'lsa, u faqat o'sha papkani nazorat qiladi).

`views.py`:
```python
from django.views.generic import TemplateView
from django.http import HttpResponse
from django.conf import settings
import os

def service_worker_view(request):
    path = os.path.join(settings.BASE_DIR, "static", "js", "service-worker.js")
    with open(path, "r") as f:
        content = f.read()
    return HttpResponse(content, content_type="application/javascript")

class OfflineView(TemplateView):
    template_name = "offline.html"
```

`urls.py`:
```python
from .views import service_worker_view, OfflineView

urlpatterns = [
    # ... mavjud url'laring
    path("static/js/service-worker.js", service_worker_view, name="service-worker"),
    path("offline/", OfflineView.as_view(), name="offline"),
]
```

### 3. Base template'ga qo'sh

`templates/base.html` ichida `<head>` va `</body>` orasida:

```html
<head>
  <link rel="manifest" href="{% static 'manifest.json' %}">
  <meta name="theme-color" content="#0f172a">
</head>
<body>
  <!-- sahifa kontenti -->

  <!-- "O'rnatish" tugmasi (ixtiyoriy, xohlagan joyga qo'y) -->
  <button id="edutizim-install-btn" style="display:none;">📲 Ilovani o'rnatish</button>

  <script src="{% static 'js/app.js' %}"></script>
</body>
```

### 4. Video URL manzillarini tekshir

`service-worker.js` ichidagi `isVideoRequest()` funksiyasi video fayllarni
`/media/videos/` yoki `/media/lessons/` yo'llaridan taniydi. Agar sening
Django `MEDIA_URL` sozlamang boshqacha bo'lsa (masalan `/uploads/`),
shu qatorni moslashtir:

```javascript
url.pathname.includes("/media/videos/") ||
url.pathname.includes("/media/lessons/")
```

### 5. Ikonkalarni qo'sh

`static/icons/` papkasiga quyidagi o'lchamlarda logo qo'y:
- `icon-192.png` (192x192)
- `icon-512.png` (512x512)
- `icon-maskable-192.png` va `icon-maskable-512.png` (atrofida bo'sh joy bilan)

## Yangilanish qanday ishlaydi (sen so'ragan qism)

1. Admin panelda yangi dars/funksiya qo'shasan
2. `service-worker.js` ichidagi `CACHE_VERSION` raqamini oshirasan
   (masalan `"v1.0.0"` → `"v1.0.1"`) va serverga deploy qilasan
3. Foydalanuvchi keyingi safar wi-fi/internetga ulanganda, brauzer
   fonda yangi versiyani yuklab oladi
4. Ekranning pastki o'ng burchagida **"🔄 Yangilanish mavjud"** tugmasi
   avtomatik chiqadi (`app.js` shuni boshqaradi)
5. Foydalanuvchi bossa — sahifa yangilanadi, yangi funksiyalar ishga tushadi

## Video xotira masalasi (aynan so'raganing)

- Video birinchi marta ko'rilganda **avtomatik** foydalanuvchi qurilmasiga
  (Cache Storage API orqali) saqlanadi
- Ikkinchi marta ko'rganda — internet kerak emas, to'g'ridan-to'g'ri
  qurilma xotirasidan o'qiladi
- Xotira portlab ketmasligi uchun oxirgi 15 ta video saqlanadi
  (`enforceVideoCacheLimit` funksiyasida bu raqamni o'zgartirishing mumkin)
- Bu native ilova yozmasdan, aynan so'ragan natijani beradi: server RAM'i
  emas, foydalanuvchi qurilmasi ishlaydi

## Keyingi qadam (taklif)

Video fayllarni to'g'ridan-to'g'ri Django orqali emas, **Cloudflare R2**
yoki shunga o'xshash S3-compatible storage'dan berish kerak bo'ladi —
bu keyingi sessiyada qilamiz, chunki bu server yukini yanada kamaytiradi
va katta video fayllar (3-4 GB) uchun zarur.
