"""Bildirim Botu: her gün kısa bir özet hazırlar; e-posta ve/veya webhook ile gönderir.

Sadece Python standart kütüphanesi + SQLite. Kullanım:
    python3 bildirim.py onizle           # özeti ekrana yaz, hiçbir yere gönderme
    python3 bildirim.py gonder           # bugünün özetini gönder (her kanala günde bir kez)
    python3 bildirim.py gonder --zorla   # bugün gönderilmiş olsa da yeniden gönder
    python3 bildirim.py gecmis           # son gönderimler
Ayarlar ayarlar.json'da. Şifre ve webhook adresi dosyaya değil ortam değişkenine yazılabilir.
"""
import json
import os
import shutil
import smtplib
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path

ZAMAN_ASIMI = 10   # saniye: cevap vermeyen servis botu kilitlemesin


def ayarlari_oku(yol="ayarlar.json"):
    return json.loads(Path(yol).read_text(encoding="utf-8"))


# ---------- kaynaklar: her biri (başlık, [satırlar], uyarı sayısı) döndürür ----------
def disk(ayar, bugun, kullanim=shutil.disk_usage):
    esik, satirlar, uyari = ayar.get("esik", 90), [], 0
    for yol in ayar["yollar"]:
        u = kullanim(yol)
        yuzde = u.used * 100 // u.total
        uyari += yuzde >= esik
        satirlar.append(f"{'UYARI' if yuzde >= esik else 'tamam'}  {yol}: %{yuzde} dolu, {u.free / 1024 ** 3:.1f} GB boş")
    return "Disk", satirlar, uyari


def yeni_dosyalar(ayar, bugun):
    saat, klasor = ayar.get("saat", 24), Path(ayar["klasor"])
    sinir = time.time() - saat * 3600
    yeni = sorted((p for p in klasor.rglob("*") if p.is_file() and p.stat().st_mtime >= sinir),
                  key=lambda p: p.stat().st_mtime)
    return "Yeni dosyalar", [f"{len(yeni)} yeni dosya · {klasor} · son {saat} saat"] + \
        [f"  {p.relative_to(klasor)}" for p in yeni[-5:]], 0


def log_hatalari(ayar, bugun):
    kelime = ayar.get("kelime", "ERROR")
    satirlar = Path(ayar["dosya"]).read_text(encoding="utf-8", errors="replace").splitlines()
    eslesen = [s.strip() for s in satirlar[-ayar.get("son_satir", 1000):] if kelime in s]
    ozet = [f"{len(eslesen)} satırda {kelime} · {ayar['dosya']}"]
    if eslesen:
        ozet.append(f"  son: {eslesen[-1][:110]}")
    return "Log", ozet, int(bool(eslesen))


def hatirlatmalar(ayar, bugun):
    gun, yakin = ayar.get("gun", 3), []
    for tarih, metin in sorted(ayar["liste"].items()):
        kalan = (date.fromisoformat(tarih) - bugun).days
        if 0 <= kalan <= gun:
            yakin.append(f"{'BUGÜN' if kalan == 0 else f'{kalan} gün sonra'}: {metin} ({tarih})")
    return "Hatırlatmalar", yakin or ["yaklaşan yok"], len(yakin)


KAYNAKLAR = {"disk": disk, "yeni_dosyalar": yeni_dosyalar, "log": log_hatalari, "hatirlatma": hatirlatmalar}


def ozet_olustur(ayarlar, bugun=None):
    """(konu, metin, uyarı sayısı). Bir kaynak bozulsa da özet yine hazırlanır."""
    bugun = bugun or date.today()
    bolumler, toplam = [], 0
    for k in ayarlar["kaynaklar"]:
        try:
            baslik, satirlar, uyari = KAYNAKLAR[k["tur"]](k, bugun)
        except Exception as e:
            baslik, satirlar, uyari = k["tur"], [f"okunamadı: {type(e).__name__}: {e}"], 1
        toplam += uyari
        bolumler.append(f"■ {baslik}\n" + "\n".join(satirlar))
    konu = f"Günlük özet · {bugun:%d.%m.%Y} · " + (f"{toplam} uyarı" if toplam else "her şey yolunda")
    return konu, "\n\n".join(bolumler), toplam


# ---------- kanallar ----------
def gizli(k, alan):
    """{"sifre_ortam": "SMTP_SIFRE"} -> şifreyi ortam değişkeninden okur; dosyada açık durmaz."""
    if alan + "_ortam" in k:
        deger = os.environ.get(k[alan + "_ortam"])
        if not deger:
            raise RuntimeError(f"ortam değişkeni tanımlı değil: {k[alan + '_ortam']}")
        return deger
    return k.get(alan)


