"""Komut satırından not defteri: SQLite FTS5 ile tam metin arama, etiketler, Markdown'a dışa aktarma.

Sadece Python standart kütüphanesi + SQLite. Kullanım:
    python3 notlar.py ekle "Sunucu şifresi değişti #iş"     # ilk satır başlık, #kelime etiket
    python3 notlar.py ekle - -e fikir < uzun_not.txt         # metni dosyadan / stdin'den al
    python3 notlar.py ara toplanti                          # Türkçe harf yazmasan da bulur
    python3 notlar.py ara "fatura son" -e ev                # iki kelime birden + etiket filtresi
    python3 notlar.py liste [-e etiket]                     # son notlar
    python3 notlar.py goster 3 | duzenle 3 "yeni metin" | sil 3
    python3 notlar.py etiketler                             # etiketler ve not sayıları
    python3 notlar.py disa-aktar yedek/                     # her not bir .md dosyası
    python3 notlar.py yeniden-dizinle                       # arama dizinini notlardan baştan kur
Veritabanı: NOTLAR_DB ortam değişkeni, yoksa ~/.notlar.db
"""
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

# Türkçe harfleri sade hâline çevirir. Her karakter yine tek karakter olur:
# böylece eşleşen yerin konumu orijinal metinde de aynıdır (vurgulamak için).
TR = str.maketrans("İIıÇĞÖŞÜçğöşüÂÎÛâîû", "iiicgosucgosuaiuaiu")


def sade(metin):
    """'İSTANBUL Toplantısı' -> 'istanbul toplantisi' (uzunluk aynı kalır)."""
    return metin.translate(TR).lower()


def kucuk(metin):
    """Türkçe küçük harf: 'İŞ' -> 'iş', 'IŞIK' -> 'ışık' (Python'un lower()'ı 'İ'yi 'i̇' yapar)."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def baglan(yol=None):
    yol = yol or os.environ.get("NOTLAR_DB") or Path.home() / ".notlar.db"
    db = sqlite3.connect(yol)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS notlar(
            id INTEGER PRIMARY KEY, baslik TEXT, govde TEXT, olusturma TEXT, guncelleme TEXT);
        CREATE TABLE IF NOT EXISTS etiketler(not_id INTEGER, ad TEXT, UNIQUE(not_id, ad));
        CREATE VIRTUAL TABLE IF NOT EXISTS dizin USING fts5(baslik, govde, etiket);
    """)
    return db


# ---------- yazma: notlar tablosu ve arama dizini AYNI işlemde güncellenir ----------
def _etiketler(metin, ek=()):
    return sorted({kucuk(e) for e in re.findall(r"#(\w+)", metin)} | {kucuk(e.lstrip("#")) for e in ek})


def _dizinle(db, not_id):
    baslik, govde = db.execute("SELECT baslik, govde FROM notlar WHERE id=?", (not_id,)).fetchone()
    etiket = " ".join(sade(r[0]) for r in db.execute("SELECT ad FROM etiketler WHERE not_id=?", (not_id,)))
    db.execute("DELETE FROM dizin WHERE rowid=?", (not_id,))
    db.execute("INSERT INTO dizin(rowid, baslik, govde, etiket) VALUES(?,?,?,?)",
               (not_id, sade(baslik), sade(govde), etiket))


def _kaydet_etiketler(db, not_id, metin, ek=()):
    db.execute("DELETE FROM etiketler WHERE not_id=?", (not_id,))
    db.executemany("INSERT INTO etiketler VALUES(?,?)", [(not_id, e) for e in _etiketler(metin, ek)])


def ekle(db, metin, etiket=()):
    metin = metin.strip()
    if not metin:
        raise ValueError("boş not eklenmez")
    baslik, _, govde = metin.partition("\n")
    simdi = datetime.now().isoformat(timespec="seconds")
    with db:   # ya hepsi yazılır ya hiçbiri
        not_id = db.execute("INSERT INTO notlar(baslik, govde, olusturma, guncelleme) VALUES(?,?,?,?)",
                            (baslik.strip(), govde.strip(), simdi, simdi)).lastrowid
        _kaydet_etiketler(db, not_id, metin, etiket)
        _dizinle(db, not_id)
    return not_id


