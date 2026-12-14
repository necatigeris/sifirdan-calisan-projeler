# Harcama Takipçisi — banka ekstresinden aylık harcama özeti

Sıfırdan Çalışan Projeler #6 (Mert Geriş AI). Ek paket yok: Python 3.10+ standart kütüphanesi + SQLite.

## Çalıştır
```bash
python3 harcama.py ice-aktar ekstre_ekim.csv ekstre_kasim.csv   # ekstreleri veritabanına al
python3 harcama.py ozet 2026-11          # kategori toplamları, çubuk grafik, önceki aya göre değişim
python3 harcama.py diger 2026-11         # hiçbir kurala uymayan işlemler
python3 harcama.py kategorile            # kurallar.json'u değiştirdikten sonra yeniden dağıt
python3 harcama.py rapor 2026-11 rapor.html   # tek dosyalık grafikli HTML rapor
python3 -m unittest -v test_harcama      # 15 test
```

`ekstre_ekim.csv` ve `ekstre_kasim.csv` **sentetik örnek** dosyalardır (gerçek bir hesaba ait değildir);
iki farklı bankanın dışa aktarma biçimini taklit eder:

| Dosya | Kodlama | Ayırıcı | Tutar |
|---|---|---|---|
| ekstre_kasim.csv | Windows Türkçe (cp1254) | `;` | `-1.250,75` |
| ekstre_ekim.csv | UTF-8 (BOM'lu) | `,` | `"-1.102,40"` |

Kendi bankanın CSV'sinde sütun adları `Tarih`, `Açıklama`, `Tutar` değilse `oku()` içinde eşleştir.

## kurallar.json
```json
{
  "Market": ["migros", "bim ", "a101"],
  "Faturalar": ["enerjisa", "igdaş", "netflix"],
  "Sağlık": ["eczane"]
}
```
Açıklamada kelime geçerse o kategori; **ilk uyan kural kazanır**. Hiçbiri uymazsa `Diğer`.
Karşılaştırmada büyük/küçük harf ve i/ı/İ/I farkı yok sayılır (`NETFLIX` Türkçe küçültülünce
`netflıx` olur, `İSTANBUL`.lower() ise `i̇stanbul` — ikisi de kurala uymazdı).

## Nasıl çalışır
1. **Okuma:** önce UTF-8 (BOM'lu da olur), olmazsa cp1254 denenir; ayırıcı ilk satırdan tahmin edilir.
2. **Tutar:** `-1.250,75` → `-125075` kuruş. Para hiçbir yerde float değildir (`0.10 + 0.20` float'ta
   `0.30000000000000004` çıkar). Gösterirken `tl()` yine tam sayıdan biçimlendirir.
3. **Tarih:** `03.11.2026` → `2026-11-03` (3 Kasım). ISO biçimi metin olarak da doğru sıralanır.
4. **Tekrar koruması:** her işlemin `tarih|açıklama|tutar|kaçıncı tekrar` özetinden bir iz çıkar,
   veritabanında `UNIQUE`. Aynı ekstre ikinci kez gelirse eklenmez; aynı gün aynı tutarda iki kahve
   ise iki ayrı işlem olarak kalır.
5. **Özet ve rapor:** giderler kategoriye göre toplanır, önceki ayla karşılaştırılır. HTML raporda
   kategori adları kaçışlı yazılır.

## Videoda bulunan iki gerçek hata
- **Binlik ayırıcı:** ilk sürüm tutarı `float(s.replace(",", "."))` ile okuyordu; `45.000,00`
  `45.000.00` olup `ValueError` verdi ve ekstrenin **hiçbir satırı** alınmadı.
  Çözüm: virgül varsa önce noktaları (binlik) sil, sonra `Decimal` ile kuruşa çevir.
- **Aynı dosyayı iki kez almak:** tekrar koruması yokken Kasım ekstresini iki kez içe aktarmak
  bütün toplamları iki katına çıkardı (kira 37.000 TL). Çözüm: işlem izi + `UNIQUE`.

## Sınırlar
- Kategori kuralları basit kelime eşleşmesidir; yanlış kategoriye düşen işlemi kuralı düzelterek
  ve `kategorile` çalıştırarak düzeltirsin.
- Virgülsüz `1.250` gibi bir tutar ondalık (1,25) okunur; bankanın biçimine bak.
- Aynı işlem iki farklı ekstrede farklı açıklamayla görünürse (ör. önce "provizyon", sonra kesin)
  iki kez sayılabilir.
- Gerçek ekstreni paylaşma: `harcama.db` ve CSV dosyaları kişisel veridir, depoya ekleme.

## Ödevin çözümü (7. bölümün başında)
`odev_butce.py` + `butce.json`: her kategori için aylık limit (tam TL). Ay içinde harcanan limitin %80'ini
geçerse `UYARI`, limiti aşarsa `AŞILDI` yazar. Limitler de kuruşa çevrilir, float kullanılmaz.
```bash
python3 odev_butce.py 2026-11
```
