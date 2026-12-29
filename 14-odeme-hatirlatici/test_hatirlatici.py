"""python3 -m unittest -v test_hatirlatici — 15 test. Ağ yok, saat yok: bütün tarihler elle verilir."""
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timezone
from pathlib import Path

import hatirlatici as h

KLASOR = Path(__file__).resolve().parent
TATIL = {date(2027, 1, 1): "Yılbaşı"}


def odeme(**k):
    o = {"ad": "Deneme", "tutar": "100,00", "tekrar": "aylik", "gun": 1}
    o.update(k)
    return h.odeme_dogrula(o, 1)


def asillar(o, bas, bit):
    return [a for _, a, _ in h.tarihler([o], bas, bit, {})]


class Testler(unittest.TestCase):
    def test_01_ay_sonu(self):
        self.assertEqual(h.gunu_yerlestir(2027, 2, 31), date(2027, 2, 28))
        self.assertEqual(h.gunu_yerlestir(2027, 4, 31), date(2027, 4, 30))
        self.assertEqual(h.gunu_yerlestir(2028, 2, 30), date(2028, 2, 29))

    def test_02_yillik_29_subat(self):
        o = odeme(tekrar="yillik", gun=29, ilk_ay="2024-02")
        self.assertEqual(asillar(o, date(2027, 1, 1), date(2029, 12, 31)),
                         [date(2027, 2, 28), date(2028, 2, 29), date(2029, 2, 28)])

    def test_03_aylik_31_kaymaz(self):
        """31 Ocak + 1 ay tuzağı: Şubat 28'den sonra Mart yine 31 olmalı, 28 değil."""
        o = odeme(gun=31)
        self.assertEqual(asillar(o, date(2027, 1, 1), date(2027, 5, 31)),
                         [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30), date(2027, 5, 31)])

    def test_04_uc_aylik_31(self):
        o = odeme(tekrar="3aylik", gun=31, ilk_ay="2026-10")
        self.assertEqual(asillar(o, date(2026, 10, 1), date(2027, 10, 31)),
                         [date(2026, 10, 31), date(2027, 1, 31), date(2027, 4, 30), date(2027, 7, 31), date(2027, 10, 31)])

    def test_05_tatil_ve_hafta_sonu_sonraki(self):
        # 1 Ocak 2027 Cuma tatil, 2-3 Ocak hafta sonu → 4 Ocak Pazartesi
        self.assertEqual(h.is_gunune_kaydir(date(2027, 1, 1), "sonraki", TATIL), date(2027, 1, 4))

    def test_06_onceki_is_gunu(self):
        self.assertEqual(h.is_gunune_kaydir(date(2027, 2, 28), "onceki", {}), date(2027, 2, 26))
        self.assertEqual(h.is_gunune_kaydir(date(2027, 1, 1), "onceki", TATIL), date(2026, 12, 31))

    def test_07_kaydirma_yoksa_ayni_gun(self):
        self.assertEqual(h.is_gunune_kaydir(date(2027, 2, 7), None, TATIL), date(2027, 2, 7))   # Pazar

    def test_08_tutar_kurus(self):
        self.assertEqual([h.kurus(x) for x in ("17.500,00", "229,99", "449,9", "1299.90", "1.250", "75 TL")],
                         [1750000, 22999, 44990, 129990, 125000, 7500])
        for bozuk in ("on iki", "12,345", "1,2,3", ""):
            with self.assertRaises(ValueError):
                h.kurus(bozuk)
        self.assertEqual(h.tl(1750000), "17.500,00 TL")
        self.assertEqual(h.tl(5), "0,05 TL")

    def test_09_kayan_odeme_dogru_aya_duser(self):
        """31 Ocak Pazar + 'sonraki' → 1 Şubat: Ocak toplamında değil Şubat toplamında olmalı."""
        o = odeme(tekrar="3aylik", gun=31, ilk_ay="2026-10", is_gunu="sonraki")
        ocak = h.tarihler([o], date(2027, 1, 1), date(2027, 1, 31), {})
        subat = h.tarihler([o], date(2027, 2, 1), date(2027, 2, 28), {})
        self.assertEqual(ocak, [])
        self.assertEqual([(g, a) for g, a, _ in subat], [(date(2027, 2, 1), date(2027, 1, 31))])

    def test_10_yaklasan_ve_toplam(self):
        cikti = io.StringIO()
        with redirect_stdout(cikti):
            kod = h.main(["x", "yaklasan", "--gun", "30", "--an", "2026-12-29"])
        t = cikti.getvalue()
        self.assertEqual(kod, 0)
        self.assertIn("5 ödeme", t)
        self.assertIn("04.01.2027 Pzt  Kira", t)
        self.assertIn("(asıl 01.01 Yılbaşı)", t)
        self.assertIn("toplam 28.170,39 TL", t)

    def test_11_ics_yapi_ve_crlf(self):
        o = odeme(ad="Kira", tutar="17.500,00", is_gunu="sonraki", hatirlat=3)
        liste = h.tarihler([o], date(2027, 1, 1), date(2027, 3, 31), TATIL)
        m = h.ics_uret(liste, datetime(2026, 12, 29, tzinfo=timezone.utc), TATIL)
        self.assertTrue(m.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"))
        self.assertTrue(m.endswith("END:VCALENDAR\r\n"))
        self.assertNotIn("\n", m.replace("\r\n", ""))                       # çıplak LF yok
        self.assertEqual(m.count("BEGIN:VEVENT"), 3)
        self.assertEqual(m.count("BEGIN:VALARM"), 3)
        self.assertIn("DTSTART;VALUE=DATE:20270104\r\n", m)
        self.assertIn("TRIGGER:-P3D\r\n", m)

    def test_12_katlama_75_oktet(self):
        """Uzun Türkçe satır: her fiziksel satır en çok 75 oktet, açınca aynı metin, karakter bölünmez."""
        uzun = "DESCRIPTION:" + "Şişli'deki dairenin ağustos ayı kira ödemesi, güvenlik ve çöp ücreti dahil. " * 3
        katli = h.katla(uzun)
        for s in katli.split("\r\n"):
            self.assertLessEqual(len(s.encode("utf-8")), 75, s)
        self.assertEqual(katli.replace("\r\n ", ""), uzun)

    def test_13_kacis(self):
        self.assertEqual(h.ics_kacis("Kira, aidat; not\\yol\nikinci"), "Kira\\, aidat\\; not\\\\yol\\nikinci")

    def test_14_uid_kararli_ve_tekil(self):
        odemeler = h.odemeleri_oku(KLASOR / "odemeler.json")
        tatil = h.tatilleri_oku(KLASOR / "tatiller.json", [2026, 2027])
        liste = h.tarihler(odemeler, date(2026, 12, 29), date(2027, 12, 31), tatil)
        d = datetime(2026, 12, 29, tzinfo=timezone.utc)
        bir, iki = h.ics_uret(liste, d, tatil), h.ics_uret(liste, d, tatil)
        uidler = re.findall(r"^UID:(.+)\r$", bir, re.M)
        self.assertEqual(bir, iki)
        self.assertEqual(len(uidler), len(set(uidler)))
        self.assertEqual(len(uidler), len(liste))

    def test_15_bozuk_girdi_ve_csv(self):
        with tempfile.TemporaryDirectory() as t:
            json_yol = Path(t) / "o.json"
            json_yol.write_text(json.dumps({"odemeler": [{"ad": "Su", "tutar": "300", "tekrar": "haftalik", "gun": 3}]}))
            r = subprocess.run([sys.executable, str(KLASOR / "hatirlatici.py"), "ics", "--cikti", str(Path(t) / "o.ics"),
                                "--dosya", str(json_yol), "--an", "2026-12-29"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("Su: tekrar 'haftalik' anlaşılmadı", r.stdout)
            self.assertEqual(os.listdir(t), ["o.json"])                      # ne .ics ne .part
            csv_yol = Path(t) / "o.csv"
            csv_yol.write_text("ad;tutar;tekrar;gun;ilk_ay;is_gunu\nKira;17.500,00;aylik;1;;sonraki\n", encoding="utf-8")
            self.assertEqual(h.odemeleri_oku(csv_yol)[0],
                             {"ad": "Kira", "tutar": 1750000, "tekrar": "aylik", "gun": 1, "ilk_ay": None,
                              "is_gunu": "sonraki", "hatirlat": 2})


if __name__ == "__main__":
    unittest.main()