def duzenle(db, not_id, metin, etiket=()):
    baslik, _, govde = metin.strip().partition("\n")
    with db:
        if not db.execute("UPDATE notlar SET baslik=?, govde=?, guncelleme=? WHERE id=?",
                          (baslik.strip(), govde.strip(), datetime.now().isoformat(timespec="seconds"),
                           not_id)).rowcount:
            raise KeyError(f"not yok: {not_id}")
        _kaydet_etiketler(db, not_id, metin, etiket)
        _dizinle(db, not_id)


def sil(db, not_id):
    with db:
        n = db.execute("DELETE FROM notlar WHERE id=?", (not_id,)).rowcount
        db.execute("DELETE FROM etiketler WHERE not_id=?", (not_id,))
        db.execute("DELETE FROM dizin WHERE rowid=?", (not_id,))
    return n


def yeniden_dizinle(db):
    """Dizin bozulduysa ya da eski bir sürümle yazıldıysa: notlardan baştan kurar."""
    with db:
        db.execute("DELETE FROM dizin")
        ids = [r[0] for r in db.execute("SELECT id FROM notlar")]
        for not_id in ids:
            _dizinle(db, not_id)
    return len(ids)


# ---------- arama ----------
def sorgu_kur(metin):
    """Kullanıcının yazdığını güvenli bir FTS5 sorgusuna çevirir.
    "Ali'nin e-posta" -> '"ali"* AND "nin"* AND "e"* AND "posta"*'
    Kelimeler tırnak içinde olduğu için ' - + ? gibi işaretler sorgu dili sanılmaz;
    sondaki * ön ek araması: 'toplanti' 'toplantısı'nı da bulur."""
    kelimeler = re.findall(r"\w+", sade(metin))
    return " AND ".join(f'"{k}"*' for k in kelimeler)


def ara(db, metin, etiket=None, sinir=10):
    sorgu = sorgu_kur(metin)
    if not sorgu:
        return []
    sql = """SELECT n.id, n.baslik, n.govde, bm25(dizin, 10.0, 1.0, 5.0) AS skor
             FROM dizin JOIN notlar n ON n.id = dizin.rowid
             WHERE dizin MATCH ?"""
    arg = [sorgu]
    if etiket:
        sql += " AND n.id IN (SELECT not_id FROM etiketler WHERE ad=?)"
        arg.append(kucuk(etiket.lstrip("#")))
    sql += " ORDER BY skor LIMIT ?"   # bm25: küçük skor = daha iyi eşleşme; başlık 10 kat ağır
    return db.execute(sql, arg + [sinir]).fetchall()


def vurgula(metin, sorgu_metni, genislik=70):
    """Eşleşen kelimeleri [köşeli parantez] içinde, çevresiyle birlikte gösterir."""
    s, yerler = sade(metin), set()
    for k in re.findall(r"\w+", sade(sorgu_metni)):
        m = re.search(r"\b" + re.escape(k) + r"\w*", s)
        if m:
            yerler.add(m.span())
    if not yerler:
        return " ".join(metin.split())[:genislik]
    yerler = sorted(yerler)
    bas = yerler[0][0]
    bas = metin.rfind(" ", 0, bas - 20) + 1 if bas > 25 else 0   # kelime ortasından başlama
    parca, son = "", bas
    for a, z in yerler:
        if a >= son:
            parca += metin[son:a] + "[" + metin[a:z] + "]"
            son = z
    parca += metin[son:son + genislik]
    return ("…" if bas else "") + " ".join(parca.split())[:genislik + 10]


