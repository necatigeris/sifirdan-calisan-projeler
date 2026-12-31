# 15. Bölüm — Toplu Dosya Adlandırıcı (kurala göre yeni adlar, önce önizleme, tek komutla geri al)

Bir klasördeki yüzlerce dosyanın adını bir kurala göre değiştiren küçük bir program. Önce ne olacağını gösterir,
sorun varsa hiçbir dosyaya dokunmaz, yaptığını bir günlüğe yazar ve tek komutla geri alır. Sadece Python standart
kütüphanesi (`pathlib`, `os`, `re`, `unicodedata`, `json`, `fnmatch`).

- **Kural:** `str.format` şablonu. Alanlar: `{ad}` eski ad (uzantısız), `{sira}` sıra no (`{sira:03}` → 001),
  `{tarih}` dosyanın değiştirilme tarihi (YYYY-AA-GG). Uzantı korunur. Bilinmeyen alan hata verir.
- **Sıra:** doğal sıra — `IMG_2`, `IMG_10`'dan önce gelir (rakam grupları sayı olarak karşılaştırılır). `--sirala tarih`
  değiştirilme zamanına göre sıralar. `--baslangic N` ilk numarayı verir. `--desen "*.jpg"` dosyaları süzer (harf ayrımsız).
- **`--kucuk`:** küçük harf; `İ` → `i` (`"İSTANBUL".lower()` 9 karakterlik `i̇stanbul` verir: i + birleşen nokta), `I` → `i`.
- **`--sade`:** Türkçe harfleri ASCII'ye çevirir, boşlukları `_` yapar, harf/rakam/`. _ -` dışını atar (`Şelale (2)` → `Selale_2`).
- **Denetim (önizlemede ve uygulamadan önce):**
  - Windows'ta ve çoğu USB bellekte geçersiz adlar: `< > : " / \ | ? *`, kontrol karakterleri, `CON PRN AUX NUL COM1–9 LPT1–9`
    (uzantılı hâli de: `con.tar.gz`), sonda nokta ya da boşluk, 255 bayttan uzun ad.
  - İki dosya aynı ada gidiyor (büyük/küçük harf ayrımsız: `2026-07-18.JPG` ile `2026-07-18.jpg` Windows ve macOS'ta aynı dosyadır).
  - Hedefte, plana girmeyen başka bir dosya var.
  Bir tane bile sorun varsa `uygula` hiçbir dosyayı değiştirmez (çıkış kodu 1).
- **İki aşamalı uygulama:** önce her dosya geçici bir ada (`.adlandir-…tmp`), sonra yeni adına taşınır. Böylece
  `sayfa_1 → sayfa_2, sayfa_2 → sayfa_3` gibi zincirler ve yer değiştirmeler (`a ↔ b`) güvenlidir. Hiçbir taşıma var olan
  bir dosyanın üzerine yazmaz.
- **Günlük ve geri al:** her uygulama klasördeki `.adlandir_gunluk.jsonl`'a işe başlamadan yazılır (eski ad, geçici ad, yeni ad).
  `geri-al` son uygulamayı geri çevirir; iş yarıda kesildiyse geçici adları da bulur. Bir eski ad bu arada dolduysa hiçbir şeyi
  değiştirmez.

## Çalıştırma
```bash
python3 -m unittest -v test_adlandir                                    # 15 test
python3 ornek_uret.py deneme                                            # deneme/tatil, deneme/sayfalar, deneme/karisik
python3 adlandir.py onizle deneme/tatil --kural "tatil_{sira:03}" --desen "*.jpg"
python3 adlandir.py uygula deneme/tatil --kural "{tarih}_{sira:02}" --kucuk --sade
python3 adlandir.py geri-al deneme/tatil
```

Örnek çıktı:
```
Önizleme: 8 dosya · kural 'tatil_{sira:03}'
  IMG_1.jpg            → tatil_001.jpg
  IMG_2.jpg            → tatil_002.jpg
  IMG_3.jpg            → tatil_003.jpg
  IMG_10.jpg           → tatil_004.jpg
  IMG_11.jpg           → tatil_005.jpg
  IMG_12.jpg           → tatil_006.jpg
  Kapadokya Gezisi.JPG → tatil_007.JPG
  Şelale (2).jpg       → tatil_008.jpg
  değişecek 8 · aynı kalacak 0 · sorun 0
  Hiçbir dosya değişmedi.
```

## Bu bölümde yakalanan iki gerçek hata
- **Sıra karışıklığı:** ilk sürüm dosyaları düz `sorted()` ile sıraladı; karakter karakter karşılaştırma `IMG_10`'u `IMG_2`'nin
  önüne koyar. Sonuç: `IMG_10 → tatil_002`, `IMG_2 → tatil_005`. Hiçbir uyarı yok. Düzeltme: doğal sıra anahtarı.
- **Sessiz veri kaybı:** ilk sürüm her dosyayı sırayla doğrudan yeni adına taşıdı ve "hedef de planda, o da taşınacak" diye
  kabul etti. `sayfa_1..3`'ü `--baslangic 2` ile kaydırınca `os.rename` (Linux'ta var olan dosyanın üzerine sessizce yazar)
  önce `sayfa_2`'yi, sonra `sayfa_3`'ü ezdi: klasörde yalnız `sayfa_4.txt` kaldı, içinde `1. sayfa`. Günlükteki adlar artık
  olmadığı için geri alma da yapılamadı. Düzeltme: iki aşamalı taşıma + üzerine yazmayan `tasi()`.

İkisi de testlere çevrildi (`test_01`, `test_10`, `test_11`, `test_15`).

## Sınırlar
- Yalnız verilen klasörün içindeki dosyalar; alt klasörler, sembolik bağlantılar ve `.` ile başlayan dosyalar adlandırılmaz.
- `{tarih}` dosyanın değiştirilme zamanıdır, fotoğrafın çekim tarihi değil (EXIF için 9. bölüme bak); kopyalanan dosyalarda değişmiş olabilir.
- Yasak ad denetimi Windows kurallarını uygular; Linux'ta çalışırken bile uyarır, çünkü dosyalar sonradan USB belleğe ya da Windows'a gidebilir.
- Varlık kontrolü ile taşıma arasında başka bir program aynı ada dosya yazarsa (yarış durumu) korunmaz; aynı klasörde
  aynı anda başka bir program çalıştırma. Dosyalar başka bir diske taşınmaz; yalnız aynı klasörde ad değişir.
- Geri alma yalnız son (geri alınmamış) uygulamayı çevirir; adlandırmadan sonra dosyalar elle taşındıysa durur.
- Öğretici bir projedir; önemli dosyalarda önce bir kopya üzerinde dene. Linux'ta Python 3.12 ve 3.13 ile denendi.
