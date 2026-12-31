# 14. Bölüm — Ödeme Hatırlatıcı (ay sonu kuralı, hafta sonu ve tatil kaydırma, takvime eklenen .ics dosyası)

Faturaları ve abonelikleri tek listede tutan, yaklaşan ödemeleri ve aylık toplamı gösteren, telefonundaki ya da
bilgisayarındaki takvime eklenebilen bir **.ics** dosyası üreten küçük bir program. Sadece Python standart kütüphanesi
(`calendar`, `datetime`, `json`, `csv`, `hashlib`).

- **Tekrar:** aylık (`aylik`), 3 ayda bir (`3aylik`) ve yıllık (`yillik`). Yıllık ve 3 aylıkta `ilk_ay` (YYYY-AA) gerekir.
- **Ay sonu kuralı:** o ayda o gün yoksa ayın son günü (31 → 28 Şubat, 30 Nisan; 29 Şubat → artık olmayan yılda 28 Şubat).
  Her tarih ilk aydan **yeniden hesaplanır**; bir öncekine "1 ay" eklenmez (31 Ocak + 1 ay tuzağı).
- **İş günü:** `is_gunu` `"sonraki"` ya da `"onceki"` ise hafta sonuna ya da `tatiller.json`'daki bir tatile denk gelen ödeme
  o yöne kayar; boşsa olduğu gün kalır (otomatik çekilen abonelikler gibi). Kayan ödeme kaydığı ayın toplamına girer.
- **Tutar:** `"17.500,00"`, `"229,99"`, `"1299.90"` gibi yazılır; kuruş (tam sayı) olarak toplanır.
- **.ics:** her ödeme ayrı etkinlik (tüm gün), `VALARM` ile N gün önce uyarı. Satırlar CRLF; 75 okteti geçen satır
  katlanır (UTF-8 karakter bölünmez); `, ; \` kaçışlı; `UID` ödeme adı + asıl tarihten türetilir, yeniden üretince aynı kalır.

## Çalıştırma
```bash
python3 -m unittest -v test_hatirlatici                      # 15 test
python3 hatirlatici.py yaklasan --gun 30                      # önümüzdeki 30 gün + toplam
python3 hatirlatici.py ay 2027-02                             # o ayın ödemeleri ve toplamı
python3 hatirlatici.py tarihler "Kredi kartı" --adet 6        # bir ödemenin sıradaki tarihleri
python3 hatirlatici.py ics --cikti odemeler.ics --ay 12       # takvime eklenecek dosya
python3 hatirlatici.py yaklasan --dosya odemeler_ornek.csv    # aynı şey CSV'den
```
`--an 2026-12-29` bugünü elle verir (denemeler ve testler için). Ödemeler `odemeler.json`'da (örnektekiler uydurma);
istersen aynı sütunlarla bir CSV de verebilirsin (`odemeler_ornek.csv`).

Örnek çıktı (`--an 2026-12-29`):
```
Önümüzdeki 30 gün (29.12.2026 – 27.01.2027): 5 ödeme
  31.12.2026 Per  Kredi kartı      8.750,00 TL
  04.01.2027 Pzt  Kira            17.500,00 TL  (asıl 01.01 Yılbaşı)
  07.01.2027 Per  Dizi aboneliği     229,99 TL
  15.01.2027 Cum  Elektrik         1.240,50 TL
  20.01.2027 Çar  İnternet           449,90 TL
  toplam 28.170,39 TL
```

## Neden RRULE değil?
Takvimler "her ayın 31'i" gibi kuralları kendileri tekrarlayabilir (`RRULE`), ama "tatile denk gelirse sonraki iş günü"
gibi kendi tatil listenle çalışan bir kuralı ifade edemez. Bu yüzden program önümüzdeki N ayın her ödemesini ayrı bir
etkinlik olarak yazar. Liste değişince dosyayı yeniden üretip içe aktarman yeterli; `UID` aynı kaldığı için çoğu takvim
var olan etkinliği yeniden eklemek yerine günceller (uygulamaya göre değişebilir).

## Bu bölümde yakalanan iki gerçek hata
- **Tarih kayması:** ilk sürüm sıradaki tarihi bir öncekine bir ay ekleyerek buluyordu. 31 Ocak + 1 ay = 28 Şubat, sonra
  28 Mart, 28 Nisan… Kredi kartının son ödeme günü Mart'ta 31 yerine 28 (pazara denk geldiği için 26) çıktı; 29 Şubat
  kaskosu 2028'de de 28 Şubat oldu. Düzeltme: k. tarih = ilk ay + k × adım, gün = min(gün, ayın son günü).
- **75 karakter ≠ 75 oktet:** ilk sürüm `.ics` satırlarını 75 karakterde katlıyordu. RFC 5545 sınırı oktettir; Türkçe harfler
  UTF-8'de 2 bayt olduğu için 13 satır 75 baytı aştı (en uzunu 80). Baytla kesmek de yetmez: `"Yılbaşı".encode()[:4]` bir
  harfi ortadan böler. Düzeltme: karakter karakter ilerle, sıradaki karakterin baytları sığmıyorsa satırı orada kır.

İkisi de testlere çevrildi (`test_02`, `test_03`, `test_04`, `test_12`).

## Sınırlar
- `tatiller.json` yalnız her yıl aynı olan resmî tatilleri içerir; dini bayramların tarihleri her yıl değişir, `tarihler` altına
  kendin eklemelisin (biçim: `"YYYY-AA-GG": "Bayram adı"`, tarihleri resmî takvimden al). Yarım gün arifeler iş günü sayılır.
- Bankaların ve kurumların "son ödeme günü tatile denk gelirse" kuralı farklı olabilir; her ödeme için `is_gunu`'nu sözleşmene göre seç.
- Ödendi bilgisi tutulmaz; geçmiş ödemeler listelenmez. Tutarlar sabittir (değişken faturalar için ortalama yaz).
- `.ics` dosyası tüm gün etkinlik ve `VALARM` içerir; uyarının nasıl gösterildiği takvim uygulamasına bağlıdır.
- Linux'ta Python 3.12 ve 3.13 ile denendi.

## Ödev çözümü (15. bölümün başında gösterildi)
`odev_odendi.py`: `odendi AD TARİH` ödemeyi `odenenler.json`'a yazar; `yaklasan` ödenenleri ✓ ile işaretler ve toplamın
yanında ödenen/kalan tutarı gösterir. `hatirlatici.py`'ye dokunmaz. TARİH ödeme günü ya da asıl tarih olabilir; kayıt
asıl tarihle tutulur, tatil listesi değişip ödeme günü kaysa bile aynı ödeme eşleşir.
```bash
python3 odev_odendi.py odendi "Kredi kartı" 2026-12-31 --an 2026-12-29
# ✓ Kredi kartı 31.12.2026 ödendi olarak kaydedildi
python3 odev_odendi.py odendi Kira 2027-01-01 --an 2026-12-29
# ✓ Kira 04.01.2027 (asıl 01.01.2027) ödendi olarak kaydedildi
python3 odev_odendi.py yaklasan --gun 30 --an 2026-12-29
#   ✓ 31.12.2026 Per  Kredi kartı      8.750,00 TL
#   ✓ 04.01.2027 Pzt  Kira            17.500,00 TL  (asıl 01.01 Yılbaşı)
#     07.01.2027 Per  Dizi aboneliği     229,99 TL
#   ...
#   toplam 28.170,39 TL · ödenen 26.250,00 TL · kalan 1.920,39 TL
```
