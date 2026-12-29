"""Ödeme hatırlatıcı: faturalar ve abonelikler tek listede, yaklaşanlar, aylık toplam ve takvime eklenen .ics dosyası.

Sadece Python standart kütüphanesi. Ödemeler JSON ya da CSV dosyasında; her biri aylık, 3 ayda bir ya da yıllık.
Ay sonu kuralı: o ayda o gün yoksa ayın son günü (31 → 28 Şubat, 30 Nisan); her tarih başlangıçtan yeniden
hesaplanır, bir öncekine "1 ay" eklenmez. Hafta sonu ya da tatile denk gelen ödeme, isteğe göre önceki ya da
sonraki iş gününe kayar. Tutarlar kuruş (tam sayı) olarak toplanır.
Kullanım:
    python3 hatirlatici.py yaklasan [--gun 30]                 # önümüzdeki N gün
    python3 hatirlatici.py ay 2027-02                          # o ayın ödemeleri ve toplamı
    python3 hatirlatici.py tarihler "Kredi kartı" [--adet 6]   # bir ödemenin sıradaki tarihleri
    python3 hatirlatici.py ics --cikti odemeler.ics [--ay 12]  # takvime eklenecek dosya (RFC 5545)
Seçenekler: --dosya odemeler.json|.csv, --tatil tatiller.json, --an 2026-12-29 (bugünü elle ver)
"""
import calendar
import csv
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
ADIM = {"aylik": 1, "3aylik": 3, "yillik": 12}
TEKRAR_AD = {"aylik": "aylık", "3aylik": "3 ayda bir", "yillik": "yıllık"}
GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


