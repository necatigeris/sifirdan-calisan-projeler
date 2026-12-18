"""Fotoğraf düzenleyici: fotoğrafları çekildiği tarihe göre YIL/YIL-AY klasörlerine KOPYALAR,
her kopyayı SHA-256 ile doğrular, yaptığını günlüğe yazar ve geri alınabilir.

Sadece Python standart kütüphanesi. Kaynak klasöre hiçbir şey yazmaz, hiçbir dosyayı taşımaz.
Kullanım:
    python3 foto_duzen.py tarih FOTO.jpg [...]      # tarih ve nereden bulunduğu
    python3 foto_duzen.py plan KAYNAK HEDEF         # ne yapılacağını göster (hiçbir şey kopyalamaz)
    python3 foto_duzen.py uygula KAYNAK HEDEF       # kopyala + SHA-256 doğrula + günlüğe yaz
    python3 foto_duzen.py dogrula HEDEF             # günlükteki her kopyayı yeniden kontrol et
    python3 foto_duzen.py geri-al HEDEF             # son işlemin kopyalarını kaldır (değişene dokunmaz)
"""
import hashlib
import json
import os
import re
import shutil
import struct
import sys
from datetime import datetime
from pathlib import Path

UZANTILAR = {".jpg", ".jpeg", ".png", ".heic"}
GUNLUK = ".foto_gunluk.jsonl"


# ---------- EXIF: JPEG'in içindeki tarih ----------
def _exif_bloku(veri):
    """JPEG başlıklarını gezer, APP1 'Exif' bloğunun içindeki TIFF verisini döndürür (yoksa None)."""
    if veri[:2] != b"\xff\xd8":                      # JPEG her zaman FF D8 ile başlar
        return None
    i = 2
    while i + 4 <= len(veri) and veri[i] == 0xFF:
        isaret = veri[i + 1]
        if isaret in (0xD9, 0xDA):                   # görüntü verisi başladı: EXIF yok
            return None
        uzunluk = struct.unpack(">H", veri[i + 2:i + 4])[0]
        if isaret == 0xE1 and veri[i + 4:i + 10] == b"Exif\0\0":
            return veri[i + 10:i + 2 + uzunluk]
        i += 2 + uzunluk
    return None


def _ifd(tiff, ofset, so):
    """Bir IFD (etiket listesi): {etiket: (tip, sayı, 4 baytlık değer ya da ofset)}."""
    n = struct.unpack(so + "H", tiff[ofset:ofset + 2])[0]
    etiketler = {}
    for k in range(n):
        g = tiff[ofset + 2 + 12 * k:ofset + 14 + 12 * k]
        if len(g) < 12:
            break
        etiket, tip, sayi = struct.unpack(so + "HHI", g[:8])
        etiketler[etiket] = (tip, sayi, g[8:12])
    return etiketler


def _metin(tiff, so, tip, sayi, deger):
    if tip != 2:                                     # 2 = ASCII
        return None
    if sayi > 4:                                     # 4 bayttan uzunsa değer değil, ofset yazılır
        o = struct.unpack(so + "I", deger)[0]
        deger = tiff[o:o + sayi]
    return deger[:sayi].split(b"\0")[0].decode("ascii", "replace")


def exif_tarihi(yol):
    """(datetime, 'EXIF çekim' | 'EXIF kayıt') ya da None."""
    with open(yol, "rb") as f:
        tiff = _exif_bloku(f.read(256 * 1024))      # EXIF dosyanın başındadır
    if not tiff or len(tiff) < 8:
        return None
    so = {b"II": "<", b"MM": ">"}.get(tiff[:2])     # bayt sırası: Intel (II) ya da Motorola (MM)
    if so is None:
        return None
    try:
        ifd0 = _ifd(tiff, struct.unpack(so + "I", tiff[4:8])[0], so)
        adaylar = []
        if 0x8769 in ifd0:                           # Exif alt listesi: çekim tarihi burada
            alt = _ifd(tiff, struct.unpack(so + "I", ifd0[0x8769][2])[0], so)
            if 0x9003 in alt:                        # DateTimeOriginal
                adaylar.append((alt[0x9003], "EXIF çekim"))
        if 0x0132 in ifd0:                           # DateTime: dosyanın kaydedildiği an (yedek)
            adaylar.append((ifd0[0x0132], "EXIF kayıt"))
        for (tip, sayi, deger), nereden in adaylar:
            try:
                return datetime.strptime(_metin(tiff, so, tip, sayi, deger), "%Y:%m:%d %H:%M:%S"), nereden
            except (TypeError, ValueError):          # "0000:00:00 00:00:00" gibi boş tarih
                continue
    except struct.error:                             # yarım / bozuk EXIF
        return None
    return None


