# Repo Radarı — GitHub'da yükselen yeni projeleri bulan Python botu

Sıfırdan Çalışan Projeler #3 (Mert Geriş AI). Ek paket yok: Python 3.10+ standart kütüphanesi.

## Çalıştır
```bash
python3 radar.py scan                 # son 7 günde açılmış, 50+ yıldızlı depoları çek
python3 radar.py digest --limit 10    # henüz raporlanmamış en hızlı 10 depo
python3 -m unittest -v                # 13 test, ağa çıkmaz
```

## Nasıl çalışır
1. GitHub arama API'si: `created:>=TARİH stars:>=50`, yıldıza göre sıralı, en fazla 100 sonuç.
2. Filtre: ad, açıklama veya konu etiketinde `BLOCK_WORDS` geçen depolar elenir.
3. Yıldız hızı = yıldız ÷ yaş (gün). Bir günden genç depo bir gün sayılır.
4. SQLite: her depo bir kez kaydedilir, sonraki taramalarda yıldızı güncellenir.
5. Özet: raporlanan depo işaretlenir, bir daha gelmez.

## Hız sınırı
Kimliksiz erişimde arama dakikada 10 istek. 403/429 gelirse `Retry-After` ya da
`X-RateLimit-Reset` kadar (+2 sn pay) beklenir; en fazla 3 deneme yapılır. Bekleme 2 dakikadan
uzunsa hiçbir şey kaydetmeden çıkar (kod 2).
Daha yüksek sınır için: `export GITHUB_TOKEN=...` (yalnızca okuma izni yeterli).

## Her sabah otomatik (cron)
```cron
30 7 * * *  cd /yol/repo-radar && python3 radar.py scan && python3 radar.py digest >> ozet.txt
```

## Sınırlar
- Yıldız hızı popülerliği ölçer, kaliteyi değil; yıldızlar satın alınmış olabilir.
- Arama API'si en fazla 100 sonuç döndürür; daha fazlası için sayfalama gerekir.
- Filtre basit bir kelime listesidir, her uygunsuz içeriği yakalamaz.
