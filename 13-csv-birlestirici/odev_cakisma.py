"""13. bölüm ödevinin çözümü: tekrar eden kişilerde iki dolu ve farklı değer → cakisma.csv.
birlestir.py'ye dokunmaz; onun okuma ve temizleme fonksiyonlarını kullanır, tekrar kuralı aynıdır
(e-posta ya da telefon aynı → aynı kişi, ilk kayıt kalır).
    python3 odev_cakisma.py girdi/* --cikti cakisma.csv
cakisma.csv sütunları: kisi, sutun, ilk_deger, ilk_yer, sonraki_deger, sonraki_yer
"""
import sys

import birlestir as b


def cakismalar(yollar, esleme=None):
    alanlar, zorunlu, tablo = b.esleme_oku(esleme)
    acilan = [b.dosya_ac(y, tablo, zorunlu) for y in yollar]
    dizin, bulunan = {}, []
    for bilgi, okuyucu in acilan:
        for no, kayit, _, hata in b.satirlari_oku(bilgi, okuyucu):
            if hata:
                continue
            kayit["_yer"] = f"{bilgi['dosya']}:{no}"
            anahtarlar = [(t, kayit[a]) for t, a in (("e", "eposta"), ("t", "telefon")) if kayit.get(a)]
            onceki = next((dizin[a] for a in anahtarlar if a in dizin), None)
            if onceki is None:
                onceki = kayit
            else:
                for a in alanlar:
                    ilk, sonra = onceki.get(a, ""), kayit.get(a, "")
                    if ilk and sonra and ilk != sonra:
                        bulunan.append({"kisi": onceki["ad"], "sutun": a, "ilk_deger": ilk, "ilk_yer": onceki["_yer"],
                                        "sonraki_deger": sonra, "sonraki_yer": kayit["_yer"]})
                    elif not ilk and sonra:
                        onceki[a] = sonra
            for t, a in (("e", "eposta"), ("t", "telefon")):
                if onceki.get(a):
                    dizin.setdefault((t, onceki[a]), onceki)
    return bulunan


def main(argv):
    args = list(argv[1:])
    cikti = b.secenek(args, "--cikti", "cakisma.csv")
    if not args:
        print(__doc__)
        return 2
    try:
        bulunan = cakismalar(args)
    except (ValueError, OSError, UnicodeError) as e:
        print(f"HATA: {e}")
        return 1
    for c in bulunan:
        print(f"  {c['kisi']:<15} {c['sutun']:<6} {c['ilk_deger']} ({c['ilk_yer']})  ≠  {c['sonraki_deger']} ({c['sonraki_yer']})")
    b.csv_yaz(cikti, ["kisi", "sutun", "ilk_deger", "ilk_yer", "sonraki_deger", "sonraki_yer"], bulunan)
    print(f"{len(bulunan)} çakışma → {cikti}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
