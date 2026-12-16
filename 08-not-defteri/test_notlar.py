"""Not defteri testleri: her test geçici bir veritabanıyla çalışır, gerçek notlarına dokunmaz."""
import tempfile
import unittest
from pathlib import Path

import notlar


class NotDefteriTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = notlar.baglan(str(Path(self.tmp.name) / "test.db"))

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def ids(self, sorgu, etiket=None):
        return [r[0] for r in notlar.ara(self.db, sorgu, etiket)]

    def test_01_ekle_ve_oku(self):
        n = notlar.ekle(self.db, "Alışveriş listesi\nsüt, ekmek, peynir")
        self.assertEqual(self.db.execute("SELECT baslik, govde FROM notlar WHERE id=?", (n,)).fetchone(),
                         ("Alışveriş listesi", "süt, ekmek, peynir"))

    def test_02_bos_not_eklenmez(self):
        with self.assertRaises(ValueError):
            notlar.ekle(self.db, "   \n  ")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM notlar").fetchone()[0], 0)

    def test_03_hashtag_etiket_olur(self):
        n = notlar.ekle(self.db, "Sunucu şifresi değişti #İş #sunucu", etiket=["Acil"])
        self.assertEqual([e for (e,) in self.db.execute("SELECT ad FROM etiketler WHERE not_id=? ORDER BY ad", (n,))],
                         ["acil", "iş", "sunucu"])

    def test_04_sade_turkce_ve_uzunluk(self):
        for metin, beklenen in [("İSTANBUL Toplantısı", "istanbul toplantisi"), ("IŞIK Çağrı", "isik cagri")]:
            self.assertEqual(notlar.sade(metin), beklenen)
            self.assertEqual(len(notlar.sade(metin)), len(metin))

    def test_05_turkce_harf_yazmadan_bulur(self):
        n = notlar.ekle(self.db, "Pazartesi toplantı notları\nŞirket hedefleri konuşuldu")
        for sorgu in ("toplanti", "TOPLANTI", "şirket", "sirket", "PAZARTESİ"):
            self.assertEqual(self.ids(sorgu), [n], sorgu)

    def test_06_ek_alan_kelimeyi_bulur(self):
        n = notlar.ekle(self.db, "Toplantısı ertelendi\nİstanbul'daki ofiste")
        self.assertEqual(self.ids("toplantı"), [n])
        self.assertEqual(self.ids("istanbul"), [n])

    def test_07_iki_kelime_birlikte_aranir(self):
        a = notlar.ekle(self.db, "Elektrik faturası\nson gün cuma")
        notlar.ekle(self.db, "Su faturası ödendi")
        self.assertEqual(self.ids("fatura son"), [a])

    def test_08_kesme_isareti_cokertmez(self):
        n = notlar.ekle(self.db, "Ali'nin doğum günü\nhediye: kitap")
        self.assertEqual(self.ids("Ali'nin"), [n])

    def test_09_tire_ve_isaretler_cokertmez(self):
        n = notlar.ekle(self.db, "E-posta ayarları\nSMTP 587, uygulama şifresi")
        self.assertEqual(self.ids("e-posta"), [n])
        for sorgu in ("c++", "ne?", "100%", 'tırnak"', "AND", "NOT", "-"):
            self.assertIsInstance(notlar.ara(self.db, sorgu), list, sorgu)

    def test_10_bos_sorgu_bos_liste(self):
        notlar.ekle(self.db, "bir not")
        self.assertEqual(notlar.ara(self.db, "   ???  "), [])

    def test_11_duzenlenen_not_yeni_haliyle_bulunur(self):
        n = notlar.ekle(self.db, "Wi-Fi şifresi\neski: kedi123")
        notlar.duzenle(self.db, n, "Wi-Fi şifresi\nyeni: kopek456")
        self.assertEqual(self.ids("kopek456"), [n])
        self.assertEqual(self.ids("kedi123"), [])

    def test_12_silinen_not_aramada_cikmaz(self):
        n = notlar.ekle(self.db, "Geçici not silinecek")
        self.assertEqual(notlar.sil(self.db, n), 1)
        self.assertEqual(self.ids("gecici"), [])
        self.assertEqual(notlar.sil(self.db, n), 0)

    def test_13_etiket_filtresi(self):
        a = notlar.ekle(self.db, "Fatura #ev")
        b = notlar.ekle(self.db, "Fatura #iş")
        self.assertEqual(self.ids("fatura", "ev"), [a])
        self.assertEqual(self.ids("fatura", "#İŞ"), [b])
        self.assertEqual(self.ids("ev"), [a])   # etiket de aranır

    def test_14_baslikta_gecen_once_gelir(self):
        govdede = notlar.ekle(self.db, "Haftalık plan\nbu hafta yedekleme kontrol edilecek, sonra rapor")
        baslikta = notlar.ekle(self.db, "Yedekleme\nher gece 03:00")
        self.assertEqual(self.ids("yedekleme"), [baslikta, govdede])

    def test_15_disa_aktar_ve_yeniden_dizinle(self):
        notlar.ekle(self.db, "Çay & Kahve: sipariş?\nfiltre kahve #ev")
        notlar.ekle(self.db, "İkinci not")
        klasor = Path(self.tmp.name) / "yedek"
        self.assertEqual(notlar.disa_aktar(self.db, klasor), 2)
        self.assertEqual(sorted(p.name for p in klasor.iterdir()),
                         ["0001-cay-kahve-siparis.md", "0002-ikinci-not.md"])
        self.assertIn("etiketler: [ev]", (klasor / "0001-cay-kahve-siparis.md").read_text(encoding="utf-8"))
        self.db.execute("DELETE FROM dizin")   # dizin bozuldu / boşaldı
        self.assertEqual(self.ids("kahve"), [])
        self.assertEqual(notlar.yeniden_dizinle(self.db), 2)
        self.assertEqual(self.ids("kahve"), [1])


if __name__ == "__main__":
    unittest.main()
