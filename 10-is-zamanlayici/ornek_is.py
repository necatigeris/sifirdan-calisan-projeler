"""Zamanlayıcıyı denemek için küçük işler. Gerçek işlerinin yerine geçer.
    python3 ornek_is.py yedek          # notlar/ klasörünü yedekler/ içine zip'ler
    python3 ornek_is.py kararsiz       # ilk iki çalıştırmada bilerek başarısız olur, üçüncüde düzelir
    python3 ornek_is.py takilan        # hiç bitmeyen iş (süre sınırını denemek için)
    python3 ornek_is.py uzun SANIYE    # belirtilen süre çalışır
"""
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path


def yedek():
    kaynak = Path("notlar")
    kaynak.mkdir(exist_ok=True)
    if not any(kaynak.iterdir()):
        (kaynak / "ilk.txt").write_text("deneme notu\n", encoding="utf-8")
    ad = Path("yedekler") / f"notlar-{datetime.now():%Y%m%d-%H%M%S}"
    ad.parent.mkdir(exist_ok=True)
    print("yazıldı:", Path(shutil.make_archive(str(ad), "zip", kaynak)).name)


def kararsiz():
    sayac = Path("kararsiz.sayac")
    n = int(sayac.read_text()) + 1 if sayac.exists() else 1
    sayac.write_text(str(n))
    if n % 3:
        sys.exit(f"{n}. çalıştırma: karşı taraf cevap vermedi (deneme hatası)")
    print(f"{n}. çalıştırma: tamam")


if __name__ == "__main__":
    ne = sys.argv[1] if len(sys.argv) > 1 else ""
    if ne == "yedek":
        yedek()
    elif ne == "kararsiz":
        kararsiz()
    elif ne in ("takilan", "uzun"):
        print("başladım", flush=True)
        time.sleep(3600 if ne == "takilan" else float(sys.argv[2]))
        print("bitti")
    else:
        sys.exit(__doc__)
