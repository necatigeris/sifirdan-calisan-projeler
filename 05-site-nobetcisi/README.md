# Site Nöbetçisi — siten çökünce haber veren Python botu

Sıfırdan Çalışan Projeler #5 (Mert Geriş AI). Ek paket yok: Python 3.10+ standart kütüphanesi + SQLite.

## Çalıştır
```bash
python3 nobetci.py kontrol        # siteler.json'daki her siteyi bir kez yokla
python3 nobetci.py izle 60        # 60 saniyede bir yokla (Ctrl+C ile dur)
python3 nobetci.py panel 8080     # durum sayfası: http://127.0.0.1:8080
python3 -m unittest -v test_nobetci   # 15 test, internete çıkmaz
```

## siteler.json
```json
{
  "webhook": "",
  "zaman_asimi": 5,
  "siteler": [
    {"ad": "Python.org", "url": "https://www.python.org/"},
    {"ad": "Vikipedi (Türkçe adres)", "url": "https://tr.wikipedia.org/wiki/Türkiye"}
  ]
}
```
`webhook` boşsa alarm ekrana yazılır. Doluysa `{"content": ..., "text": ...}` gövdesiyle POST edilir
(Discord ve Slack gelen webhook'ları bu alanlardan birini okur).

## Nasıl çalışır
1. **Yokla:** her adrese bir GET isteği; durum kodu, süre (ms) ve hata metni kaydedilir.
   2xx/3xx başarılı; 4xx/5xx, zaman aşımı, DNS ve SSL hataları başarısız sayılır.
2. **Tek hata alarm değil:** art arda 2 başarısız yoklama (`ESIK`) → "ÇÖKTÜ". Alarm bir kez gider;
   site düzelince bir kez "yeniden ayakta" gider.
3. **Kayıt:** SQLite'ta `yoklama` (her deneme) ve `durum` (her sitenin son hâli) tabloları.
4. **Çalışma oranı:** son 24 saatteki başarılı yoklama yüzdesi ve ortalama cevap süresi.
5. **Panel:** 30 saniyede bir yenilenen basit HTML sayfası; site adları HTML'e kaçışlı yazılır.

## Videoda bulunan iki gerçek hata
- **Türkçe karakterli adres:** `/wiki/Türkiye` gibi bir adres `UnicodeEncodeError` ile tüm nöbetçiyi
  durduruyordu. Çözüm: `guvenli_adres()` yolu tarayıcı gibi yüzde kodlamasına çevirir.
- **HTTP konuşmayan port:** yanlışlıkla SSH portu yazılınca `BadStatusLine` yakalanmıyor, nöbetçi
  çöküyordu. Çözüm: bu hatalar "geçersiz cevap" olarak kaydedilir; ayrıca `tur()` içinde bir sitenin
  hatası diğer sitelerin kontrolünü durdurmaz.

## Her dakika otomatik (cron)
```cron
* * * * *  cd /yol/site-nobetcisi && python3 nobetci.py kontrol >> nobetci.log 2>&1
```

## Sınırlar
- Tek bir yerden yoklar: senin sunucunun interneti giderse her site "çöktü" görünür.
- Sadece "cevap geliyor mu" bakar; sayfanın içeriği doğru mu, ödeme çalışıyor mu bilmez.
- Panelde kimlik doğrulama yok; yalnızca 127.0.0.1'de açılır, internete açmadan önce koruma ekle.
- Başkasının sitesini sık aralıklarla yoklama; kendi sitelerin için kullan.

## Ödevin çözümü (6. bölümün başında)
`odev_sertifika.py`: sertifikanın bitmesine kaç gün kaldığını `ssl` + `getpeercert()["notAfter"]` ile hesaplar,
14 günden az kaldıysa `UYARI` yazar.
```bash
python3 odev_sertifika.py www.python.org github.com
```
