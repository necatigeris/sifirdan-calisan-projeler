import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

import zamanlayici as z

BURASI = Path(__file__).resolve().parent


def t(metin):
    return datetime.strptime(metin, z.BICIM)


def uyanlar(ifade, bas, son):
    return [x.strftime(z.BICIM) for x in z.zamanlar(z.cron_coz(ifade), t(bas), t(son))]


class Cron(unittest.TestCase):
    def test_01_alanlar(self):
        self.assertEqual(z.alan_coz("*/15", 0, 59), {0, 15, 30, 45})
        self.assertEqual(z.alan_coz("9-17", 0, 23), set(range(9, 18)))
        self.assertEqual(z.alan_coz("1,15", 1, 31), {1, 15})
        self.assertEqual(z.alan_coz("10-20/5", 0, 59), {10, 15, 20})

    def test_02_gecersiz_ifade_reddedilir(self):
        for kotu in ("60 * * * *", "* 24 * * *", "* * 0 * *", "*/0 * * * *", "* * * *", "abc * * * *", "20-10 * * * *"):
            with self.subTest(kotu), self.assertRaises(ValueError):
                z.cron_coz(kotu)

    def test_03_hafta_ici_ve_pazar(self):
        self.assertEqual(uyanlar("0 9 * * 1-5", "2026-12-18 10:00", "2026-12-21 23:00"), ["2026-12-21 09:00"])
        self.assertEqual(uyanlar("0 9 * * 0", "2026-12-18 10:00", "2026-12-27 23:00"),
                         uyanlar("0 9 * * 7", "2026-12-18 10:00", "2026-12-27 23:00"))

    def test_04_gun_ve_hafta_birlikte_yazilirsa_biri_yeter(self):
        self.assertEqual(uyanlar("0 8 25 * 1", "2026-12-20 00:00", "2026-12-28 23:00"),
                         ["2026-12-21 08:00", "2026-12-25 08:00", "2026-12-28 08:00"])

    def test_05_subat_31_hic_gelmez_29_subat_gelir(self):
        self.assertEqual(uyanlar("0 0 31 2 *", "2026-01-01 00:00", "2030-12-31 00:00"), [])
        self.assertEqual(uyanlar("0 0 29 2 *", "2026-12-21 00:00", "2030-12-31 00:00"), ["2028-02-29 00:00"])