# ---------- tarih zinciri: EXIF -> dosya adı -> dosya saati ----------
AD_TARIHI = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_]?(\d\d)[-_]?(\d\d)(?!\d)")


def tarih_bul(yol):
    yol = Path(yol)
    if yol.suffix.lower() in (".jpg", ".jpeg"):
        bulunan = exif_tarihi(yol)
        if bulunan:
            return bulunan
    m = AD_TARIHI.search(yol.name)                   # IMG-20240901-WA0003.jpg, Screenshot_20241105-...
    if m:
        try:
            return datetime(int(m[1]), int(m[2]), int(m[3])), "dosya adı"
        except ValueError:
            pass
    return datetime.fromtimestamp(yol.stat().st_mtime), "dosya saati (güvenilmez)"


def sha256(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


# ---------- plan: ne yapılacak? (hiçbir şey kopyalamaz) ----------
def fotograflar(kaynak):
    return sorted(p for p in Path(kaynak).rglob("*")
                  if p.is_file() and not p.is_symlink() and not p.name.startswith(".")
                  and p.suffix.lower() in UZANTILAR)


def plan_yap(kaynak, hedef):
    hedef, satirlar = Path(hedef), []
    ayrilan, gorulen = {}, {}                        # bu planda ayrılan hedef -> sha ; sha -> hedef
    for p in fotograflar(kaynak):
        tarih, nereden = tarih_bul(p)
        ozet = sha256(p)
        klasor = hedef / f"{tarih:%Y}" / f"{tarih:%Y-%m}"
        if ozet in gorulen:                          # aynı fotoğraf kaynakta ikinci kez
            satirlar.append(dict(kaynak=p, hedef=gorulen[ozet], durum="aynısı var", tarih=tarih, nereden=nereden, sha=ozet))
            continue
        aday, k = klasor / p.name, 1
        while True:
            var = ayrilan.get(aday) or (sha256(aday) if aday.exists() else None)
            if var is None:
                durum = "kopyala" if k == 1 else "yeni ad"
                break
            if var == ozet:
                durum = "zaten var"
                break
            aday = klasor / f"{p.stem}_{k}{p.suffix}"  # aynı ad, farklı fotoğraf: üzerine YAZMA
            k += 1
        if durum in ("kopyala", "yeni ad"):
            ayrilan[aday] = ozet
        gorulen[ozet] = aday
        satirlar.append(dict(kaynak=p, hedef=aday, durum=durum, tarih=tarih, nereden=nereden, sha=ozet))
    return satirlar


# ---------- uygula: kopyala, doğrula, günlüğe yaz ----------
def uygula(kaynak, hedef):
    hedef = Path(hedef)
    hedef.mkdir(parents=True, exist_ok=True)
    islem = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    satirlar = plan_yap(kaynak, hedef)
    with open(hedef / GUNLUK, "a", encoding="utf-8") as gunluk:
        for s in satirlar:
            if s["durum"] not in ("kopyala", "yeni ad"):
                continue
            s["hedef"].parent.mkdir(parents=True, exist_ok=True)
            gecici = s["hedef"].with_name(s["hedef"].name + ".part")
            shutil.copy2(s["kaynak"], gecici)        # copy2: dosya saatini de korur
            if sha256(gecici) != s["sha"]:
                gecici.unlink()
                raise IOError(f"kopya doğrulanamadı: {s['kaynak']}")
            os.replace(gecici, s["hedef"])           # yarım dosya hiçbir zaman son adıyla görünmez
            gunluk.write(json.dumps({"islem": islem, "kaynak": str(s["kaynak"]),
                                     "hedef": s["hedef"].relative_to(hedef).as_posix(),
                                     "sha256": s["sha"]}, ensure_ascii=False) + "\n")
            gunluk.flush()
    return islem, satirlar


def kayitlar(hedef):
    """Günlükteki, geri alınmamış kopyalar."""
    yol = Path(hedef) / GUNLUK
    if not yol.exists():
        return []
    satir = [json.loads(x) for x in yol.read_text(encoding="utf-8").splitlines() if x.strip()]
    geri = {k["geri_alindi"] for k in satir if "geri_alindi" in k}
    return [k for k in satir if "hedef" in k and k["islem"] not in geri]


def dogrula(hedef):
    sonuc = []
    for k in kayitlar(hedef):
        p = Path(hedef) / k["hedef"]
        durum = "YOK" if not p.exists() else "tamam" if sha256(p) == k["sha256"] else "DEĞİŞMİŞ"
        sonuc.append((k["hedef"], durum))
    return sonuc


def geri_al(hedef, islem=None):
    """Son işlemin kopyalarını kaldırır. Sonradan değişmiş dosyaya dokunmaz. Kaynaktakiler zaten yerinde."""
    hedef = Path(hedef)
    hepsi = kayitlar(hedef)
    if not hepsi:
        return None, []
    islem = islem or hepsi[-1]["islem"]
    sonuc = []
    for k in reversed([k for k in hepsi if k["islem"] == islem]):
        p = hedef / k["hedef"]
        if not p.exists():
            durum = "zaten yok"
        elif sha256(p) != k["sha256"]:
            durum = "DEĞİŞMİŞ, bırakıldı"
        else:
            p.unlink()
            durum = "kaldırıldı"
            for klasor in (p.parent, p.parent.parent):   # boş kalan ay/yıl klasörleri
                if klasor != hedef and klasor.exists() and not any(klasor.iterdir()):
                    klasor.rmdir()
        sonuc.append((k["hedef"], durum))
    with open(hedef / GUNLUK, "a", encoding="utf-8") as gunluk:
        gunluk.write(json.dumps({"geri_alindi": islem}) + "\n")
    return islem, sonuc


# ---------- komut satırı ----------
def _ozet(satirlar):
    say = {}
    for s in satirlar:
        say[s["durum"]] = say.get(s["durum"], 0) + 1
    return f"{len(satirlar)} dosya: " + ", ".join(f"{n} {d}" for d, n in say.items())


def main(argv):
    komut, args = (argv[1], argv[2:]) if len(argv) > 1 else ("", [])
    if komut == "tarih" and args:
        for a in args:
            tarih, nereden = tarih_bul(a)
            print(f"{Path(a).name:<28} {tarih:%Y-%m-%d %H:%M}  {nereden}")
    elif komut in ("plan", "uygula") and len(args) == 2:
        if komut == "plan":
            satirlar = plan_yap(*args)
        else:
            islem, satirlar = uygula(*args)
        for s in satirlar:
            hedef = s["hedef"].relative_to(args[1]).as_posix()
            kaynak = s["kaynak"].relative_to(args[0]).as_posix()
            not_ = s["nereden"] if s["hedef"].name == s["kaynak"].name and s["durum"] != "aynısı var" else "<- " + kaynak
            print(f"{s['durum']:<10} {hedef:<34} {not_}")
        print(_ozet(satirlar) + ("  (plan: hiçbir şey kopyalanmadı)" if komut == "plan" else f"  · işlem {islem}"))
    elif komut == "dogrula" and args:
        sonuc = dogrula(args[0])
        for ad, durum in sonuc:
            if durum != "tamam":
                print(f"{durum:<9} {ad}")
        bozuk = sum(d != "tamam" for _, d in sonuc)
        print(f"{len(sonuc)} kopya kontrol edildi: {len(sonuc) - bozuk} tamam, {bozuk} sorunlu")
        return 1 if bozuk else 0
    elif komut == "geri-al" and args:
        islem, sonuc = geri_al(args[0], args[1] if len(args) > 1 else None)
        if islem is None:
            print("geri alınacak işlem yok")
            return 1
        for ad, durum in sonuc:
            print(f"{durum:<20} {ad}")
        print(f"işlem {islem} geri alındı · kaynak klasöre dokunulmadı")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
