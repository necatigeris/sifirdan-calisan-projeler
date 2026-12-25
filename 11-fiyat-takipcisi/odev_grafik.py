"""11. bölüm ödevinin çözümü: fiyat geçmişini terminalde çubuk grafik olarak çizer.
fiyat_takip.py'ye dokunmaz; onun baglan() ve tl() fonksiyonlarını kullanır.
    python3 odev_grafik.py termos
    python3 odev_grafik.py termos --genislik 30
Çubuğun boyu, en düşük ile en yüksek fiyat arasındaki yerini gösterir (en düşük de en az bir kare alır).
"""
import sys

import fiyat_takip as f


def grafik(urun, genislik=40, klasor=None):
    db = f.baglan(klasor)
    try:
        satirlar = db.execute("SELECT zaman, kurus FROM gecmis WHERE urun=? ORDER BY no", (urun,)).fetchall()
    finally:
        db.close()
    if not satirlar:
        return [f"bu ürün için kayıt yok: {urun}"]
    fiyatlar = [k for _, k in satirlar if k is not None]
    en_az, en_cok = (min(fiyatlar), max(fiyatlar)) if fiyatlar else (0, 0)
    cikti = []
    for zaman, kurus in satirlar:
        if kurus is None:
            cikti.append(f"{zaman[:10]}  {'':<{genislik}}  stokta yok")
            continue
        oran = (kurus - en_az) / (en_cok - en_az) if en_cok > en_az else 1
        boy = 1 + round(oran * (genislik - 1))
        isaret = "  ← en düşük" if kurus == en_az and en_cok > en_az else ""
        cikti.append(f"{zaman[:10]}  {'█' * boy:<{genislik}}  {f.tl(kurus):>12}{isaret}")
    return cikti


def main(argv):
    args = [a for a in argv[1:]]
    genislik = 40
    if "--genislik" in args:
        i = args.index("--genislik")
        genislik = max(5, int(args[i + 1]))
        del args[i:i + 2]
    if len(args) != 1:
        print(__doc__)
        return 1
    satirlar = grafik(args[0], genislik)
    print("\n".join(satirlar))
    return 1 if satirlar[0].startswith("bu ürün için kayıt yok") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
