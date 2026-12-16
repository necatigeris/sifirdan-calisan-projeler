# Bildirim Botu — her gün e-posta ya da webhook ile kısa özet

Sıfırdan Çalışan Projeler #7 (Mert Geriş AI). Ek paket yok: Python 3.10+ standart kütüphanesi + SQLite.
Telegram gerekmez: e-posta (SMTP) ve webhook (Discord, Slack ya da kendi sunucun) ile çalışır.

## Çalıştır (gerçek hesap olmadan)
```bash
python3 yerel_alici.py &                 # sahte e-posta sunucusu (8025) + webhook alıcısı (8026), sadece 127.0.0.1
python3 bildirim.py onizle               # özeti ekrana yaz, gönderme
python3 bildirim.py gonder               # webhook + e-posta; gelenler gelen/ klasörüne düşer
python3 bildirim.py gonder               # aynı gün ikinci kez: "bugün zaten gönderildi"
python3 bildirim.py gecmis               # son gönderimler
python3 -m unittest -v test_bildirim     # 15 test
```

`ornek/` klasöründeki log dosyası **sentetik** bir örnektir.

## ayarlar.json
```json
{
  "kaynaklar": [
    {"tur": "disk", "yollar": ["/"], "esik": 90},
    {"tur": "yeni_dosyalar", "klasor": "ornek", "saat": 24},
    {"tur": "log", "dosya": "ornek/uygulama.log", "kelime": "ERROR"},
    {"tur": "hatirlatma", "gun": 3, "liste": {"2026-12-15": "Kira ödemesi"}}
  ],
  "kanallar": [
    {"tur": "webhook", "url_ortam": "BILDIRIM_WEBHOOK", "bicim": "discord"},
    {"tur": "eposta", "sunucu": "smtp.ornek.com", "port": 587, "kullanici": "ben@ornek.com",
     "sifre_ortam": "SMTP_SIFRE", "kimden": "ben@ornek.com", "kime": ["ben@ornek.com"]}
  ]
}
```
- **Kaynaklar:** disk doluluğu, son 24 saatte gelen dosyalar, logdaki `ERROR` satırları, yaklaşan hatırlatmalar.
  Bir kaynak bozulursa (dosya yok vb.) özet yine gider, o satırda "okunamadı" yazar.
- **Kanallar:** `webhook` için `bicim` `discord` (alan `content`) ya da `slack` (alan `text`).
  `eposta` varsayılan olarak STARTTLS kullanır (`"starttls": false` yalnızca yerel deneme için).
- **Gizli bilgiler:** şifreyi ve webhook adresini dosyaya yazma; `sifre_ortam` / `url_ortam` ile
  ortam değişkeninin adını ver: `export SMTP_SIFRE='...'`. Gmail gibi servisler normal şifre yerine
  "uygulama şifresi" ister.

## Nasıl çalışır
1. **Özet:** her kaynak `(başlık, satırlar, uyarı sayısı)` döndürür; konu satırı uyarı sayısını söyler:
   `Günlük özet · 14.12.2026 · 3 uyarı`.
2. **E-posta:** `EmailMessage` + `send_message`. Türkçe konu ve gövde UTF-8 olarak doğru kodlanır.
3. **Webhook:** JSON gövdeli POST, en çok 1900 karakter.
4. **Zaman aşımı ve tekrar:** her istek en çok `zaman_asimi` saniye bekler (varsayılan 10). Geçici hatada
   2 sn, 4 sn bekleyip yeniden dener; 404 gibi kalıcı hatada beklemez.
5. **Günde bir kez:** her başarılı gönderim `bildirim.db`'ye yazılır. Aynı gün aynı kanala ikinci kez
   gönderilmez; hata veren kanal bir sonraki çalıştırmada yeniden denenir. Bir kanalın hatası diğerini durdurmaz.
6. **Çıkış kodu:** herhangi bir kanal hata verirse 1 (cron/systemd hatayı buradan anlar).

## Zamanlama (Linux, cron)
```
0 8-22 * * *  cd /tam/yol/07-bildirim-botu && python3 bildirim.py gonder >> bot.log 2>&1
```
Her saat başı çalışır ama her kanala günde bir kez gönderir; 08:00'de gidemeyen kanal 09:00'da yeniden dener.

## Bu bölümde yakalanan iki gerçek hata
- **Türkçe konu → `UnicodeEncodeError: 'ascii' codec can't encode character`**: ilk sürüm mesajı düz metin olarak
  `smtplib.sendmail()`'e veriyordu; metin ASCII'ye çevrilmeye çalışılınca "Günlük" kelimesindeki "ü" harfinde durdu.
  Düzeltme: `EmailMessage` + `send_message()`.
- **Cevap vermeyen webhook → bot sonsuza kadar bekledi**: `urlopen()` zaman aşımı olmadan çağrılıyordu;
  `timeout 20` ile durdurulana kadar (çıkış kodu 124) bekledi, sıradaki e-posta hiç gitmedi.
  Düzeltme: `timeout=` + tekrar deneme + her kanal için ayrı hata yakalama.
İkisi de testlere çevrildi (`test_06`, `test_09`, `test_10`).

## Sınırlar
- Öğretici bir projedir. `yerel_alici.py` yalnızca deneme içindir: TLS ve kimlik doğrulama yoktur, sadece 127.0.0.1'de dinler.
- "Günde bir kez" kaydı yerel `bildirim.db` dosyasındadır; botu iki ayrı makinede çalıştırırsan iki kez gönderir.
- Disk yüzdesi `shutil.disk_usage` ile hesaplanır; `df` çıktısından bir iki puan farklı olabilir (ayrılmış bloklar).
- Webhook adresi bir şifre gibidir: bilen herkes kanalına mesaj atabilir. Depoya ekleme.

## Ödevin çözümü (8. bölümün başında)
`odev_sessiz.py` + `ayarlar_odev.json`: özetteki uyarı sayısı 0 ise bot susar; yalnız pazartesi haftalık
"her şey yolunda" mesajı gider. Uyarı varsa her gün gönderilir. `bildirim.py` değişmez, onun fonksiyonları kullanılır.
```bash
python3 yerel_alici.py &                               # deneme alıcısı
python3 odev_sessiz.py 2026-12-22 ayarlar_odev.json    # Salı, uyarı yok -> sessiz
python3 odev_sessiz.py 2026-12-21 ayarlar_odev.json    # Pazartesi -> gönderir
```
