"""Denemek için örnek bir "belgeler" klasörü üretir. Gerçek dosyan yoksa bununla dene.
    python3 ornek_uret.py belgeler
Fotoğraf ve video dosyalarının içeriği rastgele baytlardır (gerçek görüntü değil); yedekleme için fark etmez.
Aynı tohum her seferinde aynı baytları üretir, yani özetler her bilgisayarda aynı çıkar.
"""
import random
import sys
from pathlib import Path

METINLER = {
    "notlar.txt": "Alışveriş: süt, ekmek, zeytin\nPazartesi: diş hekimi 10:30\n",
    "faturalar/elektrik_kasim.csv": "tarih;tutar\n2026-11-05;1.250,00\n",
    "faturalar/su_kasim.csv": "tarih;tutar\n2026-11-07;318,40\n",
    "proje/rapor.md": "# Aylık rapor\n\nKasım ayında üç iş bitti.\n",
}
IKILI = {  # yol: (tohum, bayt)
    "fotograflar/tatil_001.jpg": (1, 1_200_000),
    "fotograflar/tatil_002.jpg": (2, 900_000),
    "video/dogum_gunu.mp4": (3, 3_000_000),
}


def uret(klasor):
    klasor = Path(klasor)
    for yol, metin in METINLER.items():
        (klasor / yol).parent.mkdir(parents=True, exist_ok=True)
        (klasor / yol).write_text(metin, encoding="utf-8")
    for yol, (tohum, n) in IKILI.items():
        (klasor / yol).parent.mkdir(parents=True, exist_ok=True)
        (klasor / yol).write_bytes(random.Random(tohum).randbytes(n))
    # aynı fotoğrafın ikinci kopyası: depoda bir kez saklanmalı
    (klasor / "indirilenler").mkdir(exist_ok=True)
    (klasor / "indirilenler" / "IMG_tatil.jpg").write_bytes((klasor / "fotograflar/tatil_001.jpg").read_bytes())
    return sorted(p.relative_to(klasor).as_posix() for p in klasor.rglob("*") if p.is_file())


if __name__ == "__main__":
    for x in uret(sys.argv[1] if len(sys.argv) > 1 else "belgeler"):
        print(x)
