"""Toplu dosya adlandırıcı: bir klasördeki dosyalara kurala göre yeni ad, önce önizleme, tek komutla geri al.

Sadece Python standart kütüphanesi. Hiçbir dosya silinmez, hiçbir dosyanın üzerine yazılmaz: bir sorun varsa
(yasak ad, iki dosya aynı ada, hedefte başka bir dosya) hiçbir şey değiştirilmez. Ad değiştirme iki aşamalıdır
(önce geçici adlar, sonra yeni adlar); a→b, b→c zincirleri ve yer değiştirmeler böylece güvenlidir.
Her uygulama klasördeki .adlandir_gunluk.jsonl dosyasına yazılır; geri-al son uygulamayı geri çevirir.
Kullanım:
    python3 adlandir.py onizle KLASÖR --kural "tatil_{sira:03}"   # hiçbir şeyi değiştirmez
    python3 adlandir.py uygula KLASÖR --kural "tatil_{sira:03}"   # önizlemede gördüğünü yapar
    python3 adlandir.py geri-al KLASÖR                            # son uygulamayı geri alır
Kural alanları: {ad} eski ad (uzantısız), {sira} sıra no, {tarih} değiştirilme tarihi (YYYY-AA-GG). Uzantı korunur.
Seçenekler: --desen "*.jpg", --sirala ad|tarih, --baslangic 1, --kucuk (küçük harf), --sade (Türkçe harf ve boşluk)
"""
import fnmatch
import json
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

GUNLUK = ".adlandir_gunluk.jsonl"
YASAK_KARAKTER = set('<>:"/\\|?*')
YASAK_AD = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


# ---------- ad kuralları ----------
def dogal_anahtar(ad):
    """'IMG_2' 'IMG_10'dan önce gelsin: rakam grupları sayı olarak, harfler büyük/küçük ayrımsız."""
    return [int(p) if i % 2 else p.casefold() for i, p in enumerate(re.split(r"(\d+)", ad))]


def kucuk(s):
    """Dosya adı için küçük harf. str.lower() 'İ'yi 'i̇' yapar (i + birleşen nokta); burada 'İ' → 'i', 'I' → 'i'."""
    return s.replace("İ", "i").lower()


def sade(s):
    """Türkçe harfler ASCII'ye, boşluklar _ olur; harf, rakam, . _ - dışındaki karakterler atılır."""
    s = unicodedata.normalize("NFKD", s.translate(TR))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\s+", "_", s.strip())
    s = re.sub(r"[^A-Za-z0-9._-]", "", s)
    return re.sub(r"_+", "_", s).strip("._-") or "dosya"


def ad_sorunu(ad):
    """Windows'ta (ve çoğu USB bellekte) geçersiz adlar. Sorun yoksa None."""
    if ad in ("", ".", ".."):
        return "boş ad"
    kotu = sorted({c for c in ad if c in YASAK_KARAKTER or ord(c) < 32})
    if kotu:
        return "yasak karakter " + " ".join(repr(c) for c in kotu)
    if ad[-1] in ". ":
        return "sonda nokta ya da boşluk"
    govde = ad.split(".")[0].rstrip(" ")
    if govde.upper() in YASAK_AD:
        return f"Windows'ta ayrılmış ad: {govde}"
    if len(ad.encode("utf-8")) > 255:
        return "255 bayttan uzun"
    return None


# ---------- plan ----------
def dosyalari_bul(klasor, desen="*"):
    """Klasördeki sıradan dosyalar (alt klasör, sembolik bağlantı ve . ile başlayanlar hariç)."""
    return [p for p in Path(klasor).iterdir()
            if p.is_file() and not p.is_symlink() and not p.name.startswith(".")
            and fnmatch.fnmatchcase(p.name.casefold(), desen.casefold())]


