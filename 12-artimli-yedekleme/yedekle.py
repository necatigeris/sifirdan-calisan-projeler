"""Artımlı yedekleme: yalnız değişen dosyaları saklar, içerik adresli depo (SHA-256), geri yükler, bozulmayı fark eder.

Sadece Python standart kütüphanesi. Her dosyanın içeriği bir kez, SHA-256 özetinin adıyla saklanır;
her yedek ("görüntü") yalnız hangi yolun hangi özete karşılık geldiğini yazan küçük bir JSON dosyasıdır.
Kullanım:
    python3 yedekle.py al KAYNAK DEPO              # yeni görüntü (yalnız değişenler depoya eklenir)
    python3 yedekle.py liste DEPO                  # görüntüler
    python3 yedekle.py fark DEPO [A B]             # iki görüntü arasında ne değişti (varsayılan: son ikisi)
    python3 yedekle.py geri DEPO GORUNTU HEDEF     # boş bir klasöre geri yükle (--yol alt/yol: yalnız o kısım)
    python3 yedekle.py dogrula DEPO                # depodaki her nesneyi yeniden özetle, bozulanı bul
Saati elle vermek için: al ... --an "2026-12-26 09:00"
"""
import hashlib
import json
import os
import stat
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath

BICIM = "%Y-%m-%d %H:%M"
PARCA = 1024 * 1024


# ---------- depo düzeni ----------
def nesne_yolu(depo, ozet):
    return Path(depo) / "nesne" / ozet[:2] / ozet[2:]


def dosya_ozeti(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        while parca := f.read(PARCA):
            h.update(parca)
    return h.hexdigest()


def nesne_yaz(depo, kaynak):
    """Dosyayı depoya kopyalar. Önce .part dosyasına yazar, yazdığını özetler, sonra adını verir.
    Yarıda kalan yazma (disk doldu, program öldü) asla gerçek bir nesne gibi görünmez."""
    gecici = Path(depo) / "nesne" / f".{os.getpid()}.part"
    gecici.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    try:
        with open(kaynak, "rb") as f, open(gecici, "wb") as g:
            while parca := f.read(PARCA):
                h.update(parca)
                g.write(parca)
            g.flush()
            os.fsync(g.fileno())
        ozet = h.hexdigest()
        hedef = nesne_yolu(depo, ozet)
        if hedef.exists():                      # aynı içerik başka bir dosyadan zaten gelmiş
            gecici.unlink()
            return ozet, 0
        hedef.parent.mkdir(exist_ok=True)
        os.replace(gecici, hedef)
        return ozet, hedef.stat().st_size
    except BaseException:
        gecici.unlink(missing_ok=True)
        raise


# ---------- görüntüler ----------
def goruntuler(depo):
    klasor = Path(depo) / "goruntu"
    return sorted(p.stem for p in klasor.glob("*.json")) if klasor.is_dir() else []


def goruntu_oku(depo, ad):
    yol = Path(depo) / "goruntu" / f"{ad}.json"
    if not yol.exists():
        raise ValueError(f"görüntü yok: {ad}  (python3 yedekle.py liste {depo})")
    return json.loads(yol.read_text(encoding="utf-8"))


def goruntu_yaz(depo, ad, veri):
    klasor = Path(depo) / "goruntu"
    klasor.mkdir(parents=True, exist_ok=True)
    gecici = klasor / f".{ad}.part"
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, klasor / f"{ad}.json")   # görüntü ya tam vardır ya hiç yoktur


def ayni_gorunuyor(st, eski):
    """Hızlı kontrol: boyut, değişiklik zamanı, inode değişim zamanı (ctime) ve inode numarası aynıysa
    içeriği yeniden okumayız. ctime'ı kullanıcı programları geri alamaz; touch -r bile onu yeniler."""
    return eski is not None and (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino) == (
        eski["boyut"], eski["mtime_ns"], eski.get("ctime_ns"), eski.get("ino"))


def dosyalari_gez(kaynak, depo):
    """Kaynaktaki normal dosyalar (göreli yol, tam yol). Sembolik bağlantılar ve depo klasörü atlanır."""
    kaynak, depo = Path(kaynak).resolve(), Path(depo).resolve()
    atlanan = []
    for kok, klasorler, dosyalar in os.walk(kaynak):
        kok = Path(kok)
        for k in list(klasorler):
            if (kok / k).resolve() == depo or (kok / k).is_symlink():
                klasorler.remove(k)
                if (kok / k).is_symlink():
                    atlanan.append((kok / k).relative_to(kaynak).as_posix())
        klasorler.sort()
        for ad in sorted(dosyalar):
            yol = kok / ad
            goreli = yol.relative_to(kaynak).as_posix()
            if yol.is_symlink() or not yol.is_file():
                atlanan.append(goreli)
                continue
            yield goreli, yol
    for x in atlanan:
        yield x, None


