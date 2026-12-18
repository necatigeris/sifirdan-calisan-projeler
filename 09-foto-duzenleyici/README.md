# 9. Bölüm — Fotoğraf Düzenleyici (EXIF tarihi, SHA-256 doğrulama, geri alma)

Telefondan, fotoğraf makinesinden, WhatsApp'tan gelen karışık fotoğrafları **çekildiği tarihe göre**
`2024/2024-08/` gibi klasörlere **kopyalar**. Her kopyayı SHA-256 ile doğrular, yaptığını bir günlüğe yazar
ve tek komutla geri alınabilir. Aynı adlı farklı fotoğrafların üzerine yazmaz, aynı fotoğrafı iki kez kopyalamaz.
Sadece Python standart kütüphanesi: EXIF (JPEG içindeki çekim tarihi) `struct` ile elle okunur.

## Çalıştırma
```bash
python3 -m unittest -v test_foto_duzen         # 15 test, geçici klasörlerde
python3 ornek_uret.py ornek/                   # 9 deneme dosyası (gerçek fotoğraflarına dokunmadan dene)
python3 foto_duzen.py tarih ornek/*/*          # her dosyanın tarihi ve nereden bulunduğu
python3 foto_duzen.py plan ornek/ albüm/       # önce plan: hiçbir şey kopyalanmaz
python3 foto_duzen.py uygula ornek/ albüm/     # kopyala + doğrula + albüm/.foto_gunluk.jsonl
python3 foto_duzen.py dogrula albüm/           # kopyalar hâlâ sağlam mı?
python3 foto_duzen.py geri-al albüm/           # son işlemin kopyalarını kaldır
```
Windows'ta `python3` yerine `python` yaz; yollar `C:\Users\...\Resimler` gibi verilebilir.

## Nasıl çalışır?
- **Tarih zinciri:** önce EXIF `DateTimeOriginal` (çekim anı), yoksa EXIF `DateTime` (kayıt anı), yoksa dosya adındaki
  tarih (`IMG-20240901-WA0003.jpg`, `Screenshot_20241105-...png`), en son çare dosya saati. Hangi kaynaktan
  bulunduğu her satırda yazar; "dosya saati (güvenilmez)" görürsen o dosyaya bir bak.
- **EXIF okuma:** JPEG `FF D8` ile başlar; başlık bloklarını gezip `APP1 "Exif"` bloğunu buluruz. İçi küçük bir TIFF dosyasıdır:
  ilk iki bayt **bayt sırasını** söyler — `II` (Intel, küçük uç) ya da `MM` (Motorola, büyük uç). Bütün sayılar bu sıraya göre okunur.
- **Plan önce:** `plan` hiçbir dosyaya dokunmaz. Aynı ad + farklı içerik → `IMG_0001_1.jpg` (yeni ad);
  aynı içerik → `aynısı var` (kopyalanmaz); hedefte zaten aynısı → `zaten var`. İkinci kez çalıştırmak kopya üretmez.
- **Kopyala, doğrula, yerine koy:** önce `ad.part` olarak kopyalanır (`shutil.copy2`, dosya saati korunur), SHA-256 kaynakla
  aynıysa `os.replace` ile son adına geçer. Yarım kalmış bir dosya hiçbir zaman son adıyla görünmez.
- **Günlük ve geri alma:** her kopya `albüm/.foto_gunluk.jsonl` dosyasına (işlem, kaynak, hedef, sha256) yazılır.
  `geri-al` yalnız bu kayıtlardaki ve SHA-256'sı hâlâ aynı olan dosyaları kaldırır; sonradan düzenlediğin bir fotoğrafa dokunmaz.
  Kaynak klasör hiç değişmediği için geri almak hiçbir şeyi kaybettirmez.

## Bu bölümde yakalanan iki gerçek hata
- **Bayt sırası hep `II` sanıldı:** ilk sürüm telefon fotoğraflarını doğru okudu, ama `MM` yazan fotoğraf makinesinin
  dosyaları hiç hata vermeden "dosya saati"ne düştü ve kopyalandığı günün klasörüne (`2026/2026-12`) gitti.
  WhatsApp fotoğrafı da (WhatsApp EXIF'i siler) aynı yere gitti. Düzeltme: `II`/`MM`'e göre `<`/`>`; dosya adından tarih.
- **Aynı ad, farklı fotoğraf:** iki telefonun ikisinde de `IMG_0001.jpg` vardı. İlk sürüm ikisini aynı hedefe kopyaladı,
  ikincisi birincinin üzerine yazdı: plan "kopyala" dedi ama albümde bir fotoğraf eksikti. `dogrula` bunu `DEĞİŞMİŞ` olarak yakaladı.
  Düzeltme: hedefte aynı ad varsa SHA-256 karşılaştır; farklıysa `_1`, `_2` ekle.
İkisi de testlere çevrildi (`test_02`, `test_03`, `test_09`, `test_10`).

## Sınırlar
- Öğretici bir projedir. Gerçek arşivinde önce `plan` çalıştır, sonra küçük bir klasörle dene; yedeğin olsun.
- Taşımaz, yalnız kopyalar: kaynağı silmek sana kalır (önce `dogrula` çalıştır).
- EXIF yalnız JPEG'den okunur. HEIC, PNG ve videolarda tarih dosya adından ya da dosya saatinden gelir.
- Saat dilimi yok: EXIF tarihleri fotoğraf makinesinin saatine göredir; makinenin saati yanlışsa klasör de yanlış olur.
- Aynı fotoğrafın yeniden sıkıştırılmış (WhatsApp) hâli farklı bayt demektir; SHA-256 bunu "aynı" saymaz.
