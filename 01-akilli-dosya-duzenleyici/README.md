# Akıllı Dosya Düzenleyici — dosyalarını kendisi düzenleyen web paneli

Sıfırdan Çalışan Projeler #1 (Mert Geriş AI). **Çalışan, izole** bir Python uygulamasıdır. Başka bir klasörün dosyalarına erişmez; yalnızca bu proje içindeki `demo_workspace` klasörünü düzenler.

## Özellikler

- Gerçek dosyaları türlerine göre kategorilere taşır.
- Önce **önizleme** yapar: hiçbir dosyayı taşımaz.
- Düzenlemeyi yalnızca kullanıcı açıkça onaylarsa çalıştırır.
- **SHA-256** ile içerik bütünlüğünü taşımadan önce ve sonra doğrular.
- Aynı isimde dosya olduğunda var olan dosyanın üzerine yazmaz.
- İşlem günlüğü tutar; uygun olduğunda **geri alma** sunar.
- Sembolik bağlantıları ve gizli dosyaları otomatik işlem dışı tutar.
- İnternet bağımsız ve sadece `127.0.0.1` (yerel bilgisayar) üzerinde çalışır.

## Başlatma (Windows / macOS / Linux)

Python 3.10+ gerekir. **Ek paket gerektirmez.**

```bash
python app.py --seed
python app.py --port 8765
```

Tarayıcıdan `http://127.0.0.1:8765/` adresine gir. Örnek dosyaları oluştur, önizle, uygula, geri al.

## Testler

```bash
python -m unittest -v test_app
```

Testler geçici klasör kullanır ve gerçek kullanıcı belgelerini etkilemez.

## Gerçek veriyle kullanmadan önce

Bu proje bir öğretici **demo**dur. Gerçek verilerle kullanım için ayrıca yedekleme, izinler, büyük dosya ve disk doluluğu testi gerekir. Dosyalarını bu klasöre kopyalamadan önce yedek al.
