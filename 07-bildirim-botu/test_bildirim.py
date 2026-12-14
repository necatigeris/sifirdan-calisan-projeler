"""15 test. Gerçek e-posta hesabı ya da internet gerekmez: yerel_alici.py 127.0.0.1'de boş portlarda açılır."""
import os
import sqlite3
import tempfile
import time
import unittest
from collections import namedtuple
from datetime import date
from pathlib import Path

import bildirim
import yerel_alici

BUGUN = date(2026, 12, 14)
Kullanim = namedtuple("Kullanim", "total used free")


class Temel(unittest.TestCase):
    def setUp(self):
        self.eski = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        self.smtp, self.web = yerel_alici.baslat(0, 0)
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE gonderim(id INTEGER PRIMARY KEY, gun TEXT, kanal TEXT, durum TEXT, zaman TEXT, ayrinti TEXT)")
        self.uykular = []

    def tearDown(self):
        for s in (self.smtp, self.web):
            s.shutdown()
            s.server_close()
        yerel_alici.WebhookIsleyici.sessiz = yerel_alici.WebhookIsleyici.hata_sayisi = 0
        os.chdir(self.eski)
        self.tmp.cleanup()

    def ayarlar(self, kanallar=("webhook", "eposta"), **webhook_ek):
        k = []
        if "webhook" in kanallar:
            k.append(dict({"tur": "webhook", "url": f"http://127.0.0.1:{self.web.server_address[1]}/",
                           "zaman_asimi": 1, "deneme": 2, "bekle": 1}, **webhook_ek))
        if "eposta" in kanallar:
            k.append({"tur": "eposta", "sunucu": "127.0.0.1", "port": self.smtp.server_address[1], "starttls": False,
                      "kimden": "bot@example.com", "kime": ["ben@example.com"], "zaman_asimi": 2})
        return {"kaynaklar": [{"tur": "hatirlatma", "gun": 3, "liste": {"2026-12-15": "Kira ödemesi"}}], "kanallar": k}

    def gonder(self, ayarlar, **kw):
        return bildirim.gonder(ayarlar, self.db, BUGUN, uyku=self.uykular.append, **kw)

    def gelen(self):
        return sorted(p.read_text(encoding="utf-8") for p in Path("gelen").glob("*.txt")) if Path("gelen").exists() else []


class Kaynaklar(Temel):
    def test_01_disk_esik_uyarisi(self):
        dolu = lambda yol: Kullanim(100 * 2**30, 93 * 2**30, 7 * 2**30)
        baslik, satirlar, uyari = bildirim.disk({"yollar": ["/"], "esik": 90}, BUGUN, kullanim=dolu)
        self.assertEqual(uyari, 1)
        self.assertEqual(satirlar[0], "UYARI  /: %93 dolu, 7.0 GB boş")

    def test_02_yeni_dosyalar_son_24_saat(self):
        Path("k").mkdir()
        Path("k/yeni.txt").write_text("a")
        Path("k/eski.txt").write_text("b")
        iki_gun_once = time.time() - 48 * 3600
        os.utime("k/eski.txt", (iki_gun_once, iki_gun_once))
        _, satirlar, _ = bildirim.yeni_dosyalar({"klasor": "k"}, BUGUN)
        self.assertTrue(satirlar[0].startswith("1 yeni dosya"))
        self.assertEqual(satirlar[1:], ["  yeni.txt"])

    def test_03_log_hatalari_sayar_son_satiri_gosterir(self):
        Path("a.log").write_text("INFO başladı\nERROR bir\nINFO\nERROR iki\n", encoding="utf-8")
        _, satirlar, uyari = bildirim.log_hatalari({"dosya": "a.log"}, BUGUN)
        self.assertEqual(uyari, 1)
        self.assertTrue(satirlar[0].startswith("2 satırda ERROR"))
        self.assertEqual(satirlar[1], "  son: ERROR iki")

    def test_04_hatirlatma_yalniz_yaklasanlar(self):
        liste = {"2026-12-13": "dün", "2026-12-14": "bugün", "2026-12-17": "3 gün", "2026-12-18": "4 gün"}
        _, satirlar, uyari = bildirim.hatirlatmalar({"gun": 3, "liste": liste}, BUGUN)
        self.assertEqual(satirlar, ["BUGÜN: bugün (2026-12-14)", "3 gün sonra: 3 gün (2026-12-17)"])
        self.assertEqual(uyari, 2)

    def test_05_bozuk_kaynak_ozeti_durdurmaz(self):
        ay = {"kaynaklar": [{"tur": "log", "dosya": "yok.log"}, {"tur": "hatirlatma", "liste": {}}]}
        konu, metin, uyari = bildirim.ozet_olustur(ay, BUGUN)
        self.assertIn("okunamadı: FileNotFoundError", metin)
        self.assertIn("yaklaşan yok", metin)
        self.assertEqual(konu, "Günlük özet · 14.12.2026 · 1 uyarı")