class Kuyruk(unittest.TestCase):
    def setUp(self):
        self.gecici = tempfile.TemporaryDirectory()
        self.k = Path(self.gecici.name)

    def tearDown(self):
        self.gecici.cleanup()

    def isler(self, *isler):
        (self.k / "isler.json").write_text(json.dumps({"isler": list(isler)}), encoding="utf-8")

    def kod(self, ad, zaman, kod, **ek):
        return {"ad": ad, "zaman": zaman, "komut": ["python", "-c", kod], **ek}

    def tur(self, an):
        return z.tur(t(an), self.k)

    def satirlar(self):
        db = z.baglan(self.k)
        try:
            return [dict(s) for s in db.execute("SELECT * FROM kuyruk ORDER BY no")]
        finally:
            db.close()

    def test_06_zamani_gelen_is_bir_kez_calisir(self):
        self.isler(self.kod("a", "0 9 * * *", "open('iz','a').write('x')"))
        self.tur("2026-12-21 08:59")
        self.assertFalse((self.k / "iz").exists())
        self.tur("2026-12-21 09:00")
        self.tur("2026-12-21 09:00")                 # aynı dakikada ikinci bakış
        self.tur("2026-12-21 09:01")
        self.assertEqual((self.k / "iz").read_text(), "x")

    def test_07_kacan_is_telafi_edilir(self):
        self.isler(self.kod("yedek", "30 3 * * *", "print('ok')"))
        self.tur("2026-12-21 03:25")                 # bilgisayar kapandı, 09:00'da açıldı
        _, eklenen, sonuc = self.tur("2026-12-21 09:00")
        self.assertEqual(eklenen, [("yedek", "2026-12-21 03:30", 0)])
        self.assertEqual(sonuc[0][5], "tamam")

    def test_08_birikenlerin_yalniz_sonuncusu_calisir(self):
        self.isler(self.kod("a", "*/15 * * * *", "open('iz','a').write('x')"))
        self.tur("2026-12-21 08:01")
        _, eklenen, _ = self.tur("2026-12-21 10:05")
        self.assertEqual(eklenen, [("a", "2026-12-21 10:00", 7)])
        self.assertEqual((self.k / "iz").read_text(), "x")

    def test_09_basarisiz_is_artan_aralikla_denenir(self):
        self.isler(self.kod("a", "0 9 * * *", "raise SystemExit(7)", deneme=3, bekle_dk=5))
        self.assertEqual(self.tur("2026-12-21 09:00")[2][0][2:], (1, 3, 7, "bekliyor", "2026-12-21 09:05"))
        self.assertEqual(self.tur("2026-12-21 09:04")[2], [])
        self.assertEqual(self.tur("2026-12-21 09:05")[2][0][2:], (2, 3, 7, "bekliyor", "2026-12-21 09:15"))
        self.assertEqual(self.tur("2026-12-21 09:15")[2][0][5], "başarısız")
        self.assertEqual(self.tur("2026-12-21 12:00")[2], [])

    def test_10_sure_siniri(self):
        self.isler(self.kod("a", "0 9 * * *", "import time; time.sleep(30)", deneme=1, sure_siniri_sn=0.5))
        bas = time.monotonic()
        sonuc = self.tur("2026-12-21 09:00")[2]
        self.assertLess(time.monotonic() - bas, 10)
        self.assertEqual((sonuc[0][4], sonuc[0][5]), (124, "başarısız"))

    def test_11_olmayan_komut_digerlerini_durdurmaz(self):
        self.isler({"ad": "a", "zaman": "0 9 * * *", "komut": ["boyle-bir-komut-yok"], "deneme": 1},
                   self.kod("b", "0 9 * * *", "print('ok')"))
        sonuc = self.tur("2026-12-21 09:00")[2]
        self.assertEqual([(s[1], s[4], s[5]) for s in sonuc], [("a", 127, "başarısız"), ("b", 0, "tamam")])

    def test_12_kilit_ikinciyi_engeller(self):
        self.isler(self.kod("a", "0 9 * * *", "print('ok')"))
        with z.Kilit(self.k / "zamanlayici.kilit"):
            with self.assertRaises(BlockingIOError):
                self.tur("2026-12-21 09:00")
        self.assertEqual(self.tur("2026-12-21 09:00")[2][0][5], "tamam")

    @unittest.skipIf(os.name == "nt", "SIGKILL Windows'ta yok")
    def test_13_oldurulen_zamanlayicinin_isi_yeniden_calisir(self):
        self.isler(self.kod("a", "0 9 * * *", "import os,time; v=os.path.exists('iz'); open('iz','w').close(); time.sleep(0 if v else 5)"))
        ortam = {**os.environ, "ZAMANLAYICI_KLASOR": str(self.k)}
        p = subprocess.Popen([sys.executable, str(BURASI / "zamanlayici.py"), "bak", "--an", "2026-12-21 09:00"],
                             env=ortam, stdout=subprocess.DEVNULL)
        for _ in range(200):
            if (self.k / "iz").exists():
                break
            time.sleep(0.05)
        p.send_signal(signal.SIGKILL)
        p.wait()
        yarim, _, sonuc = self.tur("2026-12-21 09:01")   # kilit kendiliğinden açılmış olmalı
        self.assertEqual((yarim, sonuc[0][2], sonuc[0][5]), (1, 2, "tamam"))

    def test_14_saat_geri_alinirsa_is_tekrarlanmaz(self):
        self.isler(self.kod("a", "30 3 * * *", "open('iz','a').write('x')"))
        for an in ("2026-12-21 03:30", "2026-12-21 02:45", "2026-12-21 03:30", "2026-12-21 03:31"):
            self.tur(an)
        self.assertEqual((self.k / "iz").read_text(), "x")

    def test_15_cikti_saklanir(self):
        self.isler(self.kod("a", "0 9 * * *", "import sys; print('merhaba', flush=True); sys.exit('patladı')", deneme=1))
        self.tur("2026-12-21 09:00")
        s = self.satirlar()[0]
        self.assertIn("merhaba", s["cikti"])
        self.assertEqual((s["durum"], s["cikis"]), ("başarısız", 1))


if __name__ == "__main__":
    unittest.main()
