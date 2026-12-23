"""10. bölüm ödevinin çözümü: bir iş bütün denemelerini tüketince "basarisiz_olunca" komutu bir kez çalışır.
zamanlayici.py'ye dokunmaz; onun tur() ve komutu_calistir() fonksiyonlarını kullanır.
    {"ad": "rapor", ..., "basarisiz_olunca": ["python", "-c", "print('HABER: rapor başarısız')"]}
    python3 odev_haber.py --an "2026-12-21 09:00"     # bak komutunun yerine (örnek: isler_odev.json)
Bildirim botuyla (7. bölüm): "basarisiz_olunca": ["python3", "../07-bildirim-botu/bildirim.py", "gonder"]
"""
import sys
from datetime import datetime

import zamanlayici as z


def tur_ve_haber(an=None, klasor=None):
    """Bir tur atar; bu turda 'başarısız' olan her iş için ikinci komutu bir kez çalıştırır."""
    yarim, eklenen, sonuc = z.tur(an, klasor)
    isler = z.isleri_oku(klasor)
    haberler = []
    for no, ad, deneme, en_cok, cikis, durum, siradaki in sonuc:
        komut = isler.get(ad, {}).get("basarisiz_olunca")
        if durum == "başarısız" and komut:           # durum yalnız bir kez 'başarısız' olur
            kod, cikti = z.komutu_calistir({"komut": komut, "sure_siniri_sn": 30}, klasor or z.KLASOR)
            haberler.append((ad, kod, cikti.strip()))
    return yarim, eklenen, sonuc, haberler


def main(argv):
    an = datetime.strptime(argv[argv.index("--an") + 1], z.BICIM) if "--an" in argv else None
    try:
        yarim, eklenen, sonuc, haberler = tur_ve_haber(an)
    except BlockingIOError as e:
        print(e)
        return 3
    z.yazdir((an or datetime.now()).strftime(z.BICIM), yarim, eklenen, sonuc)
    for ad, kod, cikti in haberler:
        print(f"haber     {ad:<9} çıkış {kod}  {cikti}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
