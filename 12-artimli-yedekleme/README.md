# 12. Bölüm — Artımlı Yedekleme (SHA-256 içerik adresli depo, geri yükleme, bozulma kontrolü)

Bir klasörün yedeğini alan, ama her seferinde her şeyi kopyalamak yerine **yalnız değişen dosyaları** saklayan
küçük bir program. Sadece Python standart kütüphanesi (`hashlib`, `json`, `os`, `pathlib`).

Her dosyanın içeriği depoda bir kez, **SHA-256 özetinin adıyla** durur (`nesne/ab/cdef…`). Her yedek ("görüntü")
yalnızca hangi yolun hangi özete karşılık geldiğini yazan küçük bir JSON dosyasıdır (`goruntu/2026-12-26_0900.json`).
Aynı fotoğrafın iki kopyası tek nesne olur; bir klasörü yeniden adlandırmak depoya bir bayt bile eklemez.

## Çalıştırma
```bash
python3 -m unittest -v test_yedekle                     # 15 test
python3 ornek_uret.py belgeler                          # deneme klasörü (gerçek dosyan yoksa)
python3 yedekle.py al belgeler depo                     # ilk görüntü: her şey depoya
python3 yedekle.py al belgeler depo                     # ikinci: yalnız değişenler
python3 yedekle.py liste depo                           # görüntüler
python3 yedekle.py fark depo                            # son iki görüntü arasında + ~ -
python3 yedekle.py geri depo 2026-12-26_0900 geri       # boş bir klasöre geri yükle
python3 yedekle.py geri depo 2026-12-26_0900 geri2 --yol notlar.txt   # yalnız bir dosyanın eski hâli
python3 yedekle.py dogrula depo                         # her nesneyi yeniden özetle
```
Saati elle vermek için `al ... --an "2026-12-26 09:00"`. Her gece kendiliğinden almak için 10. bölümdeki
zamanlayıcıya ya da crontab'a ekleyebilirsin (depoyu **başka bir diske** koy):
```bash
30 2 * * * python3 ~/yedek/yedekle.py al ~/Belgeler /mnt/harici/depo
```

## Nasıl çalışır?
- **Hızlı kontrol:** bir dosyanın boyutu, değişiklik zamanı (mtime), inode değişim zamanı (ctime) ve inode numarası
  önceki görüntüdekiyle aynıysa içeriği yeniden okunmaz. ctime'ı kullanıcı programları geri alamaz (`touch -r` bile yeniler),
  bu yüzden "tarihi korunmuş" bir değişiklik de yakalanır. Dört bilgiden biri değiştiyse dosya yeniden özetlenir.
- **Nesneyi yazmak:** önce `.part` dosyasına yazılır, yazılırken özetlenir, diske indirilir (`fsync`), sonra `os.replace` ile
  gerçek adını alır. Yarıda kalan bir yazma asla "zaten var" sayılmaz.
- **Görüntü ya tam vardır ya hiç yoktur:** bir dosya bile yedeklenemezse (disk doldu, okunamadı) görüntü yazılmaz,
  çıkış kodu 1. Depoya tam yazılmış nesneler kalır; tekrar çalıştırınca kaldığı yerden devam eder.
- **Geri yükleme:** yalnız boş bir klasöre. Her nesne yazılırken yeniden özetlenir; özeti tutmayan (bozuk) ya da eksik
  nesne yazılmaz, raporlanır, diğer dosyalar yine yazılır. İzin ve değişiklik zamanı geri konur. `../` içeren yollar reddedilir.
- **Doğrulama:** görüntülerin kullandığı her nesne okunup özetlenir; bozuk ya da eksik olan, hangi görüntüde hangi
  dosyaya ait olduğuyla birlikte yazılır.
- Sembolik bağlantılar ve özel dosyalar atlanır (ekrana yazılır); depo kaynak klasörün içindeyse kendini yedeklemez.

## Bu bölümde yakalanan iki gerçek hata
- **Tarihi korunan değişiklik görülmedi:** ilk sürüm yalnız boyut + değişiklik zamanına bakıyordu. Fatura dosyasında
  `1.250,00` → `1.750,00` (boyut aynı) yapılıp tarih geri konunca (`touch -d`) "değişen 0" dedi; yedekteki fatura eskisi kaldı.
  Düzeltme: hızlı kontrole ctime ve inode eklendi.
- **Yarım nesne "var" sayıldı:** ilk sürüm nesneyi doğrudan son adına yazıyordu. Dosya boyutu sınırıyla (disk dolması gibi)
  yazma yarıda kesilince 1 MB'lık yarım nesne kaldı; sonraki yedek "zaten var" deyip geçti, geri yüklenen video 3 MB yerine
  1 MB çıktı ve ilk sürümün `dogrula` komutu yalnız dosyanın varlığına baktığı için "hepsi sağlam" dedi.
  Düzeltme: `.part` + özet + `os.replace`, geri yüklerken ve doğrularken içerik yeniden özetlenir.

İkisi de testlere çevrildi (`test_04`, `test_09`, `test_11`, `test_14`).

## Sınırlar
- Sıkıştırma ve şifreleme yok: depo, dosyaların düz kopyalarıdır. Depoyu başkasının eline geçebilecek bir yere koyma.
- Eski görüntüleri ve kullanılmayan nesneleri silen bir komut yok; depo yalnız büyür.
- Büyük bir dosyanın küçük bir kısmı değişse bile dosyanın tamamı yeniden saklanır (parça parça saklamaz).
- Bir yedek, aynı diskte durduğu sürece disk arızasına karşı korumaz: depoyu harici bir diske ya da başka bir bilgisayara koy.
- Sahiplik (chown), ACL ve boş klasörler geri yüklenmez. Linux'ta denendi; Windows'ta çalıştırılmadı.

## Ödev çözümü (13. bölümün başında gösterildi)
`odev_yedekdisi.py`: kaynak klasördeki `.yedekdisi` dosyasına uyan dosya ve klasörler yedeğe girmez. `yedekle.py`'ye
dokunmaz; onun `dosyalari_gez()` fonksiyonunu sarar, `al` dışındaki komutlar aynıdır.
```bash
printf '# yedeğe girmesin\n*.tmp\nönbellek/\n' > belgeler/.yedekdisi
python3 odev_yedekdisi.py al belgeler depo
#   yedek dışı: 3 dosya atlandı (taslak.tmp, fotograflar/önbellek/kucuk_001.jpg, önbellek/sayfa.bin)
```
Desenler `fnmatch` ile: `*.tmp` her klasörde adı uyan dosya, sonu `/` olan `önbellek/` o adlı klasörün tamamı,
`/` içeren `video/*.mp4` kaynağa göre yolun tamamı.