class Kanallar(Temel):
    def test_06_eposta_turkce_konu_ve_govde(self):
        sonuc = self.gonder(self.ayarlar(["eposta"]))
        self.assertEqual(sonuc["eposta"], ("ok", "gönderildi"))
        self.assertEqual(self.gelen(), ["Günlük özet · 14.12.2026 · 1 uyarı\n\n■ Hatırlatmalar\n1 gün sonra: Kira ödemesi (2026-12-15)\n"])

    def test_07_webhook_discord_bicimi(self):
        self.assertEqual(self.gonder(self.ayarlar(["webhook"]))["webhook"], ("ok", "HTTP 204"))
        self.assertIn("Kira ödemesi", self.gelen()[0])

    def test_08_webhook_slack_bicimi(self):
        self.assertEqual(self.gonder(self.ayarlar(["webhook"], bicim="slack"))["webhook"][0], "ok")
        self.assertTrue(self.gelen()[0].startswith("Günlük özet · 14.12.2026"))

    def test_09_cevapsiz_webhook_botu_kilitlemez(self):
        yerel_alici.WebhookIsleyici.sessiz = 5
        bas = time.monotonic()
        durum, ayrinti = self.gonder(self.ayarlar(["webhook"]))["webhook"]
        self.assertLess(time.monotonic() - bas, 4)
        self.assertEqual(durum, "hata")
        self.assertIn("timed out", ayrinti)

    def test_10_bir_kanal_hata_verince_digeri_gider(self):
        yerel_alici.WebhookIsleyici.sessiz = 5
        sonuc = self.gonder(self.ayarlar())
        self.assertEqual(sonuc["webhook"][0], "hata")
        self.assertEqual(sonuc["eposta"], ("ok", "gönderildi"))

    def test_11_gecici_500_hatasinda_tekrar_dener(self):
        yerel_alici.WebhookIsleyici.hata_sayisi = 1
        self.assertEqual(self.gonder(self.ayarlar(["webhook"]))["webhook"], ("ok", "HTTP 204"))
        self.assertEqual(self.uykular, [1])

    def test_12_404_hatasinda_beklemeden_vazgecer(self):
        ay = self.ayarlar(["webhook"])
        isleyici = self.web.RequestHandlerClass
        asil, isleyici.do_POST = isleyici.do_POST, lambda h: h.send_error(404)
        try:
            durum, ayrinti = self.gonder(ay)["webhook"]
        finally:
            isleyici.do_POST = asil
        self.assertEqual((durum, self.uykular), ("hata", []))
        self.assertIn("404", ayrinti)


class GundeBirKez(Temel):
    def test_13_ayni_gun_ikinci_calistirma_gondermez(self):
        ay = self.ayarlar()
        self.gonder(ay)
        sonuc = self.gonder(ay)
        self.assertEqual(sonuc["eposta"], ("atlandı", "bugün zaten gönderildi"))
        self.assertEqual(len(self.gelen()), 2)

    def test_14_hatali_kanal_sonraki_calistirmada_yeniden_denenir(self):
        ay = self.ayarlar()
        yerel_alici.WebhookIsleyici.sessiz = 5
        self.gonder(ay)
        yerel_alici.WebhookIsleyici.sessiz = 0
        sonuc = self.gonder(ay)
        self.assertEqual(sonuc, {"webhook": ("ok", "HTTP 204"), "eposta": ("atlandı", "bugün zaten gönderildi")})

    def test_15_zorla_ve_sifre_ortam_degiskeninden(self):
        ay = self.ayarlar(["webhook"])
        ay["kanallar"][0]["url_ortam"] = "TEST_WEBHOOK_URL"
        os.environ.pop("TEST_WEBHOOK_URL", None)
        self.assertIn("ortam değişkeni tanımlı değil", self.gonder(ay)["webhook"][1])
        os.environ["TEST_WEBHOOK_URL"] = ay["kanallar"][0].pop("url")
        try:
            self.gonder(ay)
            self.assertEqual(self.gonder(ay)["webhook"][0], "atlandı")
            self.assertEqual(self.gonder(ay, zorla=True)["webhook"][0], "ok")
        finally:
            del os.environ["TEST_WEBHOOK_URL"]
        self.assertEqual(len(self.gelen()), 2)


if __name__ == "__main__":
    unittest.main()
