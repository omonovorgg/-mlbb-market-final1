# 🎮 MLBB Marketplace Bot

Telegram bot + Mini App — Mobile Legends akkauntlari savdosi uchun marketplace.

## Xususiyatlar

- MLBB akkaunt e'lonlari: rank, peak rank, Win Rate, hero/skin soni va kolleksiya qiymati
- Mini App ichida hero/skin bo'yicha Account Finder
- Narx, rank, Win Rate, kolleksiya qiymati va skinlar bo'yicha filtrlar
- E'lon yaratishda "Muhim skinlar" tanlovi
- Admin katalogi: hero/skin qo'shish, MLBB rasmini yuklash yoki HTTPS rasm manzili berish
- Rarity bo'yicha rangli skin kartalari
- Buyurtma, to'lov tasdiqlash va profil bo'limlari

## Mini App URL

Frontend Render'dagi bot serveri ichidan xizmat qilinadi:

`https://mlbb-market-bot.onrender.com/miniapp`

Render Environment'da quyidagi qiymatni belgilang:

```env
WEBAPP_URL=https://mlbb-market-bot.onrender.com/miniapp
```

Agar WEBAPP_URL avval boshqa hostingga (masalan, eski frontend domeniga) yo'naltirilgan bo'lsa, uni albatta yuqoridagi URL bilan almashtiring. Keyin servisni qayta deploy qiling. Bot menyusidagi "🚀 MINI APP" tugmasi shu environment qiymatidan foydalanadi.

## MLBB asset katalogi

Katalog dastlab bo'sh bo'ladi. Admin paneldan avval hero, keyin unga tegishli skinlarni qo'shing. Har bir asset uchun original o'yin rasmini yuklang yoki ishonchli HTTPS manzili kiriting; skin rarity turini o'yindagi haqiqiy tasnifga mos belgilang. Rasmlar WebP'ga siqilib, ma'lumotlar bazasida saqlanadi. Bu Render'ning vaqtinchalik fayl tizimiga bog'liq emas.

## Deploy eslatmasi

- Python servisning start command'i loyihaning mavjud deploy sozlamasiga mos ravishda `python bot.py` bo'lib qoladi.
- `WEBAPP_URL` qiymati front-end ochiladigan Render domeni va `/miniapp` yo'lini ko'rsatishi kerak.
- DB migration mavjud `listings` jadvaliga `important_skins` ustunini qo'shadi va hero/skin katalog jadvallarini yaratadi.