def yedek_al(kaynak, depo, an=None, yaz=print):
    """Yeni görüntü alır. Bir dosya okunamazsa ya da depoya yazılamazsa görüntü YAZILMAZ ve 1 döner."""
    kaynak, depo = Path(kaynak), Path(depo)
    if not kaynak.is_dir():
        raise ValueError(f"kaynak klasör yok: {kaynak}")
    onceki_ad = (goruntuler(depo) or [None])[-1]
    onceki = goruntu_oku(depo, onceki_ad)["dosyalar"] if onceki_ad else {}
    dosyalar, olay, hata = {}, {"yeni": [], "değişen": [], "aynı": 0}, []
    eklenen_bayt = eklenen_nesne = hesaplanan = 0
    for goreli, yol in dosyalari_gez(kaynak, depo):
        if yol is None:
            yaz(f"  atlandı (bağlantı/özel dosya): {goreli}")
            continue
        try:
            st = yol.stat()
            eski = onceki.get(goreli)
            if ayni_gorunuyor(st, eski) and nesne_yolu(depo, eski["sha256"]).exists():
                ozet = eski["sha256"]
            else:
                hesaplanan += 1
                ozet = dosya_ozeti(yol)
                if not nesne_yolu(depo, ozet).exists():
                    ozet, bayt = nesne_yaz(depo, yol)   # kopyalarken değiştiyse yazılan içeriğin özeti
                    if bayt:
                        eklenen_bayt += bayt
                        eklenen_nesne += 1
                st = yol.stat()
        except OSError as e:
            hata.append(f"{goreli}: {e}")
            yaz(f"  HATA {goreli}: {e}")
            continue
        dosyalar[goreli] = {"sha256": ozet, "boyut": st.st_size, "mtime_ns": st.st_mtime_ns,
                            "ctime_ns": st.st_ctime_ns, "ino": st.st_ino, "kip": stat.S_IMODE(st.st_mode)}
        if eski is None:
            olay["yeni"].append(goreli)
        elif eski["sha256"] != ozet:
            olay["değişen"].append(goreli)
        else:
            olay["aynı"] += 1
    if hata:
        yaz(f"görüntü YAZILMADI: {len(hata)} dosya yedeklenemedi (depodaki tam nesneler duruyor, tekrar çalıştır)")
        return 1
    silinen = sorted(set(onceki) - set(dosyalar))
    ad = (an or datetime.now()).strftime("%Y-%m-%d_%H%M")
    while ad in goruntuler(depo):
        ad += "+"
    goruntu_yaz(depo, ad, {"ad": ad, "kaynak": str(kaynak.resolve()), "dosyalar": dosyalar,
                           "eklenen_bayt": eklenen_bayt})
    yaz(f"görüntü {ad} · {len(dosyalar)} dosya · {boyut_yaz(sum(d['boyut'] for d in dosyalar.values()))}")
    yaz(f"  yeni {len(olay['yeni'])} · değişen {len(olay['değişen'])} · aynı {olay['aynı']} · silinen {len(silinen)}")
    yaz(f"  özeti hesaplanan {hesaplanan} dosya · depoya eklenen {eklenen_nesne} nesne, {boyut_yaz(eklenen_bayt)}")
    return 0


# ---------- karşılaştırma, liste ----------
def fark(depo, a=None, b=None):
    adlar = goruntuler(depo)
    if a is None:
        if len(adlar) < 2:
            raise ValueError("karşılaştırmak için en az iki görüntü gerekir")
        a, b = adlar[-2], adlar[-1]
    da, db = goruntu_oku(depo, a)["dosyalar"], goruntu_oku(depo, b)["dosyalar"]
    satirlar = [f"+ {y}" for y in sorted(set(db) - set(da))]
    satirlar += [f"~ {y}" for y in sorted(set(da) & set(db)) if da[y]["sha256"] != db[y]["sha256"]]
    satirlar += [f"- {y}" for y in sorted(set(da) - set(db))]
    return a, b, satirlar


def boyut_yaz(n):
    for birim in ("B", "KB", "MB", "GB"):
        if n < 1024 or birim == "GB":
            return (f"{n:.0f} {birim}" if birim == "B" else f"{n:.1f} {birim}").replace(".", ",")
        n /= 1024


# ---------- geri yükleme ----------
def guvenli_yol(goreli):
    p = PurePosixPath(goreli)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError(f"güvensiz yol görüntüde: {goreli!r}")
    return p


