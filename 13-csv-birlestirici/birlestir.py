"""CSV birleştirici ve temizleyici: ayracı, kodlaması ve başlıkları farklı tabloları tek temiz tabloda birleştirir.

Sadece Python standart kütüphanesi. Her dosyanın kodlaması (UTF-8, UTF-8 BOM, UTF-16, cp1254) ve ayracı
(; , sekme |) kendiliğinden bulunur; başlıklar eslemeler.json ile ortak sütunlara eşlenir; e-posta, telefon
ve tarih tek biçime getirilir; aynı kişi (e-posta ya da telefon aynı) bir kez yazılır; bozuk satırlar
ayrı bir dosyaya, satır numarası ve nedeniyle ayrılır.
Kullanım:
    python3 birlestir.py incele DOSYA...                          # kodlama, ayraç, başlık eşlemesi
    python3 birlestir.py birlestir DOSYA... --cikti temiz.csv     # birleştir (bozuklar: bozuk.csv)
Seçenekler: --bozuk YOL, --esleme eslemeler.json, --excel (UTF-8 BOM + ';', Türkçe Excel doğrudan açar)
"""
import codecs
import csv
import io
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

ADAYLAR = [";", ",", "\t", "|"]
AYRAC_AD = {";": ";", ",": ",", "\t": "sekme", "|": "|"}
TARIH_BICIMLERI = ["%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"]
EPOSTA = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")
VARSAYILAN_ESLEME = Path(__file__).resolve().parent / "eslemeler.json"


# ---------- dosyayı tanımak ----------
def kodlama_bul(ham):
    """BOM varsa ona göre; yoksa UTF-8 dene, olmazsa Türkçe Windows (cp1254) kabul et."""
    if ham.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if ham.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    try:
        ham.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1254"


def ayrac_bul(metin):
    """İlk 20 dolu satırı her aday ayraçla böler. Başlıkla aynı sayıda alan veren satırı en çok olan kazanır."""
    satirlar = [s for s in metin.splitlines()[:20] if s.strip()]
    en_iyi = None
    for a in ADAYLAR:
        sayilar = [len(next(csv.reader([s], delimiter=a))) for s in satirlar]
        if not sayilar or sayilar[0] < 2:
            continue
        puan = (sum(1 for n in sayilar if n == sayilar[0]), sayilar[0])
        if en_iyi is None or puan > en_iyi[0]:
            en_iyi = (puan, a)
    if en_iyi is None:
        raise ValueError("ayraç bulunamadı (denenen: ; , sekme |)")
    return en_iyi[1]


# ---------- başlıklar ----------
def turkce_kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def anahtar(s):
    """Başlığı karşılaştırılabilir yapar. Türkçe kuralla ('İl' → 'il') ve genel kuralla ('EMAIL' → 'email')
    iki aday döner; 'İl'.lower() Python'da 'i̇l' olur (i + birleşen nokta), eşleşmez."""
    temiz = lambda x: " ".join(x.replace("_", " ").split())
    return {temiz(turkce_kucuk(s.strip())), temiz(s.strip().casefold())}


def esleme_oku(yol=None):
    veri = json.loads(Path(yol or VARSAYILAN_ESLEME).read_text(encoding="utf-8"))
    tablo = {}
    for hedef, adlar in veri["sutunlar"].items():
        for ad in [hedef] + adlar:
            for k in anahtar(ad):
                tablo[k] = hedef
    return list(veri["sutunlar"]), veri.get("zorunlu", []), tablo


def basliklari_esle(baslik, tablo):
    """{sütun sırası: hedef sütun} ve eşlenemeyen başlıklar."""
    sutunlar, eslenmeyen = {}, []
    for i, b in enumerate(baslik):
        hedef = next((tablo[k] for k in anahtar(b) if k in tablo), None)
        if hedef and hedef not in sutunlar.values():
            sutunlar[i] = hedef
        else:
            eslenmeyen.append(b)
    return sutunlar, eslenmeyen