def eposta(k, konu, metin):
    msg = EmailMessage()   # Türkçe konu ve gövdeyi doğru kodlar (UTF-8)
    msg["Subject"], msg["From"], msg["To"] = konu, k["kimden"], ", ".join(k["kime"])
    msg.set_content(metin)
    with smtplib.SMTP(k["sunucu"], k.get("port", 587), timeout=k.get("zaman_asimi", ZAMAN_ASIMI)) as s:
        if k.get("starttls", True):
            s.starttls()
        sifre = gizli(k, "sifre")
        if sifre:
            s.login(k["kullanici"], sifre)
        s.send_message(msg)
    return "gönderildi"


def webhook(k, konu, metin):
    alan = "text" if k.get("bicim") == "slack" else "content"   # Slack: text, Discord: content
    govde = json.dumps({alan: f"{konu}\n\n{metin}"[:1900]}, ensure_ascii=False).encode()
    istek = urllib.request.Request(gizli(k, "url"), data=govde, method="POST",
                                   headers={"Content-Type": "application/json", "User-Agent": "bildirim-botu/1.0"})
    with urllib.request.urlopen(istek, timeout=k.get("zaman_asimi", ZAMAN_ASIMI)) as y:
        return f"HTTP {y.status}"


KANALLAR = {"eposta": eposta, "webhook": webhook}


def dene(is_, deneme=3, bekle=2, uyku=time.sleep):
    """Geçici hatada bekleyip yeniden dener (2 sn, 4 sn...). 4xx gibi kalıcı hatada beklemez."""
    for n in range(1, deneme + 1):
        try:
            return is_()
        except (urllib.error.HTTPError, smtplib.SMTPAuthenticationError) as e:
            if isinstance(e, smtplib.SMTPAuthenticationError) or e.code < 500 or n == deneme:
                raise
        except Exception:
            if n == deneme:
                raise
        uyku(bekle * 2 ** (n - 1))


def baglan(yol="bildirim.db"):
    db = sqlite3.connect(yol)
    db.execute("""CREATE TABLE IF NOT EXISTS gonderim(
        id INTEGER PRIMARY KEY, gun TEXT, kanal TEXT, durum TEXT, zaman TEXT, ayrinti TEXT)""")
    return db


def gonder(ayarlar, db, bugun=None, zorla=False, uyku=time.sleep):
    """Her kanala günde bir kez. Bir kanal hata verirse diğerleri yine gider;
    hatalı kanal bir sonraki çalıştırmada yeniden denenir. {kanal: (durum, ayrıntı)}"""
    bugun = bugun or date.today()
    konu, metin, _ = ozet_olustur(ayarlar, bugun)
    sonuc = {}
    for k in ayarlar["kanallar"]:
        ad = k.get("ad", k["tur"])
        if not zorla and db.execute("SELECT 1 FROM gonderim WHERE gun=? AND kanal=? AND durum='ok'",
                                    (bugun.isoformat(), ad)).fetchone():
            sonuc[ad] = ("atlandı", "bugün zaten gönderildi")
            continue
        try:
            durum, ayrinti = "ok", dene(lambda: KANALLAR[k["tur"]](k, konu, metin),
                                        k.get("deneme", 3), k.get("bekle", 2), uyku)
        except Exception as e:
            durum, ayrinti = "hata", f"{type(e).__name__}: {e}"
        db.execute("INSERT INTO gonderim(gun, kanal, durum, zaman, ayrinti) VALUES(?,?,?,?,?)",
                   (bugun.isoformat(), ad, durum, datetime.now().isoformat(timespec="seconds"), ayrinti))
        db.commit()
        sonuc[ad] = (durum, ayrinti)
    return sonuc


def main(argv):
    if len(argv) < 2 or argv[1] not in ("onizle", "gonder", "gecmis"):
        print(__doc__)
        return 1
    if argv[1] == "gecmis":
        for r in baglan().execute("SELECT zaman, kanal, durum, ayrinti FROM gonderim ORDER BY id DESC LIMIT 10"):
            print(*r, sep="  ")
        return 0
    ayarlar = ayarlari_oku()
    if argv[1] == "onizle":
        konu, metin, _ = ozet_olustur(ayarlar)
        print(konu, "-" * 40, metin, sep="\n")
        return 0
    hata = 0
    for ad, (durum, ayrinti) in gonder(ayarlar, baglan(), zorla="--zorla" in argv).items():
        print(f"{ad}: {durum} · {ayrinti}")
        hata += durum == "hata"
    return 1 if hata else 0   # cron/systemd hatayı çıkış kodundan anlar


if __name__ == "__main__":
    sys.exit(main(sys.argv))
