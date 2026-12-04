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

## Kurulum

Hiçbir proje ek paket istemez; **Python 3.10+** yeterli.

```bash
git clone https://github.com/necatigeris/sifirdan-calisan-projeler
cd sifirdan-calisan-projeler/02-gorev-api
python3 -m unittest -v
python3 app.py
```

Her klasörün kendi README'sinde çalıştırma komutları, nasıl çalıştığı ve sınırları var.

## Not

Bunlar öğretici projelerdir. Gerçek dosyalarında ya da internete açık bir sunucuda kullanmadan önce ilgili README'deki "Sınırlar" bölümünü oku.
