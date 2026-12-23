"""Fiyat takipçisi: ürün sayfasından fiyatı okur, geçmişi SQLite'ta saklar, fiyat düşünce haber verir.

Sadece Python standart kütüphanesi. Ürünler urunler.json'da, geçmiş fiyatlar.db'de durur.
Kullanım:
    python3 fiyat_takip.py kontrol           # her ürünü oku, kaydet, düşüşü bildir
    python3 fiyat_takip.py gecmis AD         # bir ürünün fiyat geçmişi
    python3 fiyat_takip.py liste             # ürünler: son fiyat, en düşük fiyat
Denemek için: python3 ornek_magaza.py &   (127.0.0.1:8081, uydurma ürünler)
Saati elle vermek için: kontrol --an "2026-12-20 09:00"
"""
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

KLASOR = Path(os.environ.get("FIYAT_KLASOR") or Path(__file__).resolve().parent)
AJAN = "fiyat-takip/1.0"
BICIM = "%Y-%m-%d %H:%M"


# ---------- fiyat metni -> kuruş (tam sayı) ----------
def kurusa_cevir(deger):
    """'1.299,90 TL', '1299.90', '₺49,9', Decimal('849.9') -> kuruş. Okunamazsa ValueError."""
    if isinstance(deger, (int, Decimal)):            # JSON sayısı (parse_float=Decimal)
        d = Decimal(deger)
    else:
        s = re.sub(r"[^\d.,]", "", str(deger))
        if not re.search(r"\d", s):
            raise ValueError(f"fiyat okunamadı: {deger!r}")
        nokta, virgul = s.rfind("."), s.rfind(",")
        if nokta >= 0 and virgul >= 0:               # ikisi de var: sondaki ondalık ayıracıdır
            ayrac = "," if virgul > nokta else "."
        else:                                        # tek ayraç: arkasında 1-2 rakam varsa ondalık
            ayrac = "," if virgul >= 0 else "." if nokta >= 0 else ""
            if ayrac and len(s) - s.rfind(ayrac) - 1 not in (1, 2):
                ayrac = ""                           # 1.299 ya da 1,299: binlik ayracı
        tam, kesir = s.rsplit(ayrac, 1) if ayrac else (s, "0")
        d = Decimal((re.sub(r"[.,]", "", tam) or "0") + "." + kesir)
    if d < 0:
        raise ValueError(f"eksi fiyat: {deger!r}")
    return int((d * 100).quantize(Decimal(1), ROUND_HALF_UP))


def tl(kurus):
    """129990 -> '1.299,90 TL'"""
    return f"{kurus // 100:,}".replace(",", ".") + f",{kurus % 100:02d} TL"


# ---------- sayfadan fiyatı bulmak ----------
class SayfaOkuyucu(HTMLParser):
    """JSON-LD bloklarını ve fiyat meta etiketlerini toplar; sayfanın geri kalanına bakmaz."""

    def __init__(self):
        super().__init__()
        self.jsonlar, self.meta, self._ld = [], {}, None

    def handle_starttag(self, etiket, nitelikler):
        a = dict(nitelikler)
        if etiket == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._ld = []
        elif etiket == "meta" and a.get("content"):
            ad = a.get("itemprop") or a.get("property")
            if ad in ("price", "product:price:amount", "availability", "product:availability"):
                self.meta.setdefault(ad, a["content"])

    def handle_data(self, veri):
        if self._ld is not None:
            self._ld.append(veri)

    def handle_endtag(self, etiket):
        if etiket == "script" and self._ld is not None:
            self.jsonlar.append("".join(self._ld))
            self._ld = None


def urunleri_bul(veri):
    """JSON-LD içindeki Product nesneleri (liste, @graph ve iç içe yapılar dahil)."""
    if isinstance(veri, list):
        for v in veri:
            yield from urunleri_bul(v)
    elif isinstance(veri, dict):
        tur = veri.get("@type")
        if "Product" in (tur if isinstance(tur, list) else [tur]):
            yield veri
        for v in veri.values():
            if isinstance(v, (list, dict)) and v is not veri.get("offers"):
                yield from urunleri_bul(v)


def tukendi(metin):
    return any(k in str(metin).lower() for k in ("outofstock", "soldout", "out of stock", "oos"))


