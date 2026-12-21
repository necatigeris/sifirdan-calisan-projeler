"""İş zamanlayıcı: işleri zamanı gelince çalıştırır, aynı anda iki kez çalıştırmaz,
başarısız olanı artan aralıklarla yeniden dener ve kaçan işi telafi eder.

Sadece Python standart kütüphanesi. İşler isler.json'da, kuyruk SQLite'ta (kuyruk.db) durur.
Kullanım:
    python3 zamanlayici.py sonraki               # her işin sıradaki üç zamanı
    python3 zamanlayici.py bak                   # bir tur: zamanı gelenleri kuyruğa al ve çalıştır
    python3 zamanlayici.py dongu                 # sürekli çalış (Ctrl+C ile durur)
    python3 zamanlayici.py durum                 # son çalışmalar
    python3 zamanlayici.py cikti NO              # bir çalışmanın yazdıkları
Denemek için: bak --an "2026-12-21 09:00"  (saati elle ver, beklemeden gör)
"""
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

KLASOR = Path(os.environ.get("ZAMANLAYICI_KLASOR") or Path(__file__).resolve().parent)
BICIM = "%Y-%m-%d %H:%M"
EN_ESKI = timedelta(days=7)                          # daha eski kaçan işler telafi edilmez


# ---------- cron ifadesi: "dakika saat gün ay haftanın-günü" ----------
def alan_coz(metin, en_az, en_cok):
    """'*/15', '9-17', '1,15', '1-5' gibi bir alanı sayı kümesine çevirir."""
    sayilar = set()
    for parca in metin.split(","):
        aralik, _, adim = parca.partition("/")
        adim = int(adim) if adim else 1
        if aralik == "*":
            a, z = en_az, en_cok
        elif "-" in aralik:
            a, z = map(int, aralik.split("-"))
        else:
            a = int(aralik)
            z = en_cok if "/" in parca else a
        if adim < 1 or not en_az <= a <= z <= en_cok:
            raise ValueError(f"geçersiz alan: {metin!r} ({en_az}-{en_cok} olmalı)")
        sayilar.update(range(a, z + 1, adim))
    return sayilar


def cron_coz(ifade):
    alanlar = ifade.split()
    if len(alanlar) != 5:
        raise ValueError(f"5 alan olmalı: {ifade!r}")
    dk, saat, gun, ay, hafta = alanlar
    return {"dk": sorted(alan_coz(dk, 0, 59)), "saat": sorted(alan_coz(saat, 0, 23)),
            "gun": alan_coz(gun, 1, 31), "ay": alan_coz(ay, 1, 12),
            "hafta": {g % 7 for g in alan_coz(hafta, 0, 7)},   # 0 ve 7: pazar
            "gun_serbest": gun.startswith("*"), "hafta_serbest": hafta.startswith("*")}


def gun_uyar(c, tarih):
    if tarih.month not in c["ay"]:
        return False
    gun = tarih.day in c["gun"]
    hafta = tarih.isoweekday() % 7 in c["hafta"]     # pazartesi 1 ... pazar 0
    if c["gun_serbest"] or c["hafta_serbest"]:
        return gun and hafta
    return gun or hafta                              # cron kuralı: ikisi de yazılıysa biri yeter


def zamanlar(c, bas, son):
    """bas < t <= son aralığında ifadeye uyan bütün zamanlar, sırayla."""
    gun = bas.replace(hour=0, minute=0, second=0, microsecond=0)
    while gun <= son:
        if gun_uyar(c, gun):
            for saat in c["saat"]:
                for dk in c["dk"]:
                    t = gun.replace(hour=saat, minute=dk)
                    if bas < t <= son:
                        yield t
        gun += timedelta(days=1)


# ---------- isler.json ----------
def isleri_oku(klasor=None):
    veri = json.loads((Path(klasor or KLASOR) / "isler.json").read_text(encoding="utf-8"))
    isler = {}
    for i in veri["isler"]:
        if i["ad"] in isler:
            raise ValueError(f"aynı ad iki kez: {i['ad']}")
        isler[i["ad"]] = {"deneme": 3, "bekle_dk": 1, "sure_siniri_sn": 300, **i, "cron": cron_coz(i["zaman"])}
    return isler


