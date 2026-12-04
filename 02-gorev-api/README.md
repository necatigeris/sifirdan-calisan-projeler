# Görev API — Python + SQLite ile sıfırdan REST API

Sıfırdan Çalışan Projeler #2 (Mert Geriş AI). Ek paket yok: sadece Python 3.10+ standart kütüphanesi.

## Çalıştır
```bash
python3 app.py          # http://127.0.0.1:8080/  (test paneli)
python3 -m unittest -v  # 13 test
```

## Uç noktalar
| Metot | Yol | Başarılı | Hata |
|---|---|---|---|
| GET | /api/health | 200 | |
| GET | /api/tasks?q=ara | 200 | |
| POST | /api/tasks | 201 (aynı Idempotency-Key ile tekrar: 200) | 400, 413, 415 |
| GET | /api/tasks/{id} | 200 | 404 |
| PATCH | /api/tasks/{id} | 200 | 400, 404 |
| DELETE | /api/tasks/{id} | 204 | 404 |

## Örnek
```bash
curl -X POST localhost:8080/api/tasks -H 'Content-Type: application/json' -d '{"title":"Süt al"}'
```

## Güvenlik notları
- Tüm SQL sorguları parametreli (`?`); kullanıcı girdisi sorguya metin olarak eklenmez.
- Gövde 10 KB ile sınırlı, başlık 200 karakter.
- Sunucu yalnızca 127.0.0.1'i dinler; kimlik doğrulama yok, internete açmadan önce eklenmeli.

## Sınırlar
Öğretici proje: kimlik doğrulama, sayfalama ve hız sınırı yok.
