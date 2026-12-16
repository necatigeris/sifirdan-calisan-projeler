"""B7 ödevinin çözümü: uyarı yoksa sus; yalnız pazartesi haftalık "her şey yolunda" gönder.
Uyarı varsa her gün gönder. bildirim.py'ye dokunmaz, onun fonksiyonlarını kullanır.
    python3 odev_sessiz.py                          # bugün için karar ver, gerekirse gönder
    python3 odev_sessiz.py 2026-12-22 ayarlar.json  # belirli bir gün ve ayar dosyasıyla dene
"""
import sys
from datetime import date

import bildirim

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def gonderilsin_mi(uyari, bugun):
    if uyari:
        return True, f"{uyari} uyarı var, gönder"
    if bugun.weekday() == 0:
        return True, "uyarı yok ama pazartesi: haftalık 'her şey yolunda'"
    return False, "uyarı yok, sessiz kal"


def main(argv):
    bugun = date.fromisoformat(argv[1]) if len(argv) > 1 else date.today()
    ayarlar = bildirim.ayarlari_oku(argv[2] if len(argv) > 2 else "ayarlar.json")
    _, _, uyari = bildirim.ozet_olustur(ayarlar, bugun)
    gonder, neden = gonderilsin_mi(uyari, bugun)
    print(f"{bugun:%d.%m.%Y} {GUNLER[bugun.weekday()]}: {neden}")
    if not gonder:
        return 0
    hata = 0
    for ad, (durum, ayrinti) in bildirim.gonder(ayarlar, bildirim.baglan(), bugun).items():
        print(f"  {ad}: {durum} · {ayrinti}")
        hata += durum == "hata"
    return 1 if hata else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
