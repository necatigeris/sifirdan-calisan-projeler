# 8. Bölüm — Komut satırından not defteri (SQLite FTS5 tam metin arama)

Terminalden not al, `#etiket` ekle, binlerce not arasında anında ara. Türkçe harfleri yazmasan da bulur
("toplanti" → "Toplantı"), kelimenin ekli hâlini de bulur ("toplantı" → "toplantısı"), başlıkta geçen notu öne alır.
Sadece Python standart kütüphanesi + SQLite (FTS5, Python ile gelen SQLite'ta hazır).

## Çalıştırma
```bash
python3 -m unittest -v test_notlar        # 15 test, geçici veritabanıyla
export NOTLAR_DB=notlar.db                # yoksa ~/.notlar.db kullanılır
python3 notlar.py ekle "Pazartesi toplantısı
Bütçe ve yeni ofis konuşuldu #iş"
python3 notlar.py ekle - -e fikir < uzun_not.txt
python3 notlar.py ara toplanti
python3 notlar.py ara "fatura son" -e ev
python3 notlar.py liste -e iş
python3 notlar.py goster 1
python3 notlar.py duzenle 1 "yeni metin"
python3 notlar.py etiketler
python3 notlar.py disa-aktar yedek/       # her not bir .md dosyası (front matter ile)
python3 notlar.py yeniden-dizinle         # arama dizinini notlardan baştan kur
```
Kısayol için: `alias n="python3 ~/sifirdan-calisan-projeler/08-not-defteri/notlar.py"` → `n ara fatura`.

## Nasıl çalışır?
- `notlar` tablosu asıl veriyi tutar; `dizin` bir **FTS5** sanal tablosudur (başlık, gövde, etiket).
- Dizine metnin **sade** hâli yazılır: `İ I ı → i`, `ş → s`, `ç → c`, `ğ → g`, `ö → o`, `ü → u`, küçük harf.
  Her karakter yine tek karakter kalır; bu sayede eşleşen yer orijinal metinde de bulunup `[köşeli parantez]` ile gösterilir.
- Kullanıcının yazdığı arama metni doğrudan `MATCH`'e verilmez: kelimelere ayrılır, her kelime tırnağa alınır
  ve sonuna `*` eklenir → `"ali"* AND "nin"*`. Böylece `'`, `-`, `+`, `?` gibi işaretler FTS5 sorgu dili sanılmaz
  ve Türkçe ekler sorun olmaz.
- Sıralama `bm25(dizin, 10.0, 1.0, 5.0)`: başlıkta geçen kelime gövdedekinden 10 kat ağır.
- Ekleme, düzenleme ve silme `notlar` ile `dizin`i **aynı işlemde** (`with db:`) günceller.

## Bu bölümde yakalanan iki gerçek hata
- **Arama metni doğrudan MATCH'e verildi**: `ara "Ali'nin"` → `sqlite3.OperationalError: fts5: syntax error near "'"`,
  `ara e-posta` → `no such column: posta` (FTS5, `-`'yi sütun filtresi sanıyor). Üstelik ön ek araması olmadığı için
  "toplantı" araması "Toplantısı"nı bulmadı. Düzeltme: `sorgu_kur()`.
- **Düzenlenen not aramada eski hâliyle kaldı**: ilk sürümde `duzenle` notu güncelliyor ama dizini güncellemiyordu;
  yeni şifre aranınca 0 sonuç, eski şifre aranınca not çıkıyordu. Düzeltme: aynı işlemde `_dizinle()`;
  eski sürümle yazılmış veritabanı için `yeniden-dizinle`.
İkisi de testlere çevrildi (`test_06`–`test_11`).

## Sınırlar
- Öğretici bir projedir. Notlar şifrelenmez: `~/.notlar.db` dosyasını okuyabilen herkes notlarını okur.
  Şifre gibi gizli bilgiler için bir parola yöneticisi kullan.
- Sadeleştirme yüzünden "kır" ile "kir" aynı aranır; çoğu not için sorun olmaz ama tam eşleşme gerekiyorsa farkı bil.
- Kelime ortasından arama yoktur ("plan" araması "haftalıkplan"ı bulmaz); FTS5 kelime başından eşleştirir.
- Tek kullanıcı ve tek bilgisayar içindir; eşitleme (senkron) yok. Yedek için `disa-aktar`.

## Ödevin çözümü (9. bölümün başında)
`odev_son.py`: `ara` komutuna `--son N` seçeneği; yalnız son N günde eklenen ya da düzenlenen notlar gelir.
`notlar.py` değişmez; onun güvenli sorgusu (`sorgu_kur`) kullanılır, `guncelleme` sütunu ISO metni olduğu için
`>=` ile doğrudan karşılaştırılır.
```bash
python3 odev_son.py ara fatura --son 7
python3 odev_son.py ara fatura --son 30 -e ev
```
