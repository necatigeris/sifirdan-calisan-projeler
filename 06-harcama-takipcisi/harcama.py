"""Harcama Takipçisi: banka ekstresini (CSV) okur, kategorilere ayırır, aylık özet çıkarır.

Sadece Python standart kütüphanesi + SQLite. Kullanım:
    python3 harcama.py ice-aktar ekstre_kasim.csv   # ekstreyi veritabanına al
    python3 harcama.py ozet 2026-11                 # aylık özet (kategori + çubuk grafik)
    python3 harcama.py diger 2026-11                # hiçbir kurala uymayan işlemler
    python3 harcama.py kategorile                   # kurallar.json değişince yeniden dağıt
    python3 harcama.py rapor 2026-11 rapor.html     # grafikli HTML rapor
"""
import csv
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path

KODLAMALAR = ("utf-8-sig", "cp1254")   # bankalar çoğunlukla bu ikisinden birini verir
TARIH_BICIMLERI = ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d")
SADE = str.maketrans("çğöşü", "cgosu")   # başlıklar: "Açıklama" -> "aciklama"


def baglan(yol="harcama.db"):
    db = sqlite3.connect(yol)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS islem(
        id INTEGER PRIMARY KEY, tarih TEXT, aciklama TEXT, kurus INTEGER,
        kategori TEXT, kaynak TEXT, iz TEXT UNIQUE);
    """)
    return db


def anahtar(s):
    """Karşılaştırma için küçült: İSTANBUL, NETFLIX ve netflix aynı kurala uysun."""
    return s.replace("İ", "i").replace("I", "i").lower().replace("ı", "i").replace("\u0307", "")


def tutar_kurus(s):
    """'-1.250,75' -> -125075. Binlik nokta, ondalık virgül. Para float'ta değil kuruşta tutulur."""
    s = s.strip().replace(" ", "").replace("TL", "").replace("₺", "")
    if "," in s:                       # Türk biçimi: noktalar binlik, virgül ondalık
        s = s.replace(".", "").replace(",", ".")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"tutar okunamadı: {s!r}") from None
    return int((d * 100).to_integral_value())


def tarih_oku(s):
    """'03.11.2026' -> '2026-11-03' (3 Kasım; 11 Mart değil). Sıralanabilir ISO biçimi."""
    for b in TARIH_BICIMLERI:
        try:
            return datetime.strptime(s.strip(), b).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"tarih okunamadı: {s!r}")


def tl(kurus):
    """-125075 -> '-1.250,75' (float'a çevirmeden)."""
    lira, k = divmod(abs(kurus), 100)
    return ("-" if kurus < 0 else "") + f"{lira:,}".replace(",", ".") + f",{k:02d}"


def oku(yol):
    """CSV'yi kodlamasını ve ayırıcısını tahmin ederek okur; başlıkları küçültür."""
    ham = Path(yol).read_bytes()
    for kod in KODLAMALAR:
        try:
            metin = ham.decode(kod)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"{yol}: kodlama tanınmadı")
    ilk = metin.splitlines()[0]
    ayirici = ";" if ilk.count(";") >= ilk.count(",") else ","
    for satir in csv.DictReader(metin.splitlines(), delimiter=ayirici):
        yield {anahtar(k).translate(SADE).strip(): (v or "").strip() for k, v in satir.items() if k}


def kurallari_oku(yol="kurallar.json"):
    return json.loads(Path(yol).read_text(encoding="utf-8"))


def kategori_bul(aciklama, kurallar):
    """İlk uyan kural kazanır (kurallar.json'daki sıra önemli)."""
    a = anahtar(aciklama)
    for kategori, kelimeler in kurallar.items():
        if any(anahtar(k) in a for k in kelimeler):
            return kategori
    return "Diğer"


def ice_aktar(db, yol, kurallar):
    """Ekstreyi ekler. Aynı dosya ikinci kez gelirse satırlar tekrar eklenmez."""
    yeni = tekrar = 0
    sayac = {}
    for s in oku(yol):
        tarih = tarih_oku(s["tarih"])
        aciklama = " ".join(s["aciklama"].split())
        kurus = tutar_kurus(s["tutar"])
        # Aynı gün aynı tutarda iki kahve gerçek olabilir: kaçıncı tekrar olduğu da izin parçası
        sayac[(tarih, aciklama, kurus)] = n = sayac.get((tarih, aciklama, kurus), 0) + 1
        iz = hashlib.sha256(f"{tarih}|{aciklama}|{kurus}|{n}".encode()).hexdigest()[:16]
        try:
            db.execute("INSERT INTO islem(tarih, aciklama, kurus, kategori, kaynak, iz) VALUES(?,?,?,?,?,?)",
                       (tarih, aciklama, kurus, kategori_bul(aciklama, kurallar), Path(yol).name, iz))
            yeni += 1
        except sqlite3.IntegrityError:
            tekrar += 1
    db.commit()
    return yeni, tekrar