def sayfa_oku(html):
    """{'fiyat': kuruş ya da None, 'stok': bool, 'kaynak': 'json-ld'|'meta', 'uyari': [...]}"""
    o = SayfaOkuyucu()
    o.feed(html)
    o.close()
    uyari = []
    for metin in o.jsonlar:
        try:
            veri = json.loads(metin, parse_float=Decimal)
        except json.JSONDecodeError as e:
            uyari.append(f"bozuk JSON-LD atlandı ({e.msg})")
            continue
        for urun in urunleri_bul(veri):
            teklifler = urun.get("offers") or []
            for t in teklifler if isinstance(teklifler, list) else [teklifler]:
                if tukendi(t.get("availability", "")):          # tükenen ürünün fiyatı yok sayılır
                    return {"fiyat": None, "stok": False, "kaynak": "json-ld", "uyari": uyari}
                fiyat = t.get("price", t.get("lowPrice"))
                if fiyat not in (None, ""):
                    return {"fiyat": kurusa_cevir(fiyat), "stok": True, "kaynak": "json-ld", "uyari": uyari}
    fiyat = o.meta.get("price") or o.meta.get("product:price:amount")
    if tukendi(o.meta.get("availability") or o.meta.get("product:availability") or ""):
        return {"fiyat": None, "stok": False, "kaynak": "meta", "uyari": uyari}
    if fiyat:
        return {"fiyat": kurusa_cevir(fiyat), "stok": True, "kaynak": "meta", "uyari": uyari}
    raise ValueError("sayfada fiyat yok (JSON-LD ya da fiyat meta etiketi bulunamadı)")


# ---------- ağ: nazik ol ----------
def getir(url, zaman_asimi=10):
    istek = urllib.request.Request(url, headers={"User-Agent": AJAN, "Accept-Language": "tr"})
    with urllib.request.urlopen(istek, timeout=zaman_asimi) as cevap:
        karakter = cevap.headers.get_content_charset() or "utf-8"
        return cevap.read(3_000_000).decode(karakter, "replace")


ROBOTS = {}


def izin_var_mi(url, zaman_asimi=10):
    """Sitenin robots.txt kuralları bu adrese izin veriyor mu? Site başına bir kez okunur."""
    p = urlsplit(url)
    kok = f"{p.scheme}://{p.netloc}"
    if kok not in ROBOTS:
        rp = RobotFileParser(kok + "/robots.txt")
        try:
            rp.parse(getir(kok + "/robots.txt", zaman_asimi).splitlines())
        except urllib.error.HTTPError as e:
            rp.disallow_all = e.code in (401, 403)   # 404: robots.txt yok, izin var
            rp.allow_all = not rp.disallow_all
        ROBOTS[kok] = rp
    return ROBOTS[kok].can_fetch(AJAN, url)


# ---------- geçmiş (SQLite) ----------
def baglan(klasor=None):
    db = sqlite3.connect(Path(klasor or KLASOR) / "fiyatlar.db")
    db.execute("""CREATE TABLE IF NOT EXISTS gecmis(
                      no INTEGER PRIMARY KEY, urun TEXT NOT NULL, zaman TEXT NOT NULL,
                      kurus INTEGER, stok INTEGER NOT NULL)""")   # kurus NULL: stokta yok
    return db


def kaydet(db, urun, zaman, sonuc, hedef=None):
    """Yeni ölçümü yazar; önceki fiyata göre ne olduğunu döndürür: (durum, haber_mi)."""
    onceki, en_dusuk = db.execute("SELECT (SELECT kurus FROM gecmis WHERE urun=? AND kurus IS NOT NULL ORDER BY no DESC LIMIT 1),"
                                  " MIN(kurus) FROM gecmis WHERE urun=?", (urun, urun)).fetchone()
    fiyat = sonuc["fiyat"]
    db.execute("INSERT INTO gecmis(urun, zaman, kurus, stok) VALUES(?,?,?,?)", (urun, zaman, fiyat, int(sonuc["stok"])))
    db.commit()
    if fiyat is None:
        return "stokta yok", False
    if onceki is None:
        return "ilk kayıt", False
    if fiyat == onceki:
        return "değişmedi", False
    fark = fiyat - onceki
    yuzde = f"{abs(fark) * 100 / onceki:.1f}".replace(".", ",")
    if fark > 0:
        return f"↑ {tl(fark)} (%{yuzde})", False
    durum = f"↓ {tl(-fark)} (%{yuzde})" + ("  en düşük" if fiyat < en_dusuk else "")
    if hedef is not None and fiyat > hedef:
        return durum + f"  (hedef {tl(hedef)})", False
    return durum, True


