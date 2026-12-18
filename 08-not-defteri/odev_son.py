"""B8 ödevinin çözümü: ara komutuna --son N (yalnız son N günde eklenen ya da düzenlenen notlar).
notlar.py'ye dokunmaz; onun güvenli arama sorgusunu (sorgu_kur) ve seçenek ayırıcısını kullanır.
    python3 odev_son.py ara fatura --son 7
    python3 odev_son.py ara fatura --son 7 -e ev
"""
import sys
from datetime import datetime, timedelta

import notlar


def ara_son(db, metin, gun, etiket=None, sinir=10):
    sorgu = notlar.sorgu_kur(metin)
    if not sorgu:
        return []
    sinir_tarih = (datetime.now() - timedelta(days=gun)).isoformat(timespec="seconds")
    sql = """SELECT n.id, n.baslik, n.govde, n.guncelleme
             FROM dizin JOIN notlar n ON n.id = dizin.rowid
             WHERE dizin MATCH ? AND n.guncelleme >= ?"""   # ISO tarih metni sırayla karşılaştırılabilir
    arg = [sorgu, sinir_tarih]
    if etiket:
        sql += " AND n.id IN (SELECT not_id FROM etiketler WHERE ad=?)"
        arg.append(notlar.kucuk(etiket.lstrip("#")))
    sql += " ORDER BY bm25(dizin, 10.0, 1.0, 5.0) LIMIT ?"
    return db.execute(sql, arg + [sinir]).fetchall()


def main(argv):
    gun, argv = notlar._secenek(argv[1:], "--son")
    etiket, argv = notlar._secenek(argv, "-e")
    if len(argv) < 2 or argv[0] != "ara" or not gun:
        print(__doc__)
        return 1
    metin = " ".join(argv[1:])
    sonuc = ara_son(notlar.baglan(), metin, int(gun[0]), etiket[0] if etiket else None)
    for not_id, baslik, govde, zaman in sonuc:
        print(f"#{not_id:<3} {zaman[:10]}  {baslik}")
    print(f"{len(sonuc)} sonuç (son {gun[0]} gün)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
