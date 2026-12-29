# 13. Bölüm — CSV Birleştirici ve Temizleyici (kodlama, ayraç, başlık eşleme, tekrar ve bozuk satır ayıklama)

Aynı listenin farklı yerlerden gelmiş hâllerini (mağaza Excel'i, web formu, başka bir Excel dışa aktarımı) **tek temiz
tabloda** birleştiren küçük bir program. Sadece Python standart kütüphanesi (`csv`, `codecs`, `json`, `re`, `datetime`).

- **Kodlama:** UTF-8, UTF-8 BOM, UTF-16 (Excel "Unicode metin") ve cp1254 (Türkçe Windows) kendiliğinden bulunur.
- **Ayraç:** `;` `,` sekme `|` — ilk 20 satır her adayla bölünür, başlıkla aynı sayıda alan veren satırı en çok olan kazanır.
- **Başlıklar:** `eslemeler.json` ile ortak sütunlara eşlenir (`Ad Soyad`, `name`, `Adı` → `ad`; `Şehir`, `İl`, `city` → `sehir` …).
- **Değerler:** e-posta küçük harf, telefon `0532 111 22 33`, tarih `2026-11-03` biçimine getirilir.
- **Tekrar:** e-postası ya da telefonu aynı olan kayıt aynı kişidir; ilk kayıt kalır, boş alanları sonrakilerden doldurulur.
- **Bozuk satır:** alan sayısı tutmayan, e-postası/tarihi/telefonu anlaşılmayan satırlar `bozuk.csv`'ye; dosya, satır
  numarası ve nedeniyle. Çıktı önce `.part` dosyasına yazılır, sonra adını alır.

## Çalıştırma
```bash
python3 -m unittest -v test_birlestir                         # 15 test
python3 ornek_uret.py girdi                                   # deneme dosyaları (kişiler uydurma)
python3 birlestir.py incele girdi/*                           # kodlama, ayraç, başlık eşlemesi
python3 birlestir.py birlestir girdi/* --cikti temiz.csv      # temiz.csv + bozuk.csv
python3 birlestir.py birlestir girdi/* --cikti temiz.csv --excel   # Türkçe Excel'in doğrudan açacağı biçim (UTF-8 BOM + ;)
```
Kendi sütunların farklıysa `eslemeler.json`'a başlık adlarını ekle ya da `--esleme benim.json` ver. `zorunlu` listesindeki
sütun bir dosyada bulunamazsa **hiçbir dosya yazılmaz** (çıkış kodu 1).

Örnek çıktı (`ornek_uret.py` dosyalarıyla):
```
excel_listesi.txt    utf-16     sekme  5 satır
magaza_kasim.csv     cp1254     ;      6 satır
web_formu.csv        utf-8-sig  ,      6 satır
  tekrar  magaza_kasim.csv:4 = excel_listesi.txt:6
  ...
  BOZUK   web_formu.csv:4  5 alan bekleniyordu, 6 geldi
  ...
okunan 17 · temiz 8 · tekrar 5 · bozuk 4
```

## Bu bölümde yakalanan iki gerçek hata
- **`İl` sütunu tanınmadı:** ilk sürüm başlıkları yalnız `str.lower()` ile karşılaştırıyordu. Python'da `"İl".lower()`
  `'i̇l'` olur (i + birleşen nokta, 3 karakter); eşlemedeki `il` ile eşleşmedi, Excel listesindeki kişilerin şehri boş kaldı.
  Düzeltme: başlık hem Türkçe kuralla (`İ → i`, `I → ı`) hem genel kuralla (`casefold`) denenir; `EMAIL` de `İl` de eşleşir.
- **Tek bozuk satır bütün birleştirmeyi çökertti:** ilk sürüm satırın alan sayısına bakmıyordu. Sonundaki alanı eksik
  bir satırda `IndexError: list index out of range` ile program durdu, hiçbir tablo yazılmadı; tırnaksız virgüllü adres
  (`Kadıköy, İstanbul`) satırında da alanlar kaydı ve tarih sütununa `İstanbul` geldi. Düzeltme: alan sayısı başlıkla
  tutmayan satır `bozuk.csv`'ye gider, kalan satırlar birleştirilir.

İkisi de testlere çevrildi (`test_07`, `test_12`, `test_13`).

## Sınırlar
- Kodlama tahmindir: BOM'suz ve UTF-8 olmayan her dosya cp1254 sayılır (Türkçe Windows). Başka bir dilin eski kodlamasıyla gelen dosya yanlış okunabilir.
- Ayraç tespiti satır satır yapılır; tırnak içinde satır sonu olan alanlar (çok satırlı adres) tespiti şaşırtabilir.
- Aynı kişi kararı yalnız e-posta ya da telefona bakar; aynı adı taşıyan farklı kişileri birleştirmez, yazım farkı olan aynı kişiyi ayıramaz.
- `03/11/2026` gün/ay/yıl kabul edilir; ABD biçimindeki (ay/gün/yıl) tarihler yanlış okunur ya da bozuk sayılır.
- Bütün dosyalar belleğe okunur; birkaç yüz bin satıra kadar rahat, çok büyük dosyalar için uygun değil.
- Kişisel veri içeren listeleri paylaşırken ilgili kurallara (KVKK) dikkat et. Linux'ta Python 3.12 ve 3.13 ile denendi.

## Ödev çözümü (14. bölümün başında gösterildi)
`odev_cakisma.py`: tekrar eden kişide iki dolu ve farklı değer varsa `cakisma.csv`'ye yazar (kişi, sütun, ilk değer ve
yeri, sonraki değer ve yeri). `birlestir.py`'ye dokunmaz; onun okuma ve temizleme fonksiyonlarını kullanır, tekrar kuralı aynıdır.
```bash
python3 odev_cakisma.py girdi/* --cikti cakisma.csv
#   Ayşe Yılmaz     tarih  2026-11-03 (magaza_kasim.csv:2)  ≠  2026-11-12 (web_formu.csv:2)
#   ...
# 4 çakışma → cakisma.csv
```