def yeni_adlar(dosyalar, kural, baslangic=1, sirala="ad", kucuk_harf=False, sadelestir=False):
    """[(eski ad, yeni ad)] — sıra numarası doğal sıraya (ya da değiştirilme zamanına) göre verilir."""
    if sirala == "tarih":
        dosyalar = sorted(dosyalar, key=lambda p: (p.stat().st_mtime_ns, dogal_anahtar(p.name), p.name))
    else:
        dosyalar = sorted(dosyalar, key=lambda p: (dogal_anahtar(p.name), p.name))
    plan = []
    for i, p in enumerate(dosyalar):
        alan = {"ad": p.stem, "sira": baslangic + i,
                "tarih": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")}
        try:
            govde = kural.format(**alan)
        except KeyError as e:
            raise ValueError(f"kuralda bilinmeyen alan {e} (kullanılabilir: ad, sira, tarih)")
        except (IndexError, ValueError) as e:
            raise ValueError(f"kural anlaşılmadı: {kural!r} ({e})")
        uzanti = p.suffix
        if kucuk_harf:
            govde, uzanti = kucuk(govde), kucuk(uzanti)
        if sadelestir:
            govde, uzanti = sade(govde), ("." + sade(uzanti[1:]) if uzanti else "")
        plan.append((p.name, govde + uzanti))
    return plan


def denetle(klasor, plan):
    """[(eski, yeni, sorun)] — yasak ad, iki dosya aynı ada, hedefte plan dışı bir dosya.
    Büyük/küçük harf ayrımı yapmayan sistemler (Windows, macOS) için adlar casefold ile karşılaştırılır."""
    eski = {e for e, _ in plan}
    disarida = {p.name.casefold() for p in Path(klasor).iterdir() if p.name not in eski}
    sayac = {}
    for _, y in plan:
        sayac[y.casefold()] = sayac.get(y.casefold(), 0) + 1
    sonuc = []
    for e, y in plan:
        sorun = ad_sorunu(y)
        if not sorun and sayac[y.casefold()] > 1:
            sorun = "başka bir dosya da aynı ada gidiyor"
        if not sorun and y != e and y.casefold() in disarida:
            sorun = "hedefte bu adda başka bir dosya var"
        sonuc.append((e, y, sorun))
    return sonuc


# ---------- uygulama ve günlük ----------
def tasi(klasor, a, b):
    """a → b; b varsa durur. os.rename Linux'ta var olan dosyanın üzerine sessizce yazar."""
    if os.path.lexists(klasor / b):
        raise FileExistsError(f"{b} zaten var, üzerine yazılmadı")
    os.rename(klasor / a, klasor / b)


def gunluk_oku(klasor):
    yol = Path(klasor) / GUNLUK
    if not yol.exists():
        return []
    return [json.loads(x) for x in yol.read_text(encoding="utf-8").splitlines() if x.strip()]


def gunluk_ekle(klasor, kayit):
    with open(Path(klasor) / GUNLUK, "a", encoding="utf-8") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def uygula(klasor, plan, kimlik):
    """İki aşama: önce her dosya geçici bir ada, sonra yeni adına. Günlük işe başlamadan yazılır;
    iş yarıda kesilirse geri-al geçici adları da bulur."""
    klasor = Path(klasor)
    degisen = [(e, y) for e, y in plan if e != y]
    adimlar = [[e, f".adlandir-{kimlik}-{i}.tmp", y] for i, (e, y) in enumerate(degisen)]
    gunluk_ekle(klasor, {"kimlik": kimlik, "islem": "uygula", "adimlar": adimlar})
    for e, t, _ in adimlar:
        tasi(klasor, e, t)
    for _, t, y in adimlar:
        tasi(klasor, t, y)
    return len(adimlar)


def geri_al(klasor, kimlik):
    """Son (geri alınmamış) uygulamayı geri çevirir. Bir eski ad artık doluysa hiçbir şeyi değiştirmez."""
    klasor = Path(klasor)
    kayitlar = gunluk_oku(klasor)
    alinan = {k["geri_alinan"] for k in kayitlar if k["islem"] == "geri-al"}
    son = next((k for k in reversed(kayitlar) if k["islem"] == "uygula" and k["kimlik"] not in alinan), None)
    if son is None:
        raise ValueError("geri alınacak bir uygulama yok")
    ters = []
    for e, t, y in son["adimlar"]:
        kaynak = y if os.path.lexists(klasor / y) else t if os.path.lexists(klasor / t) else None
        if kaynak is None:
            raise ValueError(f"{y} bulunamadı (taşınmış ya da silinmiş olabilir); hiçbir şey değiştirilmedi")
        ters.append((kaynak, e))
    kaynaklar = {k for k, _ in ters}
    dolu = [e for _, e in ters if os.path.lexists(klasor / e) and e not in kaynaklar]
    if dolu:
        raise ValueError(f"eski ad artık dolu: {', '.join(dolu)}; hiçbir şey değiştirilmedi")
    gunluk_ekle(klasor, {"kimlik": kimlik, "islem": "geri-al", "geri_alinan": son["kimlik"]})
    gecici = []
    for i, (k, e) in enumerate(ters):
        t = f".adlandir-{kimlik}-{i}.tmp"
        tasi(klasor, k, t)
        gecici.append((t, e))
    for t, e in gecici:
        tasi(klasor, t, e)
    return len(ters)


# ---------- komut satırı ----------
def secenek(args, ad, varsayilan=None):
    if ad in args:
        i = args.index(ad)
        deger = args[i + 1]
        del args[i:i + 2]
        return deger
    return varsayilan


def bayrak(args, ad):
    if ad in args:
        args.remove(ad)
        return True
    return False


def yeni_kimlik(klasor):
    n = sum(1 for _ in gunluk_oku(klasor)) + 1
    return f"{datetime.now():%Y%m%d-%H%M%S}-{n}"


def main(argv):
    komut, args = (argv[1], list(argv[2:])) if len(argv) > 1 else ("", [])
    kural = secenek(args, "--kural")
    desen = secenek(args, "--desen", "*")
    sirala = secenek(args, "--sirala", "ad")
    baslangic = int(secenek(args, "--baslangic", "1"))
    kucuk_harf, sadelestir = bayrak(args, "--kucuk"), bayrak(args, "--sade")
    try:
        if not args or not Path(args[0]).is_dir():
            raise ValueError(f"klasör bulunamadı: {args[0] if args else '(yok)'}")
        klasor = Path(args[0])
        if komut == "geri-al":
            n = geri_al(klasor, yeni_kimlik(klasor))
            print(f"Geri alındı: {n} dosya eski adına döndü.")
            return 0
        if komut in ("onizle", "uygula") and kural:
            plan = denetle(klasor, yeni_adlar(dosyalari_bul(klasor, desen), kural, baslangic, sirala,
                                              kucuk_harf, sadelestir))
            if komut == "onizle":
                print(f"Önizleme: {len(plan)} dosya · kural {kural!r}")
            sorunlu = [x for x in plan if x[2]]
            for e, y, s in plan:
                if komut == "onizle" or s:
                    print(f"  {e:<20} → {y}" + (f"   SORUN: {s}" if s else ""))
            degisen = sum(1 for e, y, s in plan if e != y)
            if komut == "onizle":
                print(f"  değişecek {degisen} · aynı kalacak {len(plan) - degisen} · sorun {len(sorunlu)}")
                print("  Hiçbir dosya değişmedi.")
                return 1 if sorunlu else 0
            if sorunlu:
                print(f"HATA: {len(sorunlu)} sorun var; hiçbir dosya değiştirilmedi.")
                return 1
            n = uygula(klasor, [(e, y) for e, y, _ in plan], yeni_kimlik(klasor))
            print(f"{n} dosyanın adı değişti. Geri almak için: python3 adlandir.py geri-al {klasor}")
            return 0
    except (ValueError, OSError) as e:
        print(f"HATA: {e}")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
