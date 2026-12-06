# jprq — Haqiqiy email kod bilan kirish (setup qo'llanmasi)

## Nima berildi

- `models.py` — 6 xonali kodni, muddatini va urinishlar sonini saqlaydigan model
- `views.py` — kod yuborish va tekshirish endpointlari
- `urls.py` — shu endpointlarni ulash
- `settings_snippet.py` — Gmail orqali **haqiqiy** email yuborish sozlamalari
- `auth-gate.html` — email → kod → tasdiqlangandan keyin tunnel yaratish ekraniga o'tadigan sahifa

## O'rnatish qadamlari

### 1. Fayllarni joyiga qo'y

Agar loyihangda `accounts` degan app bo'lmasa, avval yarat:

```bash
python manage.py startapp accounts
```

Keyin:
```
accounts/
├── models.py       ← shu yerga EmailVerificationCode klassini qo'sh
├── views.py        ← shu yerga send_code/verify_code funksiyalarini qo'sh
├── urls.py         ← yangi fayl, yuqoridagi kod bilan
```

### 2. Migratsiya qil

```bash
python manage.py makemigrations accounts
python manage.py migrate
```

### 3. Asosiy urls.py'ga ulash

```python
# project/urls.py
from django.urls import path, include

urlpatterns = [
    ...
    path("api/auth/", include("accounts.urls")),
]
```

### 4. Gmail orqali haqiqiy email yuborishni sozla

`settings_snippet.py` ichida to'liq yo'riqnoma bor, lekin qisqacha:

1. https://myaccount.google.com/security ga kir
2. "2-Step Verification"ni yoq
3. "App passwords" bo'limidan yangi parol yarat (nomi: `jprq`)
4. Google senga 16 xonali kod beradi — shuni ishlat, oddiy Gmail parolingni EMAS

`.env` fayl yarat (loyiha papkasida):
```
EMAIL_HOST_USER=sening.email@gmail.com
EMAIL_HOST_PASSWORD=abcd efgh ijkl mnop
```

`settings.py`ga qo'sh:
```python
import os
from dotenv import load_dotenv
load_dotenv()

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD")
DEFAULT_FROM_EMAIL = f"jprq <{os.environ.get('EMAIL_HOST_USER')}>"
```

`python-dotenv` kerak bo'lsa:
```bash
pip install python-dotenv
```

### 5. Sinab ko'r

```bash
python manage.py runserver
```

Keyin `auth-gate.html` faylini brauzerda och (yoki uni Django template
sifatida serve qil). `API_BASE` o'zgaruvchisini kerak bo'lsa moslashtir:

```javascript
const API_BASE = "http://localhost:8000/api/auth"; // agar frontend boshqa portda bo'lsa
```

O'z haqiqiy Gmail manzilingni kiritib "Send verification code" bos —
bir necha soniyada haqiqiy kod o'sha Gmail'ga keladi.

## Muhim eslatmalar

- **Gmail SMTP kunlik ~500 email bilan cheklangan.** Foydalanuvchilar
  ko'paysa, `settings_snippet.py`dagi 2-usul (Resend/SendGrid) ga o't —
  bu ham o'z domeningdan (`no-reply@jprq.dev`) yuborish imkonini beradi,
  "jprq2" nomi Gmail manzilida emas, haqiqiy brendlangan email sifatida chiqadi.
- **Kod 10 daqiqada eskiradi**, 5 marta noto'g'ri urinishdan keyin bekor bo'ladi
  (`models.py`dagi `is_valid()` shuni tekshiradi).
- **Bir email 60 soniyada faqat bitta kod so'rashi mumkin** (spam'ning
  oldini olish uchun, `views.py`da).
- `verify_code` muvaffaqiyatli bo'lganda, agar bu email birinchi marta
  kirsa, **avtomatik yangi foydalanuvchi yaratiladi** (`get_or_create`) —
  alohida ro'yxatdan o'tish shakli shart emas.
- Tasdiqlangandan keyin `redirect: "/app/tunnels/"` qaytariladi — buni
  o'zingning haqiqiy tunnel-yaratish sahifang manziliga moslashtir
  (`views.py` oxirida).

## Keyingi qadam

Bu tayyor bo'lgach, `auth-gate.html`ni haqiqiy `desktop-app-ui.html`
oldiga "darvoza" sifatida qo'yish mumkin — ya'ni ilova ochilganda avval
shu sahifa ko'rinadi, tasdiqlangandan keyingina Tunnels ekrani ochiladi.