def geri_yukle(depo, ad, hedef, yol=None, yaz=print):
    """Görüntüyü BOŞ bir klasöre yazar. Her dosya yazılırken yeniden özetlenir; özeti tutmayan
    (bozuk) ya da eksik nesne yazılmaz, raporlanır. Sorun varsa 1 döner."""
    dosyalar = goruntu_oku(depo, ad)["dosyalar"]
    hedef = Path(hedef)
    if hedef.exists() and any(hedef.iterdir()):
        raise ValueError(f"hedef klasör boş değil: {hedef} (üzerine yazmıyoruz)")
    secili = {y: d for y, d in dosyalar.items() if yol is None or y == yol or y.startswith(yol.rstrip("/") + "/")}
    if not secili:
        raise ValueError(f"görüntüde böyle bir yol yok: {yol}")
    yazilan, sorun = 0, 0
    for goreli, d in sorted(secili.items()):
        cikis = hedef.joinpath(*guvenli_yol(goreli).parts)
        nesne = nesne_yolu(depo, d["sha256"])
        if not nesne.exists():
            sorun += 1
            yaz(f"  EKSİK {goreli}: nesne {d['sha256'][:12]} depoda yok")
            continue
        cikis.parent.mkdir(parents=True, exist_ok=True)
        gecici = cikis.with_name(cikis.name + ".part")
        h = hashlib.sha256()
        with open(nesne, "rb") as f, open(gecici, "wb") as g:
            while parca := f.read(PARCA):
                h.update(parca)
                g.write(parca)
        if h.hexdigest() != d["sha256"]:
            gecici.unlink()
            sorun += 1
            yaz(f"  BOZUK {goreli}: nesne {d['sha256'][:12]} özeti tutmuyor, yazılmadı")
            continue
        os.chmod(gecici, d["kip"])
        os.utime(gecici, ns=(d["mtime_ns"], d["mtime_ns"]))
        os.replace(gecici, cikis)
        yazilan += 1
    yaz(f"geri yüklendi: {yazilan} dosya → {hedef}" + (f" · {sorun} SORUN" if sorun else ""))
    return 1 if sorun else 0


# ---------- doğrulama ----------
def dogrula(depo, yaz=print):
    """Görüntülerin kullandığı her nesne var mı ve içeriği adındaki özetle aynı mı? Sorun varsa 1."""
    kullanan = {}
    for ad in goruntuler(depo):
        for goreli, d in goruntu_oku(depo, ad)["dosyalar"].items():
            kullanan.setdefault(d["sha256"], []).append(f"{ad}:{goreli}")
    sorun = 0
    for ozet, yerler in sorted(kullanan.items()):
        nesne = nesne_yolu(depo, ozet)
        if not nesne.exists():
            durum = "EKSİK"
        elif dosya_ozeti(nesne) != ozet:
            durum = "BOZUK"
        else:
            continue
        sorun += 1
        yaz(f"{durum} {ozet[:12]}  {len(yerler)} yerde: {', '.join(yerler[:3])}" + (" …" if len(yerler) > 3 else ""))
    yaz(f"{len(kullanan)} nesne denetlendi · " + (f"{sorun} SORUN" if sorun else "hepsi sağlam"))
    return 1 if sorun else 0


# ---------- komut satırı ----------
def main(argv):
    komut, args = (argv[1], argv[2:]) if len(argv) > 1 else ("", [])
    an = datetime.strptime(args[args.index("--an") + 1], BICIM) if "--an" in args else None
    yol = args[args.index("--yol") + 1] if "--yol" in args else None
    args = [a for i, a in enumerate(args) if a not in ("--an", "--yol") and (i == 0 or args[i - 1] not in ("--an", "--yol"))]
    try:
        if komut == "al" and len(args) == 2:
            return yedek_al(args[0], args[1], an)
        if komut == "liste" and len(args) == 1:
            for ad in goruntuler(args[0]):
                g = goruntu_oku(args[0], ad)
                toplam = sum(d["boyut"] for d in g["dosyalar"].values())
                print(f"{ad}   {len(g['dosyalar']):>3} dosya {boyut_yaz(toplam):>9}   depoya eklenen {boyut_yaz(g['eklenen_bayt']):>8}")
            return 0
        if komut == "fark" and len(args) in (1, 3):
            a, b, satirlar = fark(*args)
            print(f"{a} → {b}")
            print("\n".join(satirlar) or "değişiklik yok")
            return 0
        if komut == "geri" and len(args) == 3:
            return geri_yukle(args[0], args[1], args[2], yol)
        if komut == "dogrula" and len(args) == 1:
            return dogrula(args[0])
    except ValueError as e:
        print(f"HATA: {e}")
        return 2
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
