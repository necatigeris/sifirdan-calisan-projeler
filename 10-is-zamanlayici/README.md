# 10. Bölüm — İş Zamanlayıcı (cron ifadesi, kuyruk, kilit, yeniden deneme)

Yedek al, rapor üret, siteyi kontrol et... Tekrarlanan işleri **zamanı gelince** çalıştıran küçük bir zamanlayıcı.
Bilgisayar kapalıyken kaçan işi açılınca telafi eder, aynı işi aynı anda iki kez çalıştırmaz, başarısız olanı
artan aralıklarla yeniden dener ve takılan işi süre sınırında durdurur. Sadece Python standart kütüphanesi + SQLite.

## Çalıştırma
```bash
python3 -m unittest -v test_zamanlayici                 # 15 test, geçici klasörlerde
python3 zamanlayici.py sonraki                          # her işin sıradaki üç zamanı
python3 zamanlayici.py bak --an "2026-12-21 09:00"      # saati elle ver, beklemeden dene
python3 zamanlayici.py durum                            # son çalışmalar
python3 zamanlayici.py cikti 1                          # 1 numaralı çalışmanın yazdıkları
```
`--an` ile denedikten sonra gerçek kullanıma geçmeden `kuyruk.db` dosyasını sil; yoksa ileri bir tarih verdiysen
zamanlayıcı o tarihe kadar yeni iş görmez.

Sürekli çalıştırmak için iki yol var:
```bash
python3 zamanlayici.py dongu                            # açık kaldığı sürece her dakika bakar
* * * * * cd /proje/klasoru && python3 zamanlayici.py bak   # ya da crontab'a tek satır
```

## isler.json
```json
{"ad": "rapor", "zaman": "0 9 * * 1-5", "komut": ["python", "ornek_is.py", "kararsiz"],
 "deneme": 3, "bekle_dk": 5, "sure_siniri_sn": 300}
```
- `zaman`: cron ifadesi — dakika, saat, gün, ay, haftanın günü (0 ve 7 pazar). `*`, `*/15`, `9-17`, `1,15`, `10-20/5` desteklenir.
  Gün ve haftanın günü birlikte yazılırsa cron'daki gibi **biri** yeter.
- `komut`: liste olarak yazılır, kabuktan (shell) geçmez. `python` yazarsan zamanlayıcıyı çalıştıran Python kullanılır.
- `deneme` (3), `bekle_dk` (1), `sure_siniri_sn` (300) isteğe bağlıdır; parantez içindekiler varsayılan.

## Nasıl çalışır?
- **Bakış aralığı:** her turda "şu an hangi iş var?" yerine "**son bakıştan bu yana** hangi işlerin zamanı geçti?" diye sorulur.
  Son bakış zamanı veritabanındadır. Biriken turların yalnız sonuncusu çalışır; 7 günden eskisi telafi edilmez.
- **Kuyruk:** `(ad, planlanan)` çifti tekildir (`UNIQUE`); aynı tur iki kez kuyruğa giremez.
- **Yeniden deneme:** çıkış kodu 0 değilse `bekle_dk` × 1, 2, 4... dakika sonra yeniden denenir; hak bitince `başarısız` olur.
- **Süre sınırı:** `subprocess.run(timeout=...)`; aşan iş durdurulur ve çıkış kodu 124 yazılır.
- **Kilit:** işletim sisteminin dosya kilidi (`flock`, Windows'ta `msvcrt.locking`). Zamanlayıcı nasıl ölürse ölsün kilit açılır.
  Kilit bizdeyken `çalışıyor` görünen kayıt, önceki zamanlayıcı ölünce yarım kalmış demektir; yeniden sıraya alınır.

## Bu bölümde yakalanan iki gerçek hata
- **Kaçan iş sessizce atlandı:** ilk sürüm yalnız içinde bulunulan dakikaya bakıyordu. 03:25'te kapanan, 09:00'da açılan
  bilgisayarda 03:30 yedeği hiç çalışmadı ve hiçbir yerde izi kalmadı. Düzeltme: son bakış zamanı saklanıyor.
- **Ölü kilit:** ilk sürümün kilidi "dosya varsa çalışan var" mantığındaydı. Zamanlayıcı `kill -9` ile ölünce dosya kaldı
  ve sonraki her çalıştırma "başka bir zamanlayıcı çalışıyor" deyip çıktı. Düzeltme: işletim sisteminin dosya kilidi.

İkisi de testlere çevrildi (`test_07`, `test_08`, `test_13`).

## Sınırlar
- Öğretici bir projedir. Sunucuda kritik işler için cron, systemd timer ya da olgun bir iş kuyruğu daha uygundur.
- İşler sırayla çalışır: uzun bir iş arkasındakileri bekletir (kaçırmaz, geciktirir).
- Zamanlayıcı `kill -9` ile ölürse başlattığı alt iş bir süre daha çalışabilir ve iş yeniden denenir. İşlerini
  **iki kez çalışsa da zarar vermeyecek** şekilde yaz.
- Süre sınırı yalnız başlatılan programı durdurur; onun açtığı başka programlar kalabilir.
- Saat dilimi bilgisayarın yerel saatidir. Yaz saati geçişi olan yerlerde atlanan saatteki işler gecikebilir.
- Linux'ta denendi; Windows kilidi kodda var ama bu bölümde Windows'ta çalıştırılmadı.

## Ödev çözümü (11. bölümün başında)
`odev_haber.py`: bir iş bütün denemelerini tüketip `başarısız` olunca `basarisiz_olunca` alanındaki komut **bir kez** çalışır.
`zamanlayici.py`'ye dokunmaz; `bak` yerine kullanılır. Örnek ayar `isler_odev.json` (rapor 2 denemede de başarısız olur).
```bash
cp isler_odev.json isler.json
python3 odev_haber.py --an "2026-12-21 09:00"     # deneme 1/2, yeniden 09:05
python3 odev_haber.py --an "2026-12-21 09:05"     # deneme 2/2 başarısız → haber
```
