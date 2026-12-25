# 11. Bölüm — Fiyat Takipçisi (JSON-LD, SQLite geçmiş, fiyat düşünce haber)

İzlediğin ürünlerin sayfasını okuyup fiyatı bulan, her ölçümü SQLite'ta saklayan ve fiyat **düştüğünde** haber veren
küçük bir program. Sadece Python standart kütüphanesi (`html.parser`, `json`, `urllib`, `sqlite3`, `decimal`).

Denemeler için gerçek bir mağaza sitesi **kullanılmaz**: `ornek_magaza.py` yalnız `127.0.0.1` üzerinde, uydurma ürünlerle
çalışan küçük bir mağaza açar. Fiyatı ve stoğu komutla değiştirip takipçinin ne yaptığını görürsün.

## Çalıştırma
```bash
python3 -m unittest -v test_fiyat_takip                 # 15 test (yerel mağaza testin içinde açılır)
python3 ornek_magaza.py &                               # http://127.0.0.1:8081
python3 fiyat_takip.py kontrol                          # her ürünü oku, kaydet
python3 ornek_magaza.py fiyat kulaklik-k200 1.099,90    # mağazada fiyatı düşür
python3 fiyat_takip.py kontrol                          # ↓ 200,00 TL (%15,4)  → HABER
python3 fiyat_takip.py gecmis kulaklik                  # fiyat geçmişi
python3 fiyat_takip.py liste                            # son fiyat, en düşük fiyat
```
Saati elle vermek için `kontrol --an "2026-12-20 09:00"` (denemeden sonra `fiyatlar.db` dosyasını sil).
Her gün kendiliğinden çalışması için 10. bölümdeki zamanlayıcıya ya da crontab'a ekleyebilirsin:
```bash
0 9 * * * cd ~/fiyat-takipcisi && python3 fiyat_takip.py kontrol
```

## urunler.json
```json
{"bekle_sn": 1, "zaman_asimi_sn": 10, "webhook": "",
 "urunler": [{"ad": "termos", "url": "http://127.0.0.1:8081/urun/termos-750", "hedef": "400,00"}]}
```
- `hedef` (isteğe bağlı): fiyat bunun altına inmeden haber verilmez.
- `webhook` (isteğe bağlı): haber ayrıca `{"text": "..."}` olarak POST edilir. Her haber her durumda `haberler.txt`'ye yazılır.
- `bekle_sn`: aynı siteye iki istek arasında en az bu kadar beklenir.

## Nasıl çalışır?
- **Fiyatı nereden okur?** Önce sayfadaki `<script type="application/ld+json">` bloklarındaki schema.org `Product` →
  `offers` (`price` ya da `lowPrice`; `@graph` ve listeler dahil), yoksa `itemprop="price"` /
  `product:price:amount` meta etiketleri. Sayfanın görünen metnine bakılmaz: tasarım değişince bozulmasın diye.
- **Kuruş, tam sayı:** `1.299,90 TL`, `1299.90`, `1,299.90`, `₺49,9` aynı fonksiyondan geçer. İki ayraç varsa sondaki,
  tek ayraç varsa arkasında 1–2 rakam olduğunda ondalık sayılır (`1.299` binliktir). JSON sayıları `Decimal` okunur.
- **Stok:** `availability` içinde `OutOfStock`/`SoldOut` varsa fiyat **kaydedilmez** (NULL); sonraki karşılaştırma son gerçek fiyatla yapılır.
- **Haber:** yalnız bir önceki gerçek fiyattan düşükse (ve hedef varsa hedefin altındaysa). Fiyat aynı kaldıkça tekrar haber gelmez.
- **Nazik olmak:** `robots.txt` site başına bir kez okunur ve yasaklı adreslere gidilmez; her isteğe zaman aşımı; aynı siteye art arda yüklenilmez.
  Bir ürünün hatası (zaman aşımı, 404, fiyat yok) diğerlerini durdurmaz; hata varsa çıkış kodu 1.

## Bu bölümde yakalanan iki gerçek hata
- **100 kat fiyat:** ilk sürüm her fiyatı Türkçe biçim sandı (nokta = binlik). Oysa JSON-LD fiyatı schema.org biçiminde
  yazar: `"1299.90"` → 129.990,00 TL kaydedildi. Düzeltme: ayraç kuralı + JSON sayıları `Decimal`.
- **Tükenen ürün "fiyat düştü" dedi:** ilk sürüm stok durumuna bakmıyor, fiyatı olmayan teklifi 0 TL sayıyordu.
  Ürün tükenince `↓ %100` ve sahte bir haber çıktı. Düzeltme: `OutOfStock` → kayıt NULL, haber yok.

İkisi de testlere çevrildi (`test_02`, `test_03`, `test_05`, `test_08`, `test_13`).

## Sınırlar
- Fiyatı yalnız sayfaya gömülü yapısal veriden okur; fiyatı JavaScript ile sonradan yükleyen sayfalarda bulamaz.
- Gerçek bir siteyi izleyeceksen önce sitenin kullanım koşullarına bak, `robots.txt`'ye uy ve seyrek sor (günde bir iki kez yeter).
  Birçok mağaza otomatik erişimi yasaklar ya da engeller; resmî bir API varsa onu kullan.
- Para birimi çevirmez; `priceCurrency` farklı olan ürünleri karıştırma.
- Linux'ta denendi; Windows'ta çalıştırılmadı.

## Ödev çözümü (12. bölümün başında)
`odev_grafik.py`: bir ürünün fiyat geçmişini terminalde çubuk grafik olarak çizer. `fiyat_takip.py`'ye dokunmaz.
Çubuğun boyu fiyatın en düşük ile en yüksek arasındaki yerini gösterir; stokta olmayan günler boş satırdır.
```bash
python3 odev_grafik.py termos
python3 odev_grafik.py termos --genislik 16
```
