import json
import os
import tempfile
import threading
import unittest
import unittest.mock
from datetime import datetime
from decimal import Decimal
from pathlib import Path

os.environ["MAGAZA_DOSYA"] = str(Path(tempfile.mkdtemp()) / "magaza.json")
import fiyat_takip as f   # noqa: E402
import ornek_magaza as m  # noqa: E402


def an(metin):
    return datetime.strptime(metin, f.BICIM)


def ld(teklif, tur="Product"):
    return f'<script type="application/ld+json">{json.dumps({"@type": tur, "name": "x", "offers": teklif})}</script>'


class Kurus(unittest.TestCase):
    def test_01_turkce_bicim(self):
        for metin, kurus in (("1.299,90 TL", 129990), ("₺49,9", 4990), ("1.299 TL", 129900), ("12.345.678,05", 1234567805)):
            with self.subTest(metin):
                self.assertEqual(f.kurusa_cevir(metin), kurus)

    def test_02_schema_org_bicimi(self):
        for metin, kurus in (("1299.90", 129990), ("849.9", 84990), ("1299", 129900), ("1,299.90", 129990)):
            with self.subTest(metin):
                self.assertEqual(f.kurusa_cevir(metin), kurus)

    def test_03_json_sayisi_ve_hatalar(self):
        self.assertEqual(f.kurusa_cevir(Decimal("849.9")), 84990)
        self.assertEqual(f.kurusa_cevir(1299), 129900)
        self.assertEqual(f.kurusa_cevir(Decimal("0.005")), 1)              # yarım kuruş yukarı
        for kotu in ("", "TL", "fiyat sorunuz"):
            with self.subTest(kotu), self.assertRaises(ValueError):
                f.kurusa_cevir(kotu)

    def test_04_tl_yazimi(self):
        self.assertEqual(f.tl(129990), "1.299,90 TL")
        self.assertEqual(f.tl(5), "0,05 TL")
        self.assertEqual(f.tl(123456789), "1.234.567,89 TL")


class Sayfa(unittest.TestCase):
    def test_05_json_ld_urun(self):
        s = f.sayfa_oku(ld({"@type": "Offer", "price": "1299.90", "availability": "https://schema.org/InStock"}))
        self.assertEqual((s["fiyat"], s["stok"], s["kaynak"]), (129990, True, "json-ld"))

    def test_06_graph_liste_ve_aggregate(self):
        graph = {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"},
                 {"@type": ["Product", "Thing"], "offers": [{"@type": "AggregateOffer", "lowPrice": 449}]}]}
        s = f.sayfa_oku(f'<script type="application/ld+json">{json.dumps(graph)}</script>')
        self.assertEqual(s["fiyat"], 44900)

    def test_07_meta_etiketi(self):
        s = f.sayfa_oku('<meta property="product:price:amount" content="389.90"><p>389,90 TL</p>')
        self.assertEqual((s["fiyat"], s["kaynak"]), (38990, "meta"))

    def test_08_tukenen_urun_sifir_tl_degildir(self):
        s = f.sayfa_oku(ld({"@type": "Offer", "availability": "https://schema.org/OutOfStock"}))
        self.assertEqual((s["fiyat"], s["stok"]), (None, False))
        s = f.sayfa_oku('<meta itemprop="price" content="10.00"><meta itemprop="availability" content="OutOfStock">')
        self.assertEqual((s["fiyat"], s["stok"]), (None, False))

    def test_09_bozuk_json_ld_atlanir_fiyat_yoksa_hata(self):
        s = f.sayfa_oku('<script type="application/ld+json">{"@type": "Product",}</script><meta itemprop="price" content="5">')
        self.assertEqual(s["fiyat"], 500)
        self.assertIn("bozuk JSON-LD", s["uyari"][0])
        with self.assertRaises(ValueError):
            f.sayfa_oku("<html><p>1.299,90 TL</p></html>")                   # görünen metne bakılmaz


