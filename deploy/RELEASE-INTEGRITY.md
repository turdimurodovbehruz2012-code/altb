# Release integrity (SHA256)

Maqsad: foydalanuvchi yuklab olgan `.exe` / `.pkg` / `.AppImage` **aynan release'da joylashtirilgan fayl** ekanligini mustaqil tekshira olishi.

## 1. Manifest yaratish (release oldidan)

Windows (PowerShell):

```powershell
.\deploy\checksums.ps1 -Files .\desktop-app-electron\dist\ALTB-Setup.exe, .\desktop-app-electron\dist\ALTB-Portable.exe -Out .\SHA256SUMS.txt
```

`SHA256SUMS.txt` formati: `<64 hex>  <fayl nomi>`. Faylni **o'sha release'ga** artifact sifatida yuklang.

## 2. Foydalanuvchi tekshiruvi

Saytdagi https://altb-project.vercel.app/troubleshooting.html#updates-and-app bo‘limida ham bor:

```powershell
Get-FileHash .\ALTB-Setup.exe -Algorithm SHA256
```

```sh
shasum -a 256 ./ALTB-Setup.pkg
```

Natijadagi hex `SHA256SUMS.txt` dagi qiymat bilan **to‘liq** mos kelishi shart. Mos kelmasa — faylni o‘chirib, faqat https://github.com/turdimurodovbehruz2012-code/altb/releases/latest dan qayta yuklang.

## 3. cloudflared yordamchisi (CLI / Desktop)

Ikkala yuklab oluvchi ham faqat GitHub hostlaridan HTTPS orqali oladi, redirect soni cheklangan, fayl hajmi tekshiriladi va vaqtinchalik fayl atomic rename bilan o‘rnatiladi.

Agar o‘zingiz pin qo‘ymoqchi bo‘lsangiz:

```powershell
$env:ALTB_CLOUDFLARED_SHA256 = "<sha256 of cloudflared binary>"
```

```sh
export ALTB_CLOUDFLARED_SHA256="<sha256 of cloudflared binary>"
```

Noto‘g‘ri qiymat yuklab olishni to‘xtatadi (yuklab olingan fayl ishlatilmaydi).

## Chegara

SHA256 **butunlikni** tasdiqlaydi, **nashr etuvchi shaxsni emas**. Agar release host buzilsa yoki manifest bilan birga fayl almashtirilsa, checksum ham almashtirilishi mumkin. To‘liq ishonch uchun imzo (code signing / GPG) va uning ochiq kaliti kerak; hozircha buning uchun kalit infratuzilmasi yo‘q, shuning uchun “imzo bor” deb da’vo qilmaymiz.