def kategorile(db, kurallar):
    """Kurallar değişince bütün işlemleri yeniden dağıtır; kaç işlemin değiştiğini döndürür."""
    degisen = 0
    for i, aciklama, eski in db.execute("SELECT id, aciklama, kategori FROM islem").fetchall():
        yeni = kategori_bul(aciklama, kurallar)
        if yeni != eski:
            db.execute("UPDATE islem SET kategori=? WHERE id=?", (yeni, i))
            degisen += 1
    db.commit()
    return degisen


def onceki_ay(ay):
    y, m = map(int, ay.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def ozet(db, ay):
    """[(kategori, gider_kurus, adet, onceki_ay_kurus)], gelir, gider — hepsi kuruş."""
    def giderler(a):
        return {k: (-t, n) for k, t, n in db.execute(
            "SELECT kategori, SUM(kurus), COUNT(*) FROM islem WHERE tarih LIKE ? AND kurus < 0 GROUP BY kategori",
            (a + "-%",))}
    bu, once = giderler(ay), giderler(onceki_ay(ay))
    satirlar = sorted(((k, t, n, once.get(k, (0, 0))[0]) for k, (t, n) in bu.items()), key=lambda r: -r[1])
    gelir = db.execute("SELECT COALESCE(SUM(kurus), 0) FROM islem WHERE tarih LIKE ? AND kurus > 0",
                       (ay + "-%",)).fetchone()[0]
    return satirlar, gelir, sum(r[1] for r in satirlar)


def degisim(bu, once):
    if not once:
        return "yeni"
    y = round((bu - once) * 100 / once)
    return "aynı" if y == 0 else (f"↑%{y}" if y > 0 else f"↓%{-y}")


def ozet_yaz(db, ay, genislik=24):
    satirlar, gelir, gider = ozet(db, ay)
    print(f"{ay} · gelir {tl(gelir)} · gider {tl(gider)} · kalan {tl(gelir - gider)} TL")
    en = max((r[1] for r in satirlar), default=1)
    for k, t, n, once in satirlar:
        cubuk = "█" * max(1, round(t * genislik / en))
        print(f"{k:<10} {cubuk:<{genislik}} {tl(t):>10} TL ({n:>2})  {degisim(t, once)}")


def rapor(db, ay, yol):
    """Tek dosyalık HTML rapor: SVG çubuk grafik. Kategori adları HTML'e kaçışlı yazılır."""
    satirlar, gelir, gider = ozet(db, ay)
    en = max((r[1] for r in satirlar), default=1)
    cubuklar = []
    for i, (k, t, n, once) in enumerate(satirlar):
        y = 20 + i * 44
        w = max(4, round(t * 520 / en))
        cubuklar.append(f'<text x="0" y="{y + 22}">{escape(k)}</text>'
                        f'<rect x="130" y="{y}" width="{w}" height="30" rx="6" fill="#ff791a"/>'
                        f'<text x="{140 + w}" y="{y + 22}">{tl(t)} TL · {degisim(t, once)}</text>')
    yuk = 30 + len(satirlar) * 44
    Path(yol).write_text(f"""<!doctype html><meta charset="utf-8"><title>Harcama raporu {escape(ay)}</title>
<style>body{{font-family:system-ui,sans-serif;background:#101014;color:#f0eeea;margin:32px}}
.k{{display:inline-block;background:#1e1c20;border-radius:12px;padding:12px 18px;margin-right:10px}}
svg text{{fill:#f0eeea;font-size:17px}}</style>
<h1>Harcama raporu · {escape(ay)}</h1>
<p><span class="k">Gelir <b>{tl(gelir)} TL</b></span><span class="k">Gider <b>{tl(gider)} TL</b></span>
<span class="k">Kalan <b>{tl(gelir - gider)} TL</b></span></p>
<svg width="900" height="{yuk}" role="img" aria-label="Kategori giderleri">{''.join(cubuklar)}</svg>
""", encoding="utf-8")
    return yol


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, komut = baglan(), argv[1]
    if komut == "ice-aktar":
        for yol in argv[2:]:
            yeni, tekrar = ice_aktar(db, yol, kurallari_oku())
            print(f"{yol}: {yeni} yeni işlem, {tekrar} tekrar atlandı")
    elif komut == "ozet":
        ozet_yaz(db, argv[2])
    elif komut == "diger":
        for tarih, aciklama, kurus in db.execute(
                "SELECT tarih, aciklama, kurus FROM islem WHERE kategori='Diğer' AND tarih LIKE ? ORDER BY tarih",
                (argv[2] + "-%",)):
            print(tarih, f"{tl(kurus):>10}", aciklama)
    elif komut == "kategorile":
        print(kategorile(db, kurallari_oku()), "işlemin kategorisi değişti")
    elif komut == "rapor":
        print("yazıldı:", rapor(db, argv[2], argv[3] if len(argv) > 3 else f"rapor-{argv[2]}.html"))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
