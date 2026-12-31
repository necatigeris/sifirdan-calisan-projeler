"""python3 -m unittest -v test_adlandir"""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import adlandir as a
import ornek_uret


def icerikler(klasor):
    return {p.name: p.read_text(encoding="utf-8") for p in Path(klasor).iterdir() if not p.name.startswith(".")}


def calistir(*argv):
    with redirect_stdout(io.StringIO()) as out:
        kod = a.main(["adlandir.py", *argv])
    return kod, out.getvalue()


class Testler(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.k = ornek_uret.uret(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_01_dogal_sira(self):
        plan = a.yeni_adlar(a.dosyalari_bul(self.k / "tatil", "IMG_*"), "t_{sira}")
        self.assertEqual([e for e, _ in plan], ["IMG_1.jpg", "IMG_2.jpg", "IMG_3.jpg", "IMG_10.jpg", "IMG_11.jpg", "IMG_12.jpg"])
        self.assertEqual(plan[3], ("IMG_10.jpg", "t_4.jpg"))

    def test_02_kucuk_harf(self):
        self.assertEqual(a.kucuk("İSTANBUL"), "istanbul")
        self.assertEqual(len(a.kucuk("İSTANBUL")), 8)
        self.assertEqual(a.kucuk("IMG_1.JPG"), "img_1.jpg")

    def test_03_sadelestir(self):
        self.assertEqual(a.sade("Şelale (2)"), "Selale_2")
        self.assertEqual(a.sade("Kapadokya   Gezisi"), "Kapadokya_Gezisi")
        self.assertEqual(a.sade("çğıöşü ÇĞİÖŞÜ"), "cgiosu_CGIOSU")
        self.assertEqual(a.sade("???"), "dosya")

    def test_04_yasak_adlar(self):
        for ad in ("rapor:v2.txt", "a?b.txt", "CON.txt", "con.tar.gz", "LPT1", "son.", "son ", "a" * 256):
            self.assertIsNotNone(a.ad_sorunu(ad), ad)
        for ad in ("rapor_v2.txt", "konsol.txt", "CONx.txt", "özet.txt"):
            self.assertIsNone(a.ad_sorunu(ad), ad)

    def test_05_kural_uzanti_baslangic(self):
        plan = a.yeni_adlar(a.dosyalari_bul(self.k / "tatil", "*.jpg"), "tatil_{tarih}_{sira:03}", baslangic=10)
        self.assertEqual(plan[0], ("IMG_1.jpg", "tatil_2026-07-14_010.jpg"))
        self.assertIn(("Kapadokya Gezisi.JPG", "tatil_2026-07-18_016.JPG"), plan)
        kucuk = dict(a.yeni_adlar(a.dosyalari_bul(self.k / "tatil", "*.jpg"), "{ad}", kucuk_harf=True, sadelestir=True))
        self.assertEqual(kucuk["Kapadokya Gezisi.JPG"], "kapadokya_gezisi.jpg")
        self.assertEqual(kucuk["Şelale (2).jpg"], "selale_2.jpg")

    def test_06_bilinmeyen_alan(self):
        with self.assertRaises(ValueError):
            a.yeni_adlar(a.dosyalari_bul(self.k / "tatil"), "{isim}_{sira}")
        kod, out = calistir("onizle", str(self.k / "tatil"), "--kural", "{isim}")
        self.assertEqual(kod, 1)
        self.assertIn("bilinmeyen alan", out)

    def test_07_ayni_ada_giden_iki_dosya(self):
        plan = a.denetle(self.k / "tatil", a.yeni_adlar(a.dosyalari_bul(self.k / "tatil", "*.jpg"), "{tarih}"))
        sorunlu = {e for e, _, s in plan if s}
        self.assertIn("IMG_1.jpg", sorunlu)
        self.assertIn("Kapadokya Gezisi.JPG", sorunlu)        # 2026-07-18.JPG ile 2026-07-18.jpg: harf farkı yetmez
        self.assertNotIn("IMG_3.jpg", sorunlu)

    def test_08_hedefte_baska_dosya(self):
        plan = a.denetle(self.k / "sayfalar",
                         a.yeni_adlar(a.dosyalari_bul(self.k / "sayfalar", "sayfa_[12].txt"), "sayfa_{sira}", baslangic=2))
        self.assertIsNone(plan[0][2])
        self.assertIn("hedefte", plan[1][2])

    def test_09_onizleme_hicbir_seyi_degistirmez(self):
        once = icerikler(self.k / "tatil")
        kod, out = calistir("onizle", str(self.k / "tatil"), "--kural", "x_{sira}", "--desen", "*.jpg")
        self.assertEqual(kod, 0)
        self.assertIn("değişecek 8", out)
        self.assertEqual(icerikler(self.k / "tatil"), once)
        self.assertFalse((self.k / "tatil" / a.GUNLUK).exists())

    def test_10_zincir_kaydirma_veri_kaybetmez(self):
        kod, _ = calistir("uygula", str(self.k / "sayfalar"), "--kural", "sayfa_{sira}", "--baslangic", "2")
        self.assertEqual(kod, 0)
        self.assertEqual(icerikler(self.k / "sayfalar"),
                         {"sayfa_2.txt": "1. sayfa\n", "sayfa_3.txt": "2. sayfa\n", "sayfa_4.txt": "3. sayfa\n"})

    def test_11_yer_degistirme(self):
        k = self.k / "sayfalar"
        a.uygula(k, [("sayfa_1.txt", "sayfa_2.txt"), ("sayfa_2.txt", "sayfa_1.txt")], "t11")
        self.assertEqual(icerikler(k)["sayfa_1.txt"], "2. sayfa\n")
        self.assertEqual(icerikler(k)["sayfa_2.txt"], "1. sayfa\n")
        self.assertEqual(len(icerikler(k)), 3)

    def test_12_sorun_varsa_hic_dokunmaz(self):
        once = icerikler(self.k / "karisik")
        kod, out = calistir("uygula", str(self.k / "karisik"), "--kural", "{ad}", "--kucuk")
        self.assertEqual(kod, 1)
        self.assertIn("hiçbir dosya değiştirilmedi", out)
        self.assertEqual(icerikler(self.k / "karisik"), once)

    def test_13_geri_al(self):
        k = self.k / "tatil"
        once = icerikler(k)
        calistir("uygula", str(k), "--kural", "{tarih}_{sira:02}", "--kucuk", "--sade")
        self.assertNotEqual(set(icerikler(k)), set(once))
        kod, _ = calistir("geri-al", str(k))
        self.assertEqual(kod, 0)
        self.assertEqual(icerikler(k), once)
        self.assertEqual(calistir("geri-al", str(k))[0], 1)       # ikinci kez: geri alınacak bir şey yok

    def test_14_geri_al_eski_ad_doluysa_dokunmaz(self):
        k = self.k / "tatil"
        calistir("uygula", str(k), "--kural", "t_{sira}", "--desen", "*.jpg")
        (k / "IMG_3.jpg").write_text("sonradan gelen\n", encoding="utf-8")
        sonra = icerikler(k)
        kod, out = calistir("geri-al", str(k))
        self.assertEqual(kod, 1)
        self.assertIn("IMG_3.jpg", out)
        self.assertEqual(icerikler(k), sonra)

    def test_15_yarida_kalan_uygulama_geri_alinir(self):
        k = self.k / "sayfalar"
        once = icerikler(k)
        gercek, sayac = os.rename, [0]

        def bozuk(x, y):
            sayac[0] += 1
            if sayac[0] == 5:                                  # 3 geçici + 1 yeni ad, sonra kesinti
                raise OSError("disk çıkarıldı")
            gercek(x, y)
        with mock.patch.object(a.os, "rename", bozuk):
            kod, out = calistir("uygula", str(k), "--kural", "sayfa_{sira}", "--baslangic", "2")
        self.assertEqual(kod, 1)
        self.assertNotEqual(icerikler(k), once)
        self.assertEqual(calistir("geri-al", str(k))[0], 0)
        self.assertEqual(icerikler(k), once)


if __name__ == "__main__":
    unittest.main()
