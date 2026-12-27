"""12. bölüm ödevinin çözümü: kaynak klasördeki .yedekdisi dosyasına uyan dosya ve klasörler yedeğe girmez.
yedekle.py'ye dokunmaz; onun dosyalari_gez() fonksiyonunu sarar, gerisi aynı.
    python3 odev_yedekdisi.py al KAYNAK DEPO [--an "2026-12-27 09:00"]
.yedekdisi satırları (fnmatch desenleri, # ile yorum):
    *.tmp          adı uyan dosya (her klasörde)
    önbellek/      sonu / olan desen: o adlı klasör ve içindeki her şey
    video/*.mp4    / içeren desen: kaynağa göre yolun tamamıyla karşılaştırılır
"""
import fnmatch
import sys
from pathlib import Path

import yedekle as y

DOSYA = ".yedekdisi"


def desenler(kaynak):
    p = Path(kaynak) / DOSYA
    if not p.exists():
        return []
    satirlar = (s.strip() for s in p.read_text(encoding="utf-8").splitlines())
    return [s for s in satirlar if s and not s.startswith("#")]


def disarida(goreli, liste):
    parcalar = goreli.split("/")
    for d in liste:
        if d.endswith("/"):                                   # klasör deseni
            if any(fnmatch.fnmatchcase(p, d.rstrip("/")) for p in parcalar[:-1]):
                return True
        elif "/" in d:                                        # yol deseni
            if fnmatch.fnmatchcase(goreli, d):
                return True
        elif fnmatch.fnmatchcase(parcalar[-1], d):            # ad deseni
            return True
    return False


_asil = y.dosyalari_gez
ATLANAN = []


def dosyalari_gez(kaynak, depo):
    liste = desenler(kaynak)
    for goreli, yol in _asil(kaynak, depo):
        if liste and disarida(goreli, liste):
            ATLANAN.append(goreli)
            continue
        yield goreli, yol


y.dosyalari_gez = dosyalari_gez

if __name__ == "__main__":
    kod = y.main(sys.argv)
    if ATLANAN:
        print(f"  yedek dışı: {len(ATLANAN)} dosya atlandı ({', '.join(ATLANAN[:3])}{' …' if len(ATLANAN) > 3 else ''})")
    sys.exit(kod)
