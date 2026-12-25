import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from datetime import datetime
from pathlib import Path

import ornek_uret
import yedekle as y

BURASI = Path(__file__).resolve().parent


def an(metin):
    return datetime.strptime(metin, y.BICIM)


class Ortam(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.kaynak, self.depo = self.t / "belgeler", self.t / "depo"
        ornek_uret.uret(self.kaynak)
        self.cikti = []

    def al(self, saat):
        return y.yedek_al(self.kaynak, self.depo, an(saat), yaz=self.cikti.append)

    def son(self):
        return y.goruntu_oku(self.depo, y.goruntuler(self.depo)[-1])["dosyalar"]


class Yedek(Ortam):
    def test_01_ilk_yedek_her_dosyayi_ozetinin_adiyla_saklar(self):
        self.assertEqual(self.al("2026-12-26 09:00"), 0)
        d = self.son()
        self.assertEqual(len(d), 8)
        for goreli, bilgi in d.items():
            icerik = (self.kaynak / goreli).read_bytes()
            self.assertEqual(bilgi["sha256"], hashlib.sha256(icerik).hexdigest())
            self.assertEqual(y.nesne_yolu(self.depo, bilgi["sha256"]).read_bytes(), icerik)

    def test_02_ayni_icerik_bir_kez_saklanir(self):
        self.al("2026-12-26 09:00")
        nesneler = [p for p in (self.depo / "nesne").rglob("*") if p.is_file()]
        self.assertEqual(len(nesneler), 7)            # 8 dosya, biri kopya
        d = self.son()
        self.assertEqual(d["fotograflar/tatil_001.jpg"]["sha256"], d["indirilenler/IMG_tatil.jpg"]["sha256"])

    def test_03_degismeyen_dosya_yeniden_okunmaz(self):
        self.al("2026-12-26 09:00")
        with unittest.mock.patch.object(y, "dosya_ozeti", wraps=y.dosya_ozeti) as oz:
            self.al("2026-12-26 10:00")
        self.assertEqual(oz.call_count, 0)
        self.assertIn("  yeni 0 · değişen 0 · aynı 8 · silinen 0", self.cikti)

    def test_04_tarihi_korunan_degisiklik_yakalanir(self):
        self.al("2026-12-26 09:00")
        f = self.kaynak / "faturalar/elektrik_kasim.csv"
        st = f.stat()
        f.write_text(f.read_text(encoding="utf-8").replace("1.250,00", "1.750,00"), encoding="utf-8")
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))  # boyut ve değişiklik zamanı aynı
        self.assertEqual((f.stat().st_size, f.stat().st_mtime_ns), (st.st_size, st.st_mtime_ns))
        self.al("2026-12-26 10:00")
        self.assertEqual(self.son()["faturalar/elektrik_kasim.csv"]["sha256"], y.dosya_ozeti(f))

    def test_05_fark_yeni_degisen_silinen(self):
        self.al("2026-12-26 09:00")
        (self.kaynak / "notlar.txt").write_text("değişti\n", encoding="utf-8")
        (self.kaynak / "yeni.txt").write_text("merhaba\n", encoding="utf-8")
        (self.kaynak / "faturalar/su_kasim.csv").unlink()
        self.al("2026-12-27 09:00")
        _, _, satirlar = y.fark(self.depo)
        self.assertEqual(satirlar, ["+ yeni.txt", "~ notlar.txt", "- faturalar/su_kasim.csv"])

    def test_06_yeniden_adlandirma_yeni_nesne_eklemez(self):
        self.al("2026-12-26 09:00")
        (self.kaynak / "video").rename(self.kaynak / "videolar")
        self.al("2026-12-27 09:00")
        g = y.goruntu_oku(self.depo, "2026-12-27_0900")
        self.assertEqual(g["eklenen_bayt"], 0)
        self.assertIn("videolar/dogum_gunu.mp4", g["dosyalar"])