# ---------- tutar ----------
def kurus(metin):
    """'17.500,00' → 1750000, '229,99' → 22999, '449,9' → 44990, '1299.90' → 129990. Kuruş tam sayıdır."""
    s = metin.strip().replace(" ", "").replace("TL", "").replace("₺", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") == 1 and len(s.split(".")[1]) == 3:
        s = s.replace(".", "")                                  # '1.250' binlik
    if not re.fullmatch(r"\d+(\.\d{1,2})?", s):
        raise ValueError(f"tutar anlaşılmadı: {metin!r}")
    tam, _, kesir = s.partition(".")
    return int(tam) * 100 + int((kesir + "00")[:2])


def tl(k):
    tam, kr = divmod(k, 100)
    return f"{tam:,}".replace(",", ".") + f",{kr:02d} TL"


# ---------- dosyalar ----------
def odeme_dogrula(o, sira):
    ad = str(o.get("ad", "")).strip()
    if not ad:
        raise ValueError(f"{sira}. ödemenin adı yok")
    tekrar = o.get("tekrar", "")
    if tekrar not in ADIM:
        raise ValueError(f"{ad}: tekrar {tekrar!r} anlaşılmadı (aylik, 3aylik, yillik)")
    gun = int(o.get("gun") or 0)
    if not 1 <= gun <= 31:
        raise ValueError(f"{ad}: gün 1-31 arası olmalı, {o.get('gun')!r} verildi")
    is_gunu = o.get("is_gunu") or None
    if is_gunu not in (None, "onceki", "sonraki"):
        raise ValueError(f"{ad}: is_gunu {is_gunu!r} anlaşılmadı (onceki, sonraki ya da boş)")
    if tekrar == "aylik":
        bas = None
    else:                                                       # yıllık ve 3 aylıkta ilk ay gerekir
        bas = str(o.get("ilk_ay", "")).strip()
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", bas):
            raise ValueError(f"{ad}: ilk_ay YYYY-AA olmalı, {o.get('ilk_ay')!r} verildi")
    t = o.get("tutar", "")
    return {"ad": ad, "tutar": t if isinstance(t, int) else kurus(str(t)), "tekrar": tekrar, "gun": gun,
            "ilk_ay": bas, "is_gunu": is_gunu, "hatirlat": int(o.get("hatirlat") or 2)}


def odemeleri_oku(yol):
    yol = Path(yol)
    if yol.suffix.lower() == ".csv":
        metin = yol.read_text(encoding="utf-8-sig")
        ham = list(csv.DictReader(metin.splitlines(), delimiter=";" if ";" in metin.split("\n")[0] else ","))
    else:
        ham = json.loads(yol.read_text(encoding="utf-8"))["odemeler"]
    return [odeme_dogrula(o, i) for i, o in enumerate(ham, 1)]


def tatilleri_oku(yol, yillar):
    """Her yıl aynı olan tatiller (AA-GG) + tek tek verilen tarihler (bayramlar her yıl değişir)."""
    if not yol or not Path(yol).exists():
        return {}
    veri = json.loads(Path(yol).read_text(encoding="utf-8"))
    tatil = {}
    for y in yillar:
        for aagg, ad in veri.get("her_yil", {}).items():
            a, g = map(int, aagg.split("-"))
            tatil[date(y, a, g)] = ad
    for t, ad in veri.get("tarihler", {}).items():
        tatil[date.fromisoformat(t)] = ad
    return tatil


# ---------- tarih kuralları ----------
def ay_ekle(yil, ay, n):
    k = yil * 12 + ay - 1 + n
    return k // 12, k % 12 + 1


def gunu_yerlestir(yil, ay, gun):
    """O ayda o gün yoksa ayın son günü: 31 → 28/29 Şubat, 30 Nisan."""
    return date(yil, ay, min(gun, calendar.monthrange(yil, ay)[1]))


def is_gunune_kaydir(d, yon, tatil):
    """Hafta sonu ya da tatilse önceki/sonraki iş günü. yon None ise olduğu gibi."""
    if yon is None:
        return d
    adim = timedelta(days=-1 if yon == "onceki" else 1)
    while d.weekday() >= 5 or d in tatil:
        d += adim
    return d


def asil_tarihler(o, bas, bit):
    """bas..bit civarına düşen asıl (kaydırılmamış) tarihler. Her biri başlangıç ayından yeniden hesaplanır:
    k. ödeme = ilk ay + k × adım, gün = min(gün, ayın son günü). Bir öncekine "1 ay" eklenmez."""
    adim = ADIM[o["tekrar"]]
    alt, ust = bas - timedelta(days=7), bit + timedelta(days=7)      # kaydırılan gün sınırı aşabilir
    y0, a0 = map(int, o["ilk_ay"].split("-")) if o["ilk_ay"] else (alt.year, alt.month)
    k = max(0, ((alt.year - y0) * 12 + alt.month - a0) // adim)
    while True:
        d = gunu_yerlestir(*ay_ekle(y0, a0, k * adim), o["gun"])
        if d > ust:
            return
        if d >= alt:
            yield d
        k += 1


def tarihler(odemeler, bas, bit, tatil):
    """[(ödeme günü, asıl tarih, ödeme)] — kaydırılmış gün bas..bit içindeyse, tarihe göre sıralı."""
    sonuc = []
    for o in odemeler:
        for asil in asil_tarihler(o, bas, bit):
            g = is_gunune_kaydir(asil, o["is_gunu"], tatil)
            if bas <= g <= bit:
                sonuc.append((g, asil, o))
    return sorted(sonuc, key=lambda x: (x[0], x[2]["ad"]))


def neden(g, asil, tatil):
    if g == asil:
        return ""
    sebep = tatil.get(asil) or ("Cumartesi" if asil.weekday() == 5 else "Pazar")
    return f"(asıl {asil:%d.%m} {sebep})"


# ---------- takvim dosyası (RFC 5545) ----------
def ics_kacis(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def katla(satir):
    """75 okteti geçen satırı katlar: devam satırı boşlukla başlar. UTF-8 karakter ortadan bölünmez."""
    parcalar, cur, sinir = [], b"", 75
    for ch in satir:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > sinir:
            parcalar.append(cur)
            cur, sinir = b" ", 75
        cur += b
    parcalar.append(cur)
    return b"\r\n".join(parcalar).decode("utf-8")


def uid(o, asil):
    return hashlib.sha256(f"{o['ad']}|{asil.isoformat()}".encode()).hexdigest()[:20] + "@odeme-hatirlatici"


def ics_uret(liste, damga, tatil):
    s = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//sifirdan-calisan-projeler//odeme-hatirlatici//TR",
         "CALSCALE:GREGORIAN", "X-WR-CALNAME:Ödemeler"]
    for g, asil, o in liste:
        aciklama = f"{o['ad']}, {TEKRAR_AD[o['tekrar']]}: {tl(o['tutar'])}"
        if g != asil:
            aciklama += f"\nAsıl tarih {asil:%d.%m.%Y}; {tatil.get(asil) or 'hafta sonu'} olduğu için kaydırıldı."
        s += ["BEGIN:VEVENT", f"UID:{uid(o, asil)}", f"DTSTAMP:{damga:%Y%m%dT%H%M%SZ}",
              f"DTSTART;VALUE=DATE:{g:%Y%m%d}", f"DTEND;VALUE=DATE:{g + timedelta(days=1):%Y%m%d}",
              f"SUMMARY:{ics_kacis(o['ad'] + ' — ' + tl(o['tutar']))}", f"DESCRIPTION:{ics_kacis(aciklama)}",
              "TRANSP:TRANSPARENT",
              "BEGIN:VALARM", "ACTION:DISPLAY", f"TRIGGER:-P{o['hatirlat']}D",
              f"DESCRIPTION:{ics_kacis(o['ad'] + ' ödemesi ' + str(o['hatirlat']) + ' gün sonra')}", "END:VALARM",
              "END:VEVENT"]
    s.append("END:VCALENDAR")
    return "".join(katla(x) + "\r\n" for x in s)


def dosya_yaz(yol, metin):
    """Önce .part, sonra os.replace: yarım bir takvim dosyası asla gerçek gibi görünmez."""
    yol = Path(yol)
    gecici = yol.with_name(yol.name + ".part")
    try:
        with open(gecici, "w", encoding="utf-8", newline="") as f:
            f.write(metin)
        os.replace(gecici, yol)
    except BaseException:
        gecici.unlink(missing_ok=True)
        raise


# ---------- komut satırı ----------
def secenek(args, ad, varsayilan=None):
    if ad in args:
        i = args.index(ad)
        deger = args[i + 1]
        del args[i:i + 2]
        return deger
    return varsayilan


def satir_yaz(g, asil, o, tatil):
    print(f"  {g:%d.%m.%Y} {GUNLER[g.weekday()]}  {o['ad']:<14} {tl(o['tutar']):>13}  {neden(g, asil, tatil)}".rstrip())


def main(argv):
    komut, args = (argv[1], list(argv[2:])) if len(argv) > 1 else ("", [])
    yol = secenek(args, "--dosya", str(KLASOR / "odemeler.json"))
    tatil_yol = secenek(args, "--tatil", str(KLASOR / "tatiller.json"))
    an = secenek(args, "--an")
    bugun = date.fromisoformat(an) if an else date.today()
    try:
        odemeler = odemeleri_oku(yol)
        tatil = tatilleri_oku(tatil_yol, range(bugun.year - 1, bugun.year + 3))
        if komut == "yaklasan":
            gun = int(secenek(args, "--gun", "30"))
            liste = tarihler(odemeler, bugun, bugun + timedelta(days=gun - 1), tatil)
            print(f"Önümüzdeki {gun} gün ({bugun:%d.%m.%Y} – {bugun + timedelta(days=gun - 1):%d.%m.%Y}): {len(liste)} ödeme")
            for g, asil, o in liste:
                satir_yaz(g, asil, o, tatil)
            print(f"  toplam {tl(sum(o['tutar'] for _, _, o in liste))}")
            return 0
        if komut == "ay" and args:
            y, a = map(int, args[0].split("-"))
            liste = tarihler(odemeler, date(y, a, 1), gunu_yerlestir(y, a, 31), tatil)
            print(f"{args[0]}: {len(liste)} ödeme")
            for g, asil, o in liste:
                satir_yaz(g, asil, o, tatil)
            print(f"  ay toplamı {tl(sum(o['tutar'] for _, _, o in liste))}")
            return 0
        if komut == "tarihler" and args:
            o = next((x for x in odemeler if x["ad"].casefold() == args[0].casefold()), None)
            if o is None:
                raise ValueError(f"ödeme bulunamadı: {args[0]!r}")
            adet = int(secenek(args, "--adet", "6"))
            liste = tarihler([o], bugun, bugun + timedelta(days=31 * ADIM[o["tekrar"]] * adet), tatil)[:adet]
            print(f"{o['ad']} ({TEKRAR_AD[o['tekrar']]}, gün {o['gun']}):")
            for g, asil, _ in liste:
                satir_yaz(g, asil, o, tatil)
            return 0
        if komut == "ics" and "--cikti" in args:
            cikti = secenek(args, "--cikti")
            ay = int(secenek(args, "--ay", "12"))
            y, a = ay_ekle(bugun.year, bugun.month, ay)
            liste = tarihler(odemeler, bugun, date(y, a, 1) - timedelta(days=1), tatil)
            damga = datetime(bugun.year, bugun.month, bugun.day, tzinfo=timezone.utc) if an else datetime.now(timezone.utc)
            dosya_yaz(cikti, ics_uret(liste, damga, tatil))
            print(f"{len(liste)} etkinlik ({ay} ay) → {cikti}")
            return 0
    except (ValueError, OSError, KeyError) as e:
        print(f"HATA: {e}")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