# ---------- değerleri temizlemek ----------
def telefon_duzelt(t):
    r = re.sub(r"\D", "", t)
    if len(r) == 12 and r.startswith("90"):
        r = r[2:]
    elif len(r) == 11 and r.startswith("0"):
        r = r[1:]
    if len(r) != 10:
        raise ValueError(f"telefon anlaşılmadı: {t!r}")
    return f"0{r[:3]} {r[3:6]} {r[6:8]} {r[8:]}"


def tarih_duzelt(t):
    for b in TARIH_BICIMLERI:
        try:
            return datetime.strptime(t, b).strftime("%Y-%m-%d")
        except ValueError:
            pass
    raise ValueError(f"tarih anlaşılmadı: {t!r}")


def kayit_temizle(k):
    """Kaydı yerinde düzeltir. Kurtarılamayan alan ValueError verir (satır bozuklara gider)."""
    k["ad"] = " ".join(k.get("ad", "").split())
    if k.get("eposta"):
        k["eposta"] = k["eposta"].strip().lower()
        if not EPOSTA.match(k["eposta"]):
            raise ValueError(f"e-posta geçersiz: {k['eposta']!r}")
    if k.get("telefon"):
        k["telefon"] = telefon_duzelt(k["telefon"])
    if k.get("tarih"):
        k["tarih"] = tarih_duzelt(k["tarih"].strip())
    if not k["ad"]:
        raise ValueError("ad boş")
    if not k.get("eposta") and not k.get("telefon"):
        raise ValueError("e-posta da telefon da yok")
    return k


# ---------- okumak ----------
def dosya_ac(yol, tablo, zorunlu):
    """Dosyayı tanır. (bilgi, başlık, satır üreteci) döner; zorunlu sütun yoksa ValueError."""
    ham = Path(yol).read_bytes()
    kod = kodlama_bul(ham)
    metin = ham.decode(kod)
    ayrac = ayrac_bul(metin)
    okuyucu = csv.reader(io.StringIO(metin, newline=""), delimiter=ayrac)
    baslik = next(okuyucu)
    sutunlar, eslenmeyen = basliklari_esle(baslik, tablo)
    eksik = [z for z in zorunlu if z not in sutunlar.values()]
    if eksik:
        raise ValueError(f"{Path(yol).name}: zorunlu sütun yok: {', '.join(eksik)} (başlıklar: {baslik})")
    bilgi = {"dosya": Path(yol).name, "kodlama": kod, "ayrac": ayrac, "sutunlar": sutunlar,
             "eslenmeyen": eslenmeyen, "baslik": baslik}
    return bilgi, okuyucu


def satirlari_oku(bilgi, okuyucu):
    """(satır no, kayıt ya da None, ham alanlar, hata) üretir."""
    n = len(bilgi["baslik"])
    for alanlar in okuyucu:
        no = okuyucu.line_num
        if not any(a.strip() for a in alanlar):
            continue
        if len(alanlar) != n:
            yield no, None, alanlar, f"{n} alan bekleniyordu, {len(alanlar)} geldi"
            continue
        kayit = {hedef: alanlar[i].strip() for i, hedef in bilgi["sutunlar"].items()}
        try:
            yield no, kayit_temizle(kayit), alanlar, None
        except ValueError as e:
            yield no, None, alanlar, str(e)


# ---------- birleştirmek ----------
def birlestir(yollar, esleme=None, yaz=print):
    """Bütün dosyaları okur. (alanlar, temiz kayıtlar, bozuklar, tekrarlar, dosya bilgileri) döner.
    Aynı kişi: e-posta ya da telefon aynı. İlk kayıt kalır; boş alanları sonrakilerden doldurulur."""
    alanlar, zorunlu, tablo = esleme_oku(esleme)
    acilan = [dosya_ac(y, tablo, zorunlu) for y in yollar]   # biri açılamazsa hiçbir şey yazılmaz
    temiz, bozuk, tekrar, dizin, bilgiler = [], [], [], {}, []
    for bilgi, okuyucu in acilan:
        okunan = 0
        for no, kayit, ham, hata in satirlari_oku(bilgi, okuyucu):
            okunan += 1
            yer = f"{bilgi['dosya']}:{no}"
            if hata:
                bozuk.append({"dosya": bilgi["dosya"], "satir": no, "neden": hata, "ham": bilgi["ayrac"].join(ham)})
                continue
            anahtarlar = [(t, kayit[a]) for t, a in (("e", "eposta"), ("t", "telefon")) if kayit.get(a)]
            onceki = next((dizin[a] for a in anahtarlar if a in dizin), None)
            if onceki is None:
                kayit["_yer"] = yer
                temiz.append(kayit)
                onceki = kayit
            else:
                tekrar.append(f"{yer} = {onceki['_yer']}")
                for a in alanlar:
                    if not onceki.get(a) and kayit.get(a):
                        onceki[a] = kayit[a]
            for t, a in (("e", "eposta"), ("t", "telefon")):
                if onceki.get(a):
                    dizin.setdefault((t, onceki[a]), onceki)
        bilgi["okunan"] = okunan
        bilgiler.append(bilgi)
    return alanlar, temiz, bozuk, tekrar, bilgiler