class GeriYukleme(Ortam):
    def test_07_icerik_tarih_ve_izin_korunur(self):
        os.chmod(self.kaynak / "notlar.txt", 0o600)
        self.al("2026-12-26 09:00")
        hedef = self.t / "geri"
        self.assertEqual(y.geri_yukle(self.depo, "2026-12-26_0900", hedef, yaz=self.cikti.append), 0)
        for goreli in self.son():
            a, b = self.kaynak / goreli, hedef / goreli
            self.assertEqual(a.read_bytes(), b.read_bytes(), goreli)
            self.assertEqual(a.stat().st_mtime_ns, b.stat().st_mtime_ns)
        self.assertEqual((hedef / "notlar.txt").stat().st_mode & 0o777, 0o600)

    def test_08_yalniz_bir_yol_ve_eski_surum(self):
        self.al("2026-12-26 09:00")
        (self.kaynak / "notlar.txt").write_text("yeni hâli\n", encoding="utf-8")
        self.al("2026-12-27 09:00")
        hedef = self.t / "geri"
        y.geri_yukle(self.depo, "2026-12-26_0900", hedef, "notlar.txt", yaz=self.cikti.append)
        self.assertEqual([p.name for p in hedef.iterdir()], ["notlar.txt"])
        self.assertIn("diş hekimi", (hedef / "notlar.txt").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            y.geri_yukle(self.depo, "2026-12-26_0900", hedef, yaz=self.cikti.append)   # boş değil

    def test_09_bozuk_nesne_yazilmaz_digerleri_yazilir(self):
        self.al("2026-12-26 09:00")
        nesne = y.nesne_yolu(self.depo, self.son()["video/dogum_gunu.mp4"]["sha256"])
        b = bytearray(nesne.read_bytes()); b[1000] ^= 1; nesne.write_bytes(b)   # tek bit
        hedef = self.t / "geri"
        self.assertEqual(y.geri_yukle(self.depo, "2026-12-26_0900", hedef, yaz=self.cikti.append), 1)
        self.assertFalse((hedef / "video/dogum_gunu.mp4").exists())
        self.assertTrue((hedef / "notlar.txt").exists())
        self.assertTrue(any(s.startswith("  BOZUK video/dogum_gunu.mp4") for s in self.cikti))

    def test_10_guvensiz_yol_reddedilir(self):
        self.al("2026-12-26 09:00")
        yol = self.depo / "goruntu" / "2026-12-26_0900.json"
        g = json.loads(yol.read_text(encoding="utf-8"))
        g["dosyalar"]["../disari.txt"] = g["dosyalar"]["notlar.txt"]
        yol.write_text(json.dumps(g), encoding="utf-8")
        with self.assertRaises(ValueError):
            y.geri_yukle(self.depo, "2026-12-26_0900", self.t / "geri", yaz=self.cikti.append)
        self.assertFalse((self.t / "disari.txt").exists())


class Dogrulama(Ortam):
    def test_11_bozuk_nesneyi_bulur(self):
        self.al("2026-12-26 09:00")
        self.assertEqual(y.dogrula(self.depo, yaz=self.cikti.append), 0)
        nesne = y.nesne_yolu(self.depo, self.son()["fotograflar/tatil_001.jpg"]["sha256"])
        b = bytearray(nesne.read_bytes()); b[0] ^= 1; nesne.write_bytes(b)
        self.cikti.clear()
        self.assertEqual(y.dogrula(self.depo, yaz=self.cikti.append), 1)
        self.assertTrue(self.cikti[0].startswith("BOZUK"))
        self.assertIn("2 yerde", self.cikti[0])        # fotoğraf ve kopyası aynı nesneyi kullanıyor

    def test_12_eksik_nesneyi_bulur(self):
        self.al("2026-12-26 09:00")
        y.nesne_yolu(self.depo, self.son()["notlar.txt"]["sha256"]).unlink()
        self.cikti.clear()
        self.assertEqual(y.dogrula(self.depo, yaz=self.cikti.append), 1)
        self.assertTrue(self.cikti[0].startswith("EKSİK"))


@unittest.skipUnless(sys.platform.startswith("linux"), "dosya boyutu sınırı (RLIMIT_FSIZE) Linux'ta denendi")
class YaridaKalan(Ortam):
    def sinirli_al(self, kb):
        import resource
        def sinir():
            resource.setrlimit(resource.RLIMIT_FSIZE, (kb * 1024, kb * 1024))   # disk dolması gibi
        return subprocess.run([sys.executable, str(BURASI / "yedekle.py"), "al", str(self.kaynak), str(self.depo)],
                              preexec_fn=sinir, capture_output=True, text=True, cwd=BURASI)

    def test_13_yarida_kalan_calistirma_goruntu_yazmaz(self):
        r = self.sinirli_al(1024)
        self.assertEqual(r.returncode, 1)
        self.assertIn("görüntü YAZILMADI", r.stdout)
        self.assertEqual(y.goruntuler(self.depo), [])
        self.assertEqual(list((self.depo / "nesne").glob(".*.part")), [])

    def test_14_yarim_nesne_sonraki_yedekte_tamamlanir(self):
        self.sinirli_al(1024)
        self.assertEqual(self.al("2026-12-26 09:00"), 0)
        self.assertEqual(y.dogrula(self.depo, yaz=self.cikti.append), 0)
        hedef = self.t / "geri"
        self.assertEqual(y.geri_yukle(self.depo, "2026-12-26_0900", hedef, yaz=self.cikti.append), 0)
        self.assertEqual((hedef / "video/dogum_gunu.mp4").stat().st_size, 3_000_000)


class Kaynak(Ortam):
    def test_15_depo_kendini_yedeklemez_baglanti_atlanir(self):
        ic_depo = self.kaynak / ".yedek"
        (self.kaynak / "kisayol.txt").symlink_to(self.kaynak / "notlar.txt")
        y.yedek_al(self.kaynak, ic_depo, an("2026-12-26 09:00"), yaz=self.cikti.append)
        d = y.goruntu_oku(ic_depo, "2026-12-26_0900")["dosyalar"]
        self.assertFalse(any(k.startswith(".yedek") for k in d))
        self.assertNotIn("kisayol.txt", d)
        self.assertIn("  atlandı (bağlantı/özel dosya): kisayol.txt", self.cikti)


if __name__ == "__main__":
    unittest.main()