def liste(db, etiket=None, sinir=20):
    sql = "SELECT id, baslik, guncelleme FROM notlar"
    arg = []
    if etiket:
        sql += " WHERE id IN (SELECT not_id FROM etiketler WHERE ad=?)"
        arg.append(kucuk(etiket.lstrip("#")))
    return db.execute(sql + " ORDER BY guncelleme DESC, id DESC LIMIT ?", arg + [sinir]).fetchall()


def etiket_sayilari(db):
    return db.execute("SELECT ad, COUNT(*) FROM etiketler GROUP BY ad ORDER BY COUNT(*) DESC, ad").fetchall()


# ---------- dışa aktarma ----------
def dosya_adi(not_id, baslik):
    ad = re.sub(r"[^a-z0-9]+", "-", sade(baslik)).strip("-")[:40] or "not"
    return f"{not_id:04d}-{ad}.md"


def disa_aktar(db, klasor):
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    n = 0
    for not_id, baslik, govde, olusturma in db.execute(
            "SELECT id, baslik, govde, olusturma FROM notlar ORDER BY id"):
        etiket = [r[0] for r in db.execute("SELECT ad FROM etiketler WHERE not_id=?", (not_id,))]
        on = f"---\nid: {not_id}\ntarih: {olusturma}\netiketler: [{', '.join(etiket)}]\n---\n"
        (klasor / dosya_adi(not_id, baslik)).write_text(f"{on}# {baslik}\n\n{govde}\n", encoding="utf-8")
        n += 1
    return n


# ---------- komut satırı ----------
def _secenek(argv, ad):
    """-e etiket gibi seçenekleri argv'den ayırır: (değerler, kalan)."""
    deger, kalan, i = [], [], 0
    while i < len(argv):
        if argv[i] == ad and i + 1 < len(argv):
            deger.append(argv[i + 1]); i += 2
        else:
            kalan.append(argv[i]); i += 1
    return deger, kalan


def main(argv):
    etiket, argv = _secenek(argv[1:], "-e")
    komut, args = (argv[0], argv[1:]) if argv else ("", [])
    db = baglan()
    if komut == "ekle" and args:
        metin = sys.stdin.read() if args[0] == "-" else " ".join(args)
        print(f"eklendi: #{ekle(db, metin, etiket)}")
    elif komut == "ara" and args:
        sonuc = ara(db, " ".join(args), etiket[0] if etiket else None)
        for not_id, baslik, govde, skor in sonuc:
            print(f"#{not_id:<3} {baslik}")
            print(f"     {vurgula(baslik + ' ' + govde, ' '.join(args))}")
        print(f"{len(sonuc)} sonuç")
    elif komut == "liste":
        for not_id, baslik, zaman in liste(db, etiket[0] if etiket else None):
            print(f"#{not_id:<3} {zaman[:16].replace('T', ' ')}  {baslik}")
    elif komut == "goster" and args:
        r = db.execute("SELECT baslik, govde, guncelleme FROM notlar WHERE id=?", (int(args[0]),)).fetchone()
        if not r:
            print(f"not yok: {args[0]}"); return 1
        etk = [e for (e,) in db.execute("SELECT ad FROM etiketler WHERE not_id=?", (int(args[0]),))]
        print(f"# {r[0]}\n{r[1]}\n-- {r[2][:16].replace('T', ' ')} · etiketler: {', '.join(etk) or '-'}")
    elif komut == "duzenle" and len(args) >= 2:
        duzenle(db, int(args[0]), sys.stdin.read() if args[1] == "-" else " ".join(args[1:]), etiket)
        print(f"güncellendi: #{args[0]}")
    elif komut == "sil" and args:
        print("silindi" if sil(db, int(args[0])) else f"not yok: {args[0]}")
    elif komut == "etiketler":
        for ad, n in etiket_sayilari(db):
            print(f"#{ad:<12} {n} not")
    elif komut == "disa-aktar" and args:
        print(f"{disa_aktar(db, args[0])} not yazıldı: {args[0]}")
    elif komut == "yeniden-dizinle":
        print(f"{yeniden_dizinle(db)} not yeniden dizinlendi")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
