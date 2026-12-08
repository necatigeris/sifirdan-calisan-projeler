"""Site Nöbetçisi: sitelerini dakikada bir yoklar, çökünce haber verir.

Sadece Python standart kütüphanesi. Kullanım:
    python3 nobetci.py kontrol          # bir tur yokla
    python3 nobetci.py izle 60          # 60 saniyede bir yokla
    python3 nobetci.py panel 8080       # durum sayfası (127.0.0.1)
"""
import http.client
import json
import socket
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlsplit, urlunsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape

ESIK = 2          # kaç ardışık hata "ÇÖKTÜ" sayılır (tek hatada alarm yok)
ZAMAN_ASIMI = 5   # saniye
YAVAS_MS = 2000   # bundan yavaş cevap "yavaş" sayılır


def baglan(yol="nobetci.db"):
    db = sqlite3.connect(yol)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS yoklama(
        id INTEGER PRIMARY KEY, site TEXT, zaman REAL,
        basarili INTEGER, kod INTEGER, ms INTEGER, hata TEXT);
    CREATE TABLE IF NOT EXISTS durum(
        site TEXT PRIMARY KEY, hal TEXT, ardisik_hata INTEGER, degisim REAL);
    """)
    return db


def guvenli_adres(url):
    """Türkçe karakterli yolu tarayıcı gibi kodlar: /ürünler -> /%C3%BCr%C3%BCnler"""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, quote(p.path, safe="/%:@"),
                       quote(p.query, safe="=&%+"), p.fragment))


def yokla(url, zaman_asimi=ZAMAN_ASIMI):
    """Bir adresi bir kez dener. Sonuç: (basarili, kod, ms, hata)."""
    t0 = time.monotonic()
    try:
        istek = urllib.request.Request(guvenli_adres(url), headers={"User-Agent": "site-nobetcisi/1.0"})
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as c:
            c.read(1024)
            kod = c.status
        ms = int((time.monotonic() - t0) * 1000)
        return (200 <= kod < 400, kod, ms, None)
    except urllib.error.HTTPError as e:          # 4xx / 5xx
        return (False, e.code, int((time.monotonic() - t0) * 1000), f"HTTP {e.code}")
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        sebep = getattr(e, "reason", e)
        metin = "zaman aşımı" if isinstance(sebep, (socket.timeout, TimeoutError)) else str(sebep)
        return (False, None, int((time.monotonic() - t0) * 1000), metin)
    except (http.client.HTTPException, OSError, ValueError) as e:   # HTTP olmayan cevap vb.
        return (False, None, int((time.monotonic() - t0) * 1000), f"geçersiz cevap: {type(e).__name__}")


def isle(db, site, sonuc, simdi=None):
    """Sonucu kaydeder; durum değiştiyse olay döndürür ('COKTU' / 'DUZELDI' / None)."""
    simdi = simdi or time.time()
    basarili, kod, ms, hata = sonuc
    db.execute("INSERT INTO yoklama(site,zaman,basarili,kod,ms,hata) VALUES(?,?,?,?,?,?)",
               (site, simdi, int(basarili), kod, ms, hata))
    satir = db.execute("SELECT hal, ardisik_hata FROM durum WHERE site=?", (site,)).fetchone()
    hal, ardisik = satir if satir else ("AYAKTA", 0)
    olay = None
    if basarili:
        if hal == "COKTU":
            olay = "DUZELDI"
        hal, ardisik = "AYAKTA", 0
    else:
        ardisik += 1
        if hal == "AYAKTA" and ardisik >= ESIK:
            hal, olay = "COKTU", "COKTU"
    db.execute("INSERT INTO durum(site,hal,ardisik_hata,degisim) VALUES(?,?,?,?) "
               "ON CONFLICT(site) DO UPDATE SET hal=excluded.hal, ardisik_hata=excluded.ardisik_hata, "
               "degisim=CASE WHEN durum.hal<>excluded.hal THEN excluded.degisim ELSE durum.degisim END",
               (site, hal, ardisik, simdi))
    db.commit()
    return olay


def calisma_orani(db, site, saat=24, simdi=None):
    simdi = simdi or time.time()
    r = db.execute("SELECT COUNT(*), SUM(basarili), AVG(CASE WHEN basarili THEN ms END) "
                   "FROM yoklama WHERE site=? AND zaman>=?", (site, simdi - saat * 3600)).fetchone()
    toplam, iyi, ort = r
    if not toplam:
        return None, None
    return round(100 * (iyi or 0) / toplam, 2), (int(ort) if ort else None)


def bildir(webhook, metin):
    """Alarmı bir webhook'a JSON olarak yollar (Discord/Slack/kendi sunucun)."""
    if not webhook:
        print("ALARM:", metin)
        return
    veri = json.dumps({"content": metin, "text": metin}).encode()
    istek = urllib.request.Request(webhook, data=veri, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(istek, timeout=5).read()
    except Exception as e:  # alarm gidemezse nöbetçi durmasın
        print("ALARM GÖNDERİLEMEDİ:", e, "|", metin)


def tur(db, ayar):
    olaylar = []
    for s in ayar["siteler"]:
        try:   # tek bir site nöbetçiyi durdurmasın
            sonuc = yokla(s["url"], ayar.get("zaman_asimi", ZAMAN_ASIMI))
        except Exception as e:
            sonuc = (False, None, 0, f"beklenmeyen hata: {type(e).__name__}")
        olay = isle(db, s["ad"], sonuc)
        if olay:
            neden = sonuc[3] or f"HTTP {sonuc[1]}"
            metin = (f"🔴 {s['ad']} ÇÖKTÜ ({neden})" if olay == "COKTU"
                     else f"🟢 {s['ad']} yeniden ayakta ({sonuc[2]} ms)")
            bildir(ayar.get("webhook"), metin)
            olaylar.append((s["ad"], olay))
    return olaylar


def panel_html(db, ayar):
    satirlar = []
    for s in ayar["siteler"]:
        d = db.execute("SELECT hal FROM durum WHERE site=?", (s["ad"],)).fetchone()
        son = db.execute("SELECT basarili, ms, hata FROM yoklama WHERE site=? ORDER BY id DESC LIMIT 1",
                         (s["ad"],)).fetchone()
        oran, ort = calisma_orani(db, s["ad"])
        hal = d[0] if d else "BİLİNMİYOR"
        renk = {"AYAKTA": "#2ecc71", "COKTU": "#e74c3c"}.get(hal, "#888")
        yavas = son and son[0] and son[1] and son[1] > YAVAS_MS
        not_ = escape(son[2]) if son and son[2] else ("yavaş" if yavas else "")
        satirlar.append(
            f"<tr><td><span class=n style='background:{renk}'></span>{escape(s['ad'])}</td>"
            f"<td>{'AYAKTA' if hal == 'AYAKTA' else 'ÇÖKTÜ' if hal == 'COKTU' else hal}</td>"
            f"<td>{'' if oran is None else f'%{oran}'}</td><td>{'' if ort is None else f'{ort} ms'}</td>"
            f"<td>{not_}</td></tr>")
    return ("<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=30>"
            "<title>Site Nöbetçisi</title><style>body{font-family:sans-serif;background:#111;color:#eee;"
            "padding:2em}table{border-collapse:collapse}td,th{padding:.6em 1.2em;border-bottom:1px solid #333;"
            "text-align:left}.n{display:inline-block;width:.8em;height:.8em;border-radius:50%;margin-right:.6em}"
            "</style><h1>Site Nöbetçisi</h1><table><tr><th>Site</th><th>Durum</th><th>24 saat</th>"
            "<th>Ort. cevap</th><th>Not</th></tr>" + "".join(satirlar) + "</table>")


def panel(ayar, port=8080, db_yol="nobetci.db"):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            db = baglan(db_yol)
            govde = panel_html(db, ayar).encode()
            db.close()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(govde)

        def log_message(self, *a):
            pass
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def main(argv):
    ayar = json.load(open("siteler.json", encoding="utf-8"))
    komut = argv[1] if len(argv) > 1 else "kontrol"
    if komut == "kontrol":
        db = baglan()
        print(tur(db, ayar) or "değişiklik yok")
    elif komut == "izle":
        aralik = int(argv[2]) if len(argv) > 2 else 60
        db = baglan()
        while True:
            tur(db, ayar)
            time.sleep(aralik)
    elif komut == "panel":
        panel(ayar, int(argv[2]) if len(argv) > 2 else 8080)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