def csv_yaz(yol, baslik, satirlar, kodlama="utf-8", ayrac=","):
    """Önce .part dosyasına yazar, sonra adını verir: yarım bir tablo asla gerçek gibi görünmez."""
    yol = Path(yol)
    gecici = yol.with_name(yol.name + ".part")
    try:
        with open(gecici, "w", encoding=kodlama, newline="") as f:
            w = csv.writer(f, delimiter=ayrac)
            w.writerow(baslik)
            w.writerows([s.get(b, "") for b in baslik] for s in satirlar)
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


def main(argv):
    komut, args = (argv[1], list(argv[2:])) if len(argv) > 1 else ("", [])
    excel = "--excel" in args
    args = [a for a in args if a != "--excel"]
    cikti, bozuk_yol, esleme = secenek(args, "--cikti"), secenek(args, "--bozuk"), secenek(args, "--esleme")
    try:
        if komut == "incele" and args:
            _, zorunlu, tablo = esleme_oku(esleme)
            for y in args:
                ham = Path(y).read_bytes()
                kod = kodlama_bul(ham)
                metin = ham.decode(kod)
                ayrac = ayrac_bul(metin)
                baslik = next(csv.reader(io.StringIO(metin, newline=""), delimiter=ayrac))
                sutunlar, eslenmeyen = basliklari_esle(baslik, tablo)
                satir = sum(1 for s in metin.splitlines()[1:] if s.strip())
                print(f"{Path(y).name}: kodlama {kod} · ayraç {AYRAC_AD[ayrac]} · {satir} satır")
                print("  " + " · ".join(f"{baslik[i]} → {h}" for i, h in sutunlar.items()))
                if eslenmeyen:
                    print(f"  eşlenmeyen: {', '.join(eslenmeyen)}")
            return 0
        if komut == "birlestir" and args and cikti:
            alanlar, temiz, bozuk, tekrar, bilgiler = birlestir(args, esleme)
            for b in bilgiler:
                print(f"{b['dosya']:<20} {b['kodlama']:<10} {AYRAC_AD[b['ayrac']]:<6} {b['okunan']} satır"
                      + (f" · eşlenmeyen: {', '.join(b['eslenmeyen'])}" if b["eslenmeyen"] else ""))
            for t in tekrar:
                print(f"  tekrar  {t}")
            for b in bozuk:
                print(f"  BOZUK   {b['dosya']}:{b['satir']}  {b['neden']}")
            kod, ayrac = ("utf-8-sig", ";") if excel else ("utf-8", ",")
            csv_yaz(cikti, alanlar, temiz, kod, ayrac)
            bozuk_yol = bozuk_yol or str(Path(cikti).with_name("bozuk.csv"))
            if bozuk:
                csv_yaz(bozuk_yol, ["dosya", "satir", "neden", "ham"], bozuk, kod, ayrac)
            okunan = sum(b["okunan"] for b in bilgiler)
            print(f"okunan {okunan} · temiz {len(temiz)} · tekrar {len(tekrar)} · bozuk {len(bozuk)}")
            print(f"→ {cikti}" + (f" · bozuklar → {bozuk_yol}" if bozuk else ""))
            return 0
    except (ValueError, OSError, UnicodeError) as e:
        print(f"HATA: {e}")
        print("hiçbir dosya yazılmadı")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