class Takip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = m.sunucu(0)
        cls.port = cls.s.server_address[1]
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def setUp(self):
        f.ROBOTS.clear()
        m.DOSYA.unlink(missing_ok=True)
        self.k = Path(tempfile.mkdtemp())
        self.ayar = {"bekle_sn": 0, "zaman_asimi_sn": 2, "urunler": [
            {"ad": "kulaklik", "url": self.url("/urun/kulaklik-k200")},
            {"ad": "termos", "url": self.url("/urun/termos-750"), "hedef": "400"},
            {"ad": "lamba", "url": self.url("/urun/masa-lambasi")}]}
        self.yaz()

    def url(self, yol):
        return f"http://127.0.0.1:{self.port}{yol}"

    def yaz(self):
        (self.k / "urunler.json").write_text(json.dumps(self.ayar), encoding="utf-8")

    def tur(self, zaman):
        satirlar = []
        kod = f.kontrol(an(zaman), self.k, satirlar.append)
        return kod, satirlar

    def magaza(self, *args):
        with open(os.devnull, "w") as bos, unittest.mock.patch("sys.stdout", bos):
            m.main(["ornek_magaza.py", *args])

    def haberler(self):
        h = self.k / "haberler.txt"
        return h.read_text(encoding="utf-8").splitlines() if h.exists() else []

    def gecmis(self, urun):
        db = f.baglan(self.k)
        try:
            return [r[0] for r in db.execute("SELECT kurus FROM gecmis WHERE urun=? ORDER BY no", (urun,))]
        finally:
            db.close()

    def test_10_ilk_tur_kaydeder_haber_vermez(self):
        kod, satirlar = self.tur("2026-12-20 09:00")
        self.assertEqual(kod, 0)
        self.assertEqual(self.gecmis("kulaklik"), [129990])
        self.assertEqual(self.gecmis("termos"), [44900])
        self.assertTrue(all("ilk kayıt" in s for s in satirlar), satirlar)
        self.assertEqual(self.haberler(), [])

    def test_11_dusus_bir_kez_bildirilir(self):
        self.ayar["webhook"] = self.url("/olmayan-webhook")                 # mağaza POST kabul etmez: webhook hatası haberi kaybettirmez
        self.yaz()
        self.tur("2026-12-20 09:00")
        self.magaza("fiyat", "kulaklik-k200", "1.099,90")
        _, satirlar = self.tur("2026-12-21 09:00")
        self.assertIn("↓ 200,00 TL (%15,4)", satirlar[0])
        self.assertIn("webhook gönderilemedi: HTTP Error 501", satirlar[1])
        self.tur("2026-12-22 09:00")                                         # aynı fiyat: yeni haber yok
        self.assertEqual(len(self.haberler()), 1)
        self.assertIn("kulaklik: fiyat düştü, 1.099,90 TL", self.haberler()[0])
        self.magaza("fiyat", "kulaklik-k200", "1.199,90")
        _, satirlar = self.tur("2026-12-23 09:00")
        self.assertIn("↑ 100,00 TL", satirlar[0])
        self.assertEqual(len(self.haberler()), 1)

    def test_12_hedefin_ustundeki_dusus_bildirilmez(self):
        self.tur("2026-12-20 09:00")
        self.magaza("fiyat", "termos-750", "429")
        self.tur("2026-12-21 09:00")
        self.assertEqual(self.haberler(), [])
        self.magaza("fiyat", "termos-750", "389,90")
        self.tur("2026-12-22 09:00")
        self.assertEqual(len(self.haberler()), 1)
        self.assertIn("termos", self.haberler()[0])

    def test_13_stok_bitince_sahte_dusus_yok(self):
        self.tur("2026-12-20 09:00")
        self.magaza("stok", "masa-lambasi", "yok")
        _, satirlar = self.tur("2026-12-21 09:00")
        self.assertIn("stokta yok", satirlar[2])
        self.assertEqual(self.gecmis("lamba"), [84990, None])
        self.magaza("stok", "masa-lambasi", "var")
        _, satirlar = self.tur("2026-12-22 09:00")
        self.assertIn("değişmedi", satirlar[2])                             # karşılaştırma son gerçek fiyatla
        self.assertEqual(self.haberler(), [])

    def test_14_robots_txt_yasagina_uyulur(self):
        self.ayar["urunler"] = [{"ad": "kampanya", "url": self.url("/kampanya/gunun-firsati")},
                                {"ad": "kulaklik", "url": self.url("/urun/kulaklik-k200")}]
        self.yaz()
        _, satirlar = self.tur("2026-12-20 09:00")
        self.assertIn("robots.txt izin vermiyor", satirlar[0])
        self.assertEqual(self.gecmis("kampanya"), [])
        self.assertEqual(self.gecmis("kulaklik"), [129990])

    def test_15_hata_digerlerini_durdurmaz(self):
        self.ayar["urunler"] = [{"ad": "yavas", "url": self.url("/yavas/5")},
                                {"ad": "yok", "url": self.url("/urun/boyle-bir-urun-yok")},
                                {"ad": "kulaklik", "url": self.url("/urun/kulaklik-k200")}]
        self.yaz()
        kod, satirlar = self.tur("2026-12-20 09:00")
        self.assertEqual(kod, 1)
        self.assertIn("HATA", satirlar[0])
        self.assertIn("timed out", satirlar[0])
        self.assertIn("HTTP Error 404", satirlar[1])
        self.assertIn("ilk kayıt", satirlar[2])


if __name__ == "__main__":
    unittest.main()
