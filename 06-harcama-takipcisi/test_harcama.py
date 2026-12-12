"""Harcama Takipçisi testleri. Gerçek ekstre gerekmez: her test kendi küçük CSV'sini geçici klasörde yazar.
python3 -m unittest -v test_harcama
"""
import tempfile
import unittest
from pathlib import Path

import harcama

KURAL = {"Gelir": ["maaş"], "Market": ["migros", "a101"], "Faturalar": ["netflix", "igdaş"],
         "Ulaşım": ["istanbulkart"], "Yeme-içme": ["kahve"]}


class Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.db = harcama.baglan(":memory:")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def csv(self, ad, satirlar, kod="utf-8-sig", ayirici=";"):
        metin = "\r\n".join([ayirici.join(["Tarih", "Açıklama", "Tutar"])] + [ayirici.join(s) for s in satirlar])
        yol = self.dir / ad
        yol.write_bytes(metin.encode(kod))
        return yol

    def test_01_turk_tutar_bicimi(self):
        self.assertEqual(harcama.tutar_kurus("-1.250,75"), -125075)
        self.assertEqual(harcama.tutar_kurus("45.000,00"), 4500000)
        self.assertEqual(harcama.tl(-125075), "-1.250,75")

    def test_02_nokta_ondalik_ve_tl_isareti(self):
        self.assertEqual(harcama.tutar_kurus("-89.90"), -8990)
        self.assertEqual(harcama.tutar_kurus("₺ 12,5"), 1250)
        self.assertEqual(harcama.tl(5), "0,05")

    def test_03_bozuk_tutar_anlasilir_hata(self):
        with self.assertRaisesRegex(ValueError, "tutar okunamadı"):
            harcama.tutar_kurus("on iki lira")

    def test_04_tarih_gun_ay_yil(self):
        self.assertEqual(harcama.tarih_oku("03.11.2026"), "2026-11-03")   # 3 Kasım, 11 Mart değil
        self.assertEqual(harcama.tarih_oku("03/11/2026"), "2026-11-03")
        with self.assertRaises(ValueError):
            harcama.tarih_oku("2026.11.03")

    def test_05_buyuk_harf_turkce_ve_ingilizce(self):
        self.assertEqual(harcama.kategori_bul("İSTANBULKART DOLUM", KURAL), "Ulaşım")
        self.assertEqual(harcama.kategori_bul("NETFLIX.COM", KURAL), "Faturalar")
        self.assertEqual(harcama.kategori_bul("İGDAŞ DOĞALGAZ", KURAL), "Faturalar")

    def test_06_ilk_uyan_kural_kazanir(self):
        kural = {"Yeme-içme": ["kahve"], "Market": ["migros"]}
        self.assertEqual(harcama.kategori_bul("MIGROS KAHVE REYONU", kural), "Yeme-içme")

    def test_07_kurala_uymayan_diger(self):
        self.assertEqual(harcama.kategori_bul("PTT KARGO", KURAL), "Diğer")

    def test_08_windows_turkce_noktali_virgul(self):
        yol = self.csv("kasim.csv", [("02.11.2026", "MİGROS KADIKÖY", "-125,50")], kod="cp1254")
        s = next(harcama.oku(yol))
        self.assertEqual(s["aciklama"], "MİGROS KADIKÖY")
        self.assertEqual(s["tutar"], "-125,50")

    def test_09_utf8_bom_ve_virgul(self):
        yol = self.csv("ekim.csv", [("04.10.2026", "A101", '"-1.102,40"')], ayirici=",")
        s = next(harcama.oku(yol))
        self.assertIn("tarih", s)                      # '﻿tarih' değil
        self.assertEqual(harcama.tutar_kurus(s["tutar"]), -110240)

    def test_10_ayni_dosya_iki_kez(self):
        yol = self.csv("k.csv", [("02.11.2026", "MİGROS", "-1.250,75"), ("03.11.2026", "A101", "-20,00")])
        self.assertEqual(harcama.ice_aktar(self.db, yol, KURAL), (2, 0))
        self.assertEqual(harcama.ice_aktar(self.db, yol, KURAL), (0, 2))
        self.assertEqual(self.db.execute("SELECT SUM(kurus) FROM islem").fetchone()[0], -127075)

    def test_11_ayni_gun_iki_ayni_kahve(self):
        yol = self.csv("k.csv", [("03.11.2026", "KAHVE", "-145,00"), ("03.11.2026", "KAHVE", "-145,00")])
        self.assertEqual(harcama.ice_aktar(self.db, yol, KURAL), (2, 0))

    def test_12_binlikli_ekstre_ve_kurus_toplam(self):
        yol = self.csv("k.csv", [("01.11.2026", "MAAŞ", "45.000,00"), ("02.11.2026", "MİGROS", "-0,10"),
                                 ("02.11.2026", "A101", "-0,20"), ("05.11.2026", "MİGROS", "-1.250,75")])
        harcama.ice_aktar(self.db, yol, KURAL)
        satirlar, gelir, gider = harcama.ozet(self.db, "2026-11")
        self.assertEqual((gelir, gider), (4500000, 125105))   # 0,10 + 0,20 tam 0,30
        self.assertEqual(satirlar[0][:3], ("Market", 125105, 3))

    def test_13_onceki_ay_ve_degisim(self):
        self.assertEqual(harcama.onceki_ay("2027-01"), "2026-12")
        self.assertEqual(harcama.degisim(150, 100), "↑%50")
        self.assertEqual(harcama.degisim(80, 100), "↓%20")
        self.assertEqual(harcama.degisim(80, 0), "yeni")

    def test_14_kural_degisince_kategorile(self):
        yol = self.csv("k.csv", [("15.11.2026", "ECZANE ŞİFA", "-318,40")])
        harcama.ice_aktar(self.db, yol, KURAL)
        self.assertEqual(harcama.kategorile(self.db, dict(KURAL, Sağlık=["eczane"])), 1)
        self.assertEqual(self.db.execute("SELECT kategori FROM islem").fetchone()[0], "Sağlık")

    def test_15_rapor_kacisli(self):
        yol = self.csv("k.csv", [("02.11.2026", "MİGROS", "-10,00")])
        harcama.ice_aktar(self.db, yol, {"<script>alert(1)</script>": ["migros"]})
        html = Path(harcama.rapor(self.db, "2026-11", self.dir / "r.html")).read_text(encoding="utf-8")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
