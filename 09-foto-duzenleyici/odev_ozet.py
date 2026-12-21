"""9. bölüm ödevinin çözümü: albümdeki her ay için kaç fotoğraf var, toplam kaç MB?
foto_duzen.py'ye dokunmaz; onun uzantı listesini kullanır.
    python3 odev_ozet.py albüm/
"""
import re
import sys
from pathlib import Path

from foto_duzen import UZANTILAR


def ozet(album):
    """{'2024-08': [adet, bayt]}: yalnız YIL/YIL-AY klasörlerindeki fotoğraflar."""
    aylar = {}
    for p in Path(album).glob("*/*/*"):
        if p.suffix.lower() in UZANTILAR and re.fullmatch(r"\d{4}-\d\d", p.parent.name):
            ay = aylar.setdefault(p.parent.name, [0, 0])
            ay[0] += 1
            ay[1] += p.stat().st_size
    return dict(sorted(aylar.items()))


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 1
    aylar = ozet(argv[1])
    for ay, (adet, bayt) in aylar.items():
        print(f"{ay}  {adet:>4} foto  {bayt / 1_000_000:>7.1f} MB")
    print(f"toplam   {sum(a for a, _ in aylar.values()):>4} foto  {sum(b for _, b in aylar.values()) / 1_000_000:>7.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
