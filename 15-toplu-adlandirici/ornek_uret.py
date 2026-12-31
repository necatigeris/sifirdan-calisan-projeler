"""Deneme klasörleri üretir (gerçek dosyalarına dokunmadan denemek için).
    python3 ornek_uret.py [hedef]      # varsayılan: bu klasör
tatil/     9 dosya: IMG_1 … IMG_12 (doğal sıra denemesi), Türkçe harfli ve boşluklu adlar, bir not dosyası
sayfalar/  sayfa_1.txt … sayfa_3.txt (numarayı bir kaydırma denemesi)
karisik/   Rapor.TXT ve rapor.txt (büyük/küçük harf ayrımı yapmayan sistemde aynı ad) + Özet.txt
Değiştirilme tarihleri sabittir (Temmuz 2026, öğlen), böylece {tarih} her çalıştırmada aynı çıkar.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

TATIL = [("IMG_1.jpg", 14), ("IMG_2.jpg", 14), ("IMG_3.jpg", 15), ("IMG_10.jpg", 16), ("IMG_11.jpg", 16),
         ("IMG_12.jpg", 17), ("Kapadokya Gezisi.JPG", 18), ("Şelale (2).jpg", 18), ("notlar.txt", 20)]


def yaz(yol, icerik, gun, saat=12):
    yol.write_text(icerik, encoding="utf-8")
    t = datetime(2026, 7, gun, saat, 0).timestamp()
    os.utime(yol, (t, t))


def uret(hedef):
    hedef = Path(hedef)
    for ad in ("tatil", "sayfalar", "karisik"):
        (hedef / ad).mkdir(parents=True, exist_ok=True)
    for i, (ad, gun) in enumerate(TATIL):
        yaz(hedef / "tatil" / ad, f"{ad} içeriği\n", gun, 9 + i)
    for n in (1, 2, 3):
        yaz(hedef / "sayfalar" / f"sayfa_{n}.txt", f"{n}. sayfa\n", 21)
    yaz(hedef / "karisik" / "Rapor.TXT", "Windows'tan gelen rapor\n", 22)
    yaz(hedef / "karisik" / "rapor.txt", "Linux'ta yazılan rapor\n", 22)
    yaz(hedef / "karisik" / "Özet.txt", "özet\n", 22)
    return hedef


if __name__ == "__main__":
    h = uret(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent)
    print(f"deneme klasörleri hazır: {h}/tatil, {h}/sayfalar, {h}/karisik")