# ---------- kuyruk (SQLite) ----------
def baglan(klasor=None):
    db = sqlite3.connect(Path(klasor or KLASOR) / "kuyruk.db")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS kuyruk(
            no INTEGER PRIMARY KEY, ad TEXT NOT NULL, planlanan TEXT NOT NULL,
            durum TEXT NOT NULL DEFAULT 'bekliyor',
            deneme INTEGER NOT NULL DEFAULT 0, siradaki TEXT NOT NULL,
            cikis INTEGER, cikti TEXT DEFAULT '',
            UNIQUE(ad, planlanan));
        CREATE TABLE IF NOT EXISTS bellek(anahtar TEXT PRIMARY KEY, deger TEXT);
    """)
    return db


def kuyruga_al(db, isler, an):
    """Son bakıştan bu yana zamanı gelen işleri kuyruğa yazar. [(ad, zaman, atlanan sayısı)]"""
    r = db.execute("SELECT deger FROM bellek WHERE anahtar='son_bakis'").fetchone()
    son_bakis = datetime.strptime(r[0], BICIM) if r else an - timedelta(minutes=1)
    son_bakis = max(son_bakis, an - EN_ESKI)
    eklenen = []
    for ad, i in isler.items():
        kacan = list(zamanlar(i["cron"], son_bakis, an))
        if not kacan:
            continue
        t = kacan[-1].strftime(BICIM)                # birikenlerin yalnız sonuncusu çalışır
        ek = db.execute("INSERT OR IGNORE INTO kuyruk(ad, planlanan, siradaki) VALUES(?,?,?)", (ad, t, t))
        if ek.rowcount:
            eklenen.append((ad, t, len(kacan) - 1))
    if an > son_bakis:                               # saat geri alınırsa aynı işler yeniden çalışmasın
        db.execute("INSERT OR REPLACE INTO bellek VALUES('son_bakis', ?)", (an.strftime(BICIM),))
    db.commit()                                      # kuyruk ve son_bakis birlikte yazılır
    return eklenen


# ---------- çalıştırma ve yeniden deneme ----------
def komutu_calistir(i, klasor):
    komut = [sys.executable if k == "python" else k for k in i["komut"]]
    try:
        s = subprocess.run(komut, cwd=klasor, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=i["sure_siniri_sn"])
        return s.returncode, s.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or b"").decode("utf-8", "replace") + f"süre sınırı aşıldı ({i['sure_siniri_sn']} sn)\n"
    except OSError as e:                             # komut yok, izin yok...
        return 127, f"{e}\n"


def bekleyenleri_calistir(db, isler, saat, klasor=None):
    """Sırası gelen her işi bir kez dener. saat(): şimdiki zaman."""
    sonuc = []
    satirlar = db.execute("SELECT * FROM kuyruk WHERE durum='bekliyor' AND siradaki<=? ORDER BY siradaki, no",
                          (saat().strftime(BICIM),)).fetchall()
    for s in satirlar:
        i, deneme = isler.get(s["ad"]), s["deneme"] + 1
        if i is None:                                # iş isler.json'dan silinmiş
            db.execute("UPDATE kuyruk SET durum='iptal' WHERE no=?", (s["no"],)); db.commit()
            continue
        db.execute("UPDATE kuyruk SET durum='çalışıyor', deneme=? WHERE no=?", (deneme, s["no"]))
        db.commit()                                  # önce yaz: yarıda ölürsek iz kalsın
        cikis, cikti = komutu_calistir(i, klasor or KLASOR)
        siradaki = s["siradaki"]
        if cikis == 0:
            durum = "tamam"
        elif deneme >= i["deneme"]:
            durum = "başarısız"
        else:
            durum = "bekliyor"                       # 1, 2, 4, 8... kat bekle, sonra yeniden dene
            siradaki = (saat() + timedelta(minutes=i["bekle_dk"] * 2 ** (deneme - 1))).strftime(BICIM)
        db.execute("UPDATE kuyruk SET durum=?, siradaki=?, cikis=?, cikti=? WHERE no=?",
                   (durum, siradaki, cikis, cikti[-4000:], s["no"]))
        db.commit()
        sonuc.append((s["no"], s["ad"], deneme, i["deneme"], cikis, durum, siradaki))
    return sonuc


def yarim_kalanlar(db):
    """Kilit bizdeyken 'çalışıyor' görünen iş, önceki zamanlayıcı ölünce yarım kalmıştır."""
    n = db.execute("UPDATE kuyruk SET durum='bekliyor' WHERE durum='çalışıyor'").rowcount
    db.commit()
    return n


# ---------- kilit: aynı anda tek zamanlayıcı ----------
class Kilit:
    """İşletim sisteminin dosya kilidi. Program nasıl ölürse ölsün kilit kendiliğinden açılır."""

    def __init__(self, yol):
        self.yol = Path(yol)

    def __enter__(self):
        self.f = open(self.yol, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise BlockingIOError("başka bir zamanlayıcı çalışıyor") from None
        return self

    def __exit__(self, *hata):
        self.f.close()                               # dosya kapanınca kilit de açılır


def tur(an=None, klasor=None):
    """Bir tur: kilidi al, zamanı gelenleri kuyruğa yaz, sırası gelenleri çalıştır."""
    klasor = Path(klasor or KLASOR)
    saat = (lambda: an) if an else datetime.now
    with Kilit(klasor / "zamanlayici.kilit"):
        db = baglan(klasor)
        try:
            isler = isleri_oku(klasor)
            yarim = yarim_kalanlar(db)
            return yarim, kuyruga_al(db, isler, saat()), bekleyenleri_calistir(db, isler, saat, klasor)
        finally:
            db.close()


# ---------- komut satırı ----------
def yazdir(an, yarim, eklenen, sonuc):
    if yarim:
        print(f"{yarim} iş yarım kalmış, yeniden sıraya alındı")
    for ad, t, atlanan in eklenen:
        gec = f"  (geç kaldı, {atlanan} eski tur atlandı)" if atlanan else "  (geç kaldı)" if t < an else ""
        print(f"kuyruğa   {ad:<9} {t}{gec}")
    for no, ad, deneme, en_cok, cikis, durum, siradaki in sonuc:
        ek = f" -> yeniden {siradaki[11:]}" if durum == "bekliyor" else ""
        print(f"çalıştı   {ad:<9} deneme {deneme}/{en_cok}  çıkış {cikis}  {durum}{ek}")
    if not (yarim or eklenen or sonuc):
        print("zamanı gelen iş yok")


def main(argv):
    komut, args = (argv[1], argv[2:]) if len(argv) > 1 else ("", [])
    an = datetime.strptime(args[args.index("--an") + 1], BICIM) if "--an" in args else None
    simdi = (an or datetime.now()).strftime(BICIM)
    if komut == "sonraki":
        bas = an or datetime.now()
        for ad, i in isleri_oku().items():
            sira = zamanlar(i["cron"], bas, bas + timedelta(days=366 * 5))
            uc = [t.strftime("%d.%m %H:%M") for _, t in zip(range(3), sira)]
            print(f"{ad:<9} {i['zaman']:<15} {'  '.join(uc) or 'hiçbir zaman'}")
    elif komut == "bak":
        try:
            yazdir(simdi, *tur(an))
        except BlockingIOError as e:
            print(e)
            return 3
    elif komut == "dongu":
        print("zamanlayıcı çalışıyor, durdurmak için Ctrl+C")
        try:
            while True:
                simdi = datetime.now().strftime(BICIM)
                try:
                    yarim, eklenen, sonuc = tur()
                    if yarim or eklenen or sonuc:
                        yazdir(simdi, yarim, eklenen, sonuc)
                except BlockingIOError as e:
                    print(e)
                    return 3
                time.sleep(60 - datetime.now().second)   # bir sonraki dakikanın başı
        except KeyboardInterrupt:
            print("durduruldu")
    elif komut == "durum":
        db = baglan()
        for s in db.execute("SELECT * FROM kuyruk ORDER BY no DESC LIMIT 15"):
            print(f"#{s['no']:<3} {s['ad']:<9} {s['planlanan']}  deneme {s['deneme']}  {s['durum']}")
        db.close()
    elif komut == "cikti" and args:
        db = baglan()
        s = db.execute("SELECT * FROM kuyruk WHERE no=?", (args[0].lstrip("#"),)).fetchone()
        db.close()
        if s is None:
            print("böyle bir çalışma yok")
            return 1
        print(f"#{s['no']} {s['ad']} · {s['durum']} · çıkış {s['cikis']}")
        print(s["cikti"].rstrip())
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
