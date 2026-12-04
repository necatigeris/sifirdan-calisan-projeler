# Onay Kapılı Otomasyon — n8n ile insan onayı olmadan hiçbir şey göndermeyen akış

Sıfırdan Çalışan Projeler #4 (Mert Geriş AI).

```
Form ─► Doğrula ─► Duruma göre ─┬─ geçerli ─► 202 · Onay iste ─► İnsan onayını bekle ─► Onaylandı mı? ─┬─ evet ─► Gönder
                                │                                                                       └─ hayır ─► Reddedildi raporu
                                ├─ hata ────► Hata raporu ─► 400
                                └─ tekrar ──► 200 · Zaten işlendi
```

## Dosyalar
| Dosya | Ne işe yarar |
|---|---|
| `onay_kapisi.json` | n8n akışı (içe aktar) |
| `dogrula.js` | Akıştaki "Doğrula" düğümünün kodu (okumak için; aynısı JSON'un içinde) |
| `alici.py` | Yerel test alıcısı: "gönderilen" her şeyi kaydeder. Gerçek dış servis yok. |
| `docker-compose.yml` | n8n + alıcı, yalnızca 127.0.0.1 |
| `test_akis.py` | 6 uçtan uca test (gerçek HTTP, gerçek onay linkleri) |

## Kurulum
Docker ve Python 3.10+ gerekir.

```bash
docker compose up -d
# Tarayıcı: http://127.0.0.1:5679 → hesap oluştur
# Workflows → Import from File → onay_kapisi.json → Publish (yayınla)
python3 -m unittest -v test_akis
```

## Ne kontrol ediliyor
- Onay verilmeden hiçbir içerik gönderilmez: akış onay linki gelene kadar bekler (en fazla 24 saat).
- Onaylanan içerik bir kez gönderilir; reddedilen raporlanır.
- Eksik/bozuk alan ve yasaklı ifade (şifre, kredi kartı, IBAN) hata dalına düşer, 400 döner.
- Aynı `id` ikinci kez gelirse işlenmez (akış yayındayken kalıcı tekrar listesi).

## Geliştirirken çıkan iki gerçek hata
1. **Onay linki 401 verdi:** n8n'in devam linkinde zaten `?signature=…` var; sonuna `?karar=onay` eklemek linki bozdu. Doğrusu `&karar=onay`.
2. **"IBAN" filtreden geçti:** Türkçe küçültmede `I` → `ı` olur, metin `ıban`a döner. Karşılaştırmadan önce `ı` → `i` yapıldı.

## Sınırlar
Öğretici projedir. Onay linkini bilen herkes onay verebilir; gerçek kullanımda linki yalnızca yetkili kişiye gönder ve n8n'i internete açacaksan HTTPS + kimlik doğrulama kullan.
