# Sıfırdan Çalışan Projeler

**Mert Geriş AI** YouTube serisinin kaynak kodları. Her bölümde gerçekten çalışan bir proje sıfırdan yazılır, her adım gerçek çıktıyla çalıştırılır ve testlerle doğrulanır.

- YouTube: https://www.youtube.com/@mertgerisai
- Instagram: https://www.instagram.com/mertgeris.ai/

## Bölümler

| # | Proje | Klasör | Testler |
|---|---|---|---|
| 1 | Dosyalarını kendisi düzenleyen web paneli (SHA-256, geri alma) | [`01-akilli-dosya-duzenleyici`](01-akilli-dosya-duzenleyici) | 13 |
| 2 | Python + SQLite ile sıfırdan REST API (test paneliyle) | [`02-gorev-api`](02-gorev-api) | 13 |
| 3 | Repo Radarı: GitHub'da yükselen projeleri bulan bot | [`03-repo-radar`](03-repo-radar) | 13 |
| 4 | n8n ile onay kapılı otomasyon (insan onayı olmadan gönderim yok) | [`04-n8n-onay-kapisi`](04-n8n-onay-kapisi) | 6 uçtan uca |
| 5 | Site Nöbetçisi: siten çökünce haber veren bot (panel + webhook) | [`05-site-nobetcisi`](05-site-nobetcisi) | 15 |
| 6 | Harcama Takipçisi: banka ekstresinden aylık harcama özeti (kategori kuralları + rapor) | [`06-harcama-takipcisi`](06-harcama-takipcisi) | 15 |
| 7 | Bildirim Botu: her gün e-posta ya da webhook ile kısa özet (günde bir kez, zaman aşımı, tekrar deneme) | [`07-bildirim-botu`](07-bildirim-botu) | 15 |
| 8 | Komut satırından not defteri: SQLite FTS5 tam metin arama (Türkçe arama, etiketler, Markdown'a dışa aktarma) | [`08-not-defteri`](08-not-defteri) | 15 |
| 9 | Fotoğraf Düzenleyici: çekim tarihine (EXIF) göre klasörler, SHA-256 doğrulamalı kopya, geri alma | [`09-foto-duzenleyici`](09-foto-duzenleyici) | 15 |
| 10 | İş Zamanlayıcı: cron ifadesi, SQLite kuyruk, dosya kilidi, artan aralıkla yeniden deneme | [`10-is-zamanlayici`](10-is-zamanlayici) | 15 |
| 11 | Fiyat Takipçisi: JSON-LD'den fiyat, kuruş hesabı, SQLite geçmiş, fiyat düşünce haber (robots.txt'ye uyar) | [`11-fiyat-takipcisi`](11-fiyat-takipcisi) | 15 |
| 12 | Artımlı Yedekleme: yalnız değişeni sakla, SHA-256 içerik adresli depo, geri yükleme, bozulma kontrolü | [`12-artimli-yedekleme`](12-artimli-yedekleme) | 15 |
| 13 | CSV Birleştirici: farklı kodlama, ayraç ve başlıkları tek temiz tabloda birleştir; tekrar ve bozuk satır ayıklama | [`13-csv-birlestirici`](13-csv-birlestirici) | 15 |
| 14 | Ödeme Hatırlatıcı: faturalar ve abonelikler tek listede, ay sonu ve tatil kuralları, takvime eklenen .ics dosyası | [`14-odeme-hatirlatici`](14-odeme-hatirlatici) | 15 |
| 15 | Toplu Dosya Adlandırıcı: kurala göre yeni adlar, önce önizleme, çakışma ve yasak ad denetimi, tek komutla geri al | [`15-toplu-adlandirici`](15-toplu-adlandirici) | 15 |

## Kurulum

1–3. ve 5–15. bölümler ek paket istemez; **Python 3.10+** yeterli. 4. bölüm için ayrıca **Docker** gerekir.

```bash
git clone https://github.com/necatigeris/sifirdan-calisan-projeler
cd sifirdan-calisan-projeler/02-gorev-api
python3 -m unittest -v
python3 app.py
```

Her klasörün kendi README'sinde çalıştırma komutları, nasıl çalıştığı ve sınırları var.

## Not

Bunlar öğretici projelerdir. Gerçek dosyalarında ya da internete açık bir sunucuda kullanmadan önce ilgili README'deki "Sınırlar" bölümünü oku.
