"""foto_duzen.py testleri: her test geçici klasörde, deneme fotoğraflarıyla çalışır."""
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import foto_duzen as fd
from ornek_uret import jpeg, png


class Temel(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.kok = Path(self._tmp.name)
        self.kaynak, self.hedef = self.kok / "kaynak", self.kok / "albüm"
        self.kaynak.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def yaz(self, ad, veri):
        p = self.kaynak / ad
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(veri)
        return p

    def dosyalar(self, klasor):
        return sorted(p.relative_to(klasor).as_posix() for p in Path(klasor).rglob("*")
                      if p.is_file() and p.name != fd.GUNLUK)


class Test1Tarih(Temel):
    def test_01_exif_intel_II(self):
        p = self.yaz("a.jpg", jpeg("2024:08:15 14:03:22", sira="<"))
        self.assertEqual(fd.tarih_bul(p), (datetime(2024, 8, 15, 14, 3, 22), "EXIF çekim"))

    def test_02_exif_motorola_MM(self):
        p = self.yaz("DSC_0412.JPG", jpeg("2024:08:16 09:12:30", sira=">"))
        self.assertEqual(fd.tarih_bul(p), (datetime(2024, 8, 16, 9, 12, 30), "EXIF çekim"))

    def test_03_exif_yoksa_dosya_adi(self):
        p = self.yaz("IMG-20240901-WA0003.jpg", jpeg())
        self.assertEqual(fd.tarih_bul(p), (datetime(2024, 9, 1), "dosya adı"))
        p = self.yaz("Screenshot_20241105-101500.png", png())
        self.assertEqual(fd.tarih_bul(p)[0].date().isoformat(), "2024-11-05")

    def test_04_son_care_dosya_saati(self):
        p = self.yaz("tatil.jpg", jpeg())
        os.utime(p, (datetime(2023, 7, 1, 12).timestamp(),) * 2)
        tarih, nereden = fd.tarih_bul(p)
        self.assertEqual((tarih.year, tarih.month), (2023, 7))
        self.assertIn("güvenilmez", nereden)

    def test_05_bozuk_exif_cokmez(self):
        tam = jpeg("2024:08:15 14:03:22")
        p = self.yaz("yarim.jpg", tam[:40])                  # EXIF bloğunun ortasında kesilmiş
        self.assertIsNone(fd.exif_tarihi(p))
        p = self.yaz("degil.jpg", b"bu bir fotograf degil")
        self.assertIn("dosya saati", fd.tarih_bul(p)[1])

    def test_06_bos_cekim_tarihi_yedege_duser(self):
        p = self.yaz("b.jpg", jpeg("0000:00:00 00:00:00", kayit="2022:03:04 05:06:07"))
        self.assertEqual(fd.tarih_bul(p), (datetime(2022, 3, 4, 5, 6, 7), "EXIF kayıt"))


class Test2Duzenleme(Temel):
    def ornekler(self):
        self.yaz("telefon/IMG_0001.jpg", jpeg("2024:08:15 14:03:22", model="Telefon"))
        self.yaz("makine/DSC_0412.JPG", jpeg("2024:08:16 09:12:30", sira=">", model="Makine"))
        self.yaz("whatsapp/IMG-20240901-WA0003.jpg", jpeg())

    def test_07_plan_hicbir_sey_kopyalamaz(self):
        self.ornekler()
        satirlar = fd.plan_yap(self.kaynak, self.hedef)
        self.assertEqual([s["durum"] for s in satirlar], ["kopyala"] * 3)
        self.assertFalse(self.hedef.exists())

    def test_08_yil_ay_klasorleri(self):
        self.ornekler()
        fd.uygula(self.kaynak, self.hedef)
        self.assertEqual(self.dosyalar(self.hedef), ["2024/2024-08/DSC_0412.JPG", "2024/2024-08/IMG_0001.jpg",
                                                     "2024/2024-09/IMG-20240901-WA0003.jpg"])

    def test_09_ayni_ad_farkli_fotograf_ezilmez(self):
        a = self.yaz("telefon/IMG_0001.jpg", jpeg("2024:08:15 14:03:22", model="Telefon"))
        b = self.yaz("zeynep/IMG_0001.jpg", jpeg("2024:08:17 10:05:00", model="Zeynep"))
        fd.uygula(self.kaynak, self.hedef)
        ay = self.hedef / "2024" / "2024-08"
        self.assertEqual(sorted(p.name for p in ay.iterdir()), ["IMG_0001.jpg", "IMG_0001_1.jpg"])
        self.assertEqual({fd.sha256(p) for p in ay.iterdir()}, {fd.sha256(a), fd.sha256(b)})

    def test_10_ayni_fotograf_bir_kez(self):
        veri = jpeg("2024:08:15 18:40:05")
        self.yaz("telefon/IMG_0002.jpg", veri)
        self.yaz("yedek/IMG_0002 (1).jpg", veri)
        satirlar = fd.uygula(self.kaynak, self.hedef)[1]
        self.assertEqual([s["durum"] for s in satirlar], ["kopyala", "aynısı var"])
        self.assertEqual(self.dosyalar(self.hedef), ["2024/2024-08/IMG_0002.jpg"])

    def test_11_tekrar_calistirmak_kopya_uretmez(self):
        self.ornekler()
        fd.uygula(self.kaynak, self.hedef)
        ikinci = fd.uygula(self.kaynak, self.hedef)[1]
        self.assertEqual({s["durum"] for s in ikinci}, {"zaten var"})
        self.assertEqual(len(self.dosyalar(self.hedef)), 3)

    def test_12_kaynaga_dokunmaz(self):
        self.ornekler()
        once = {p: (fd.sha256(p), p.stat().st_mtime) for p in fd.fotograflar(self.kaynak)}
        fd.uygula(self.kaynak, self.hedef)
        fd.geri_al(self.hedef)
        self.assertEqual(once, {p: (fd.sha256(p), p.stat().st_mtime) for p in fd.fotograflar(self.kaynak)})

    def test_13_dogrula_degisikligi_yakalar(self):
        self.ornekler()
        fd.uygula(self.kaynak, self.hedef)
        with open(self.hedef / "2024/2024-08/IMG_0001.jpg", "ab") as f:
            f.write(b"x")
        (self.hedef / "2024/2024-09/IMG-20240901-WA0003.jpg").unlink()
        self.assertEqual(sorted(d for _, d in fd.dogrula(self.hedef)), ["DEĞİŞMİŞ", "YOK", "tamam"])

    def test_14_geri_al_yalniz_kendi_kopyalarini_kaldirir(self):
        self.ornekler()
        fd.uygula(self.kaynak, self.hedef)
        (self.hedef / "benim_notum.txt").write_text("dokunma")           # kullanıcının kendi dosyası
        with open(self.hedef / "2024/2024-08/DSC_0412.JPG", "ab") as f:  # kopyadan sonra düzenlenmiş
            f.write(b"x")
        islem, sonuc = fd.geri_al(self.hedef)
        self.assertEqual(sorted(d for _, d in sonuc), ["DEĞİŞMİŞ, bırakıldı", "kaldırıldı", "kaldırıldı"])
        self.assertEqual(self.dosyalar(self.hedef), ["2024/2024-08/DSC_0412.JPG", "benim_notum.txt"])
        self.assertFalse((self.hedef / "2024/2024-09").exists())         # boş kalan klasör silindi
        self.assertEqual(fd.geri_al(self.hedef), (None, []))             # ikinci kez geri alınacak bir şey yok

    def test_15_yarim_dosya_kalmaz_gunluk_dogru(self):
        self.ornekler()
        islem, _ = fd.uygula(self.kaynak, self.hedef)
        self.assertEqual([p for p in self.hedef.rglob("*.part")], [])
        k = fd.kayitlar(self.hedef)
        self.assertEqual(len(k), 3)
        self.assertTrue(all(x["islem"] == islem and len(x["sha256"]) == 64 for x in k))
        self.assertTrue(all(fd.sha256(self.hedef / x["hedef"]) == x["sha256"] for x in k))


if __name__ == "__main__":
    unittest.main()
