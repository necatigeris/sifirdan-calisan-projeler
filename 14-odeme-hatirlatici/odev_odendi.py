"""14. bölüm ödevinin çözümü: odendi AD TARİH → odenenler.json; yaklaşanlarda ödenenler işaretli görünür.
hatirlatici.py'ye dokunmaz; onun okuma, tarih ve dosya yazma fonksiyonlarını kullanır.
    python3 odev_odendi.py odendi "Kira" 2027-01-04
    python3 odev_odendi.py yaklasan --gun 30
TARİH ödeme günü ya da asıl tarih olabilir. Kayıt asıl tarihle tutulur: tatil listesi ya da iş günü kuralı
değişip ödeme günü kaysa bile aynı ödeme eşleşir.
Seçenekler: --dosya, --tatil, --an (hatirlatici.py ile aynı), --odenen odenenler.json
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import hatirlatici as h


def odenenleri_oku(yol):
    yol = Path(yol)
    if not yol.exists():
        return set()
    return {(k["ad"], k["asil"]) for k in json.loads(yol.read_text(encoding="utf-8"))["odenenler"]}


def odendi_isaretle(odemeler, tatil, ad, gun, yol):
    o = next((x for x in odemeler if x["ad"].casefold() == ad.casefold()), None)
    if o is None:
        raise ValueError(f"ödeme bulunamadı: {ad!r}")
    bulunan = [(g, asil) for g, asil, _ in h.tarihler([o], gun - timedelta(days=40), gun + timedelta(days=40), tatil)
               if gun in (g, asil)]
    if not bulunan:
        raise ValueError(f"{o['ad']}: {gun:%d.%m.%Y} bir ödeme günü değil")
    g, asil = bulunan[0]
    kayitlar = odenenleri_oku(yol) | {(o["ad"], asil.isoformat())}
    veri = {"odenenler": [{"ad": a, "asil": t} for a, t in sorted(kayitlar)]}
    h.dosya_yaz(yol, json.dumps(veri, ensure_ascii=False, indent=2) + "\n")
    return o, g, asil


def main(argv):
    komut, args = (argv[1], list(argv[2:])) if len(argv) > 1 else ("", [])
    yol = h.secenek(args, "--dosya", str(h.KLASOR / "odemeler.json"))
    tatil_yol = h.secenek(args, "--tatil", str(h.KLASOR / "tatiller.json"))
    odenen_yol = h.secenek(args, "--odenen", str(h.KLASOR / "odenenler.json"))
    an = h.secenek(args, "--an")
    bugun = date.fromisoformat(an) if an else date.today()
    try:
        odemeler = h.odemeleri_oku(yol)
        tatil = h.tatilleri_oku(tatil_yol, range(bugun.year - 1, bugun.year + 3))
        if komut == "odendi" and len(args) == 2:
            o, g, asil = odendi_isaretle(odemeler, tatil, args[0], date.fromisoformat(args[1]), odenen_yol)
            ek = f" (asıl {asil:%d.%m.%Y})" if g != asil else ""
            print(f"✓ {o['ad']} {g:%d.%m.%Y}{ek} ödendi olarak kaydedildi")
            return 0
        if komut == "yaklasan":
            gun = int(h.secenek(args, "--gun", "30"))
            odenen = odenenleri_oku(odenen_yol)
            liste = h.tarihler(odemeler, bugun, bugun + timedelta(days=gun - 1), tatil)
            print(f"Önümüzdeki {gun} gün: {len(liste)} ödeme")
            toplam = odendi = 0
            for g, asil, o in liste:
                isaret = (o["ad"], asil.isoformat()) in odenen
                toplam += o["tutar"]
                odendi += o["tutar"] if isaret else 0
                print(f"  {'✓' if isaret else ' '} {g:%d.%m.%Y} {h.GUNLER[g.weekday()]}  {o['ad']:<14} "
                      f"{h.tl(o['tutar']):>13}  {h.neden(g, asil, tatil)}".rstrip())
            print(f"  toplam {h.tl(toplam)} · ödenen {h.tl(odendi)} · kalan {h.tl(toplam - odendi)}")
            return 0
    except (ValueError, OSError, KeyError) as e:
        print(f"HATA: {e}")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
