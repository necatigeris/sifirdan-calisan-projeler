"""B6 ödevinin çözümü: her kategoriye aylık bütçe limiti; limitin %80'i geçilince uyar.

    python3 odev_butce.py 2026-11      # harcama.db ve butce.json bu klasörde

butce.json (limitler tam TL):  {"Market": 5000, "Faturalar": 4000}
"""
import json
import sys
from pathlib import Path

import harcama

ESIK = 80   # yüzde


def butce_oku(yol="butce.json"):
    """{"Market": 5000} -> {"Market": 500000} kuruş. Limit de float değil, tam sayı."""
    return {k: int(v) * 100 for k, v in json.loads(Path(yol).read_text(encoding="utf-8")).items()}


def kontrol(db, ay, butce, esik=ESIK):
    """[(durum, kategori, harcanan, limit, yüzde)] — en çok dolandan aza."""
    satirlar, _, _ = harcama.ozet(db, ay)
    harcanan = {k: t for k, t, _, _ in satirlar}
    sonuc = []
    for kategori, limit in butce.items():
        t = harcanan.get(kategori, 0)
        yuzde = t * 100 // limit
        durum = "AŞILDI" if t > limit else "UYARI" if yuzde >= esik else "tamam"
        sonuc.append((durum, kategori, t, limit, yuzde))
    return sorted(sonuc, key=lambda r: -r[4])


if __name__ == "__main__":
    ay = sys.argv[1]
    print(f"{ay} bütçe · uyarı eşiği %{ESIK}")
    for durum, kategori, t, limit, yuzde in kontrol(harcama.baglan(), ay, butce_oku()):
        print(f"{durum:<7}{kategori:<10} {harcama.tl(t):>9} / {harcama.tl(limit):>9} TL  %{yuzde}")