def haber_ver(ayar, metin, klasor):
    """Her haber haberler.txt'ye yazılır; webhook varsa ayrıca gönderilir. Webhook hatası işi durdurmaz."""
    with open(Path(klasor) / "haberler.txt", "a", encoding="utf-8") as f:
        f.write(metin + "\n")
    if ayar.get("webhook"):
        istek = urllib.request.Request(ayar["webhook"], json.dumps({"text": metin}).encode(),
                                       {"Content-Type": "application/json", "User-Agent": AJAN})
        try:
            urllib.request.urlopen(istek, timeout=10).close()
        except OSError as e:
            return f"webhook gönderilemedi: {e}"
    return None


def ayarlari_oku(klasor=None):
    ayar = json.loads((Path(klasor or KLASOR) / "urunler.json").read_text(encoding="utf-8"))
    for u in ayar["urunler"]:
        if u.get("hedef") is not None:
            u["hedef"] = kurusa_cevir(u["hedef"])
    return ayar


def kontrol(an=None, klasor=None, yaz=print):
    """Her ürünü bir kez okur. Hata olan ürün diğerlerini durdurmaz. Hata varsa 1 döner."""
    klasor = Path(klasor or KLASOR)
    ayar = ayarlari_oku(klasor)
    zaman = (an or datetime.now()).strftime(BICIM)
    bekle, son_istek, hata = ayar.get("bekle_sn", 1), {}, 0
    zaman_asimi = ayar.get("zaman_asimi_sn", 10)
    db = baglan(klasor)
    try:
        for u in ayar["urunler"]:
            ad, url = u["ad"], u["url"]
            try:
                if not izin_var_mi(url, zaman_asimi):
                    yaz(f"{ad:<9} atlandı: robots.txt izin vermiyor")
                    continue
                site = urlsplit(url).netloc
                gecen = time.monotonic() - son_istek.get(site, -1e9)
                if gecen < bekle:
                    time.sleep(bekle - gecen)        # aynı siteye art arda yüklenme
                son_istek[site] = time.monotonic()
                sonuc = sayfa_oku(getir(url, zaman_asimi))
            except (OSError, ValueError) as e:       # ağ hatası, zaman aşımı, fiyat yok
                hata = 1
                yaz(f"{ad:<9} HATA: {e}")
                continue
            for x in sonuc["uyari"]:
                yaz(f"{ad:<9} uyarı: {x}")
            durum, haber = kaydet(db, ad, zaman, sonuc, u.get("hedef"))
            fiyat = tl(sonuc["fiyat"]) if sonuc["fiyat"] is not None else "—"
            yaz(f"{ad:<9} {fiyat:>12}   {durum}" + ("  → HABER" if haber else ""))
            if haber:
                sorun = haber_ver(ayar, f"{zaman} {ad}: fiyat düştü, {fiyat} ({durum.split('  ')[0]}) {url}", klasor)
                if sorun:
                    yaz(f"{ad:<9} {sorun}")
    finally:
        db.close()
    return hata


# ---------- komut satırı ----------
def main(argv):
    komut, args = (argv[1], argv[2:]) if len(argv) > 1 else ("", [])
    an = datetime.strptime(args[args.index("--an") + 1], BICIM) if "--an" in args else None
    if komut == "kontrol":
        return kontrol(an)
    db = baglan()
    try:
        if komut == "gecmis" and args:
            satirlar = db.execute("SELECT zaman, kurus FROM gecmis WHERE urun=? ORDER BY no", (args[0],)).fetchall()
            if not satirlar:
                print("bu ürün için kayıt yok")
                return 1
            onceki = None
            for zaman, kurus in satirlar:
                ok = "" if kurus is None or onceki is None or kurus == onceki else "  ↓" if kurus < onceki else "  ↑"
                print(f"{zaman}   {tl(kurus) if kurus is not None else 'stokta yok':>12}{ok}")
                onceki = kurus if kurus is not None else onceki
            fiyatlar = [(k, z) for z, k in satirlar if k is not None]
            if fiyatlar:
                print(f"en düşük {tl(min(fiyatlar)[0])} ({min(fiyatlar)[1][:10]}) · en yüksek {tl(max(fiyatlar)[0])}")
        elif komut == "liste":
            for urun, son, en_dusuk, n in db.execute(
                    "SELECT urun, (SELECT kurus FROM gecmis g WHERE g.urun=gecmis.urun ORDER BY no DESC LIMIT 1),"
                    " MIN(kurus), COUNT(*) FROM gecmis GROUP BY urun ORDER BY urun"):
                son = tl(son) if son is not None else "stokta yok"
                print(f"{urun:<9} son {son:>12}   en düşük {tl(en_dusuk) if en_dusuk else '—':>12}   {n} kayıt")
        else:
            print(__doc__)
            return 1
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
