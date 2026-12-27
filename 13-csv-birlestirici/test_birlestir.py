"""CSV birleştirici testleri: python3 -m unittest -v test_birlestir"""
import codecs
import contextlib
import csv
import io
import tempfile
import unittest
from pathlib import Path

import birlestir as b
import ornek_uret


def oku(yol, ayrac=","):
    with open(yol, encoding="utf-8", newline="") as f:
        return list(csv.reader(f, delimiter=ayrac))


def sessiz(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        kod = fn(*a)
    return kod, out.getvalue()


class Testler(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.k = Path(self.tmp.name)
        _, _, self.tablo = b.esleme_oku()

    def tearDown(self):
        self.tmp.cleanup()

    def dosya(self, ad, metin, kodlama="utf-8"):
        yol = self.k / ad
        yol.write_bytes(metin.encode(kodlama))
        return yol

    def test_01_kodlama_bom_utf8(self):
        self.assertEqual(b.kodlama_bul(codecs.BOM_UTF8 + "ad\n".encode()), "utf-8-sig")
        self.assertEqual(b.kodlama_bul("şehir\n".encode("utf-8")), "utf-8")

    def test_02_kodlama_utf16(self):
        self.assertEqual(b.kodlama_bul("Adı\tİl\n".encode("utf-16")), "utf-16")

    def test_03_kodlama_cp1254(self):
        ham = "Şehir;İl\nÇorum;Iğdır\n".encode("cp1254")
        self.assertEqual(b.kodlama_bul(ham), "cp1254")
        self.assertEqual(ham.decode(b.kodlama_bul(ham)).split("\n")[1], "Çorum;Iğdır")

    def test_04_ayrac_noktali_virgul_bosluk_ve_tarihle(self):
        metin = "Ad Soyad;Telefon;Tarih\nAyşe Yılmaz;0532 111 22 33;03.11.2026\nCan Er;0505 123 45 67;04.11.2026\n"
        self.assertEqual(b.ayrac_bul(metin), ";")

    def test_05_ayrac_sekme_ve_tirnakli_virgul(self):
        self.assertEqual(b.ayrac_bul("a\tb\tc\n1\t2\t3\n"), "\t")
        self.assertEqual(b.ayrac_bul('ad,sehir\n"Deniz, Dr.",Trabzon\n'), ",")

    def test_06_ayrac_yoksa_hata(self):
        with self.assertRaises(ValueError):
            b.ayrac_bul("tek sutun\nbir\niki\n")

    def test_07_basliklar_turkce_ve_ingilizce(self):
        sutunlar, eslenmeyen = b.basliklari_esle(["Adı", "EMAIL", "İl", "created_at", "Not"], self.tablo)
        self.assertEqual(sutunlar, {0: "ad", 1: "eposta", 2: "sehir", 3: "tarih"})
        self.assertEqual(eslenmeyen, ["Not"])
        self.assertEqual(len("İl".lower()), 3)          # Python: i + birleşen nokta

    def test_08_telefon(self):
        for t in ("+90 532 111 22 33", "05321112233", "(0532) 111 22 33", "532-111-2233"):
            self.assertEqual(b.telefon_duzelt(t), "0532 111 22 33")
        with self.assertRaises(ValueError):
            b.telefon_duzelt("0532 444")

    def test_09_tarih(self):
        for t in ("2026-11-03", "03.11.2026", "03/11/2026"):
            self.assertEqual(b.tarih_duzelt(t), "2026-11-03")
        with self.assertRaisesRegex(ValueError, "31.11.2026"):
            b.tarih_duzelt("31.11.2026")

    def test_10_eposta(self):
        self.assertEqual(b.kayit_temizle({"ad": " Ali  Er ", "eposta": " ALI@Ornek.COM "}),
                         {"ad": "Ali Er", "eposta": "ali@ornek.com"})
        with self.assertRaises(ValueError):
            b.kayit_temizle({"ad": "Burak", "eposta": "burak(at)ornek.com"})
        with self.assertRaises(ValueError):
            b.kayit_temizle({"ad": "Kimse", "eposta": "", "telefon": ""})

    def test_11_tekrar_eposta_ya_da_telefon_bos_alan_doldurulur(self):
        a = self.dosya("a.csv", "ad;eposta;telefon;sehir\nAyşe;ayse@ornek.com;;\nZeynep;;0542 555 66 77;\n")
        c = self.dosya("c.csv", "name,email,phone,city\nAyşe Y,AYSE@ornek.com,05321112233,İzmir\nZ. A.,,+905425556677,Eskişehir\n")
        _, temiz, bozuk, tekrar, _ = b.birlestir([a, c])
        self.assertEqual(len(temiz), 2)
        self.assertEqual(tekrar, ["c.csv:2 = a.csv:2", "c.csv:3 = a.csv:3"])
        self.assertEqual((temiz[0]["ad"], temiz[0]["telefon"], temiz[0]["sehir"]), ("Ayşe", "0532 111 22 33", "İzmir"))
        self.assertEqual(temiz[1]["sehir"], "Eskişehir")

    def test_12_eksik_ve_fazla_alanli_satir_bozuklara(self):
        y = self.dosya("w.csv", "ad,eposta,sehir,tarih\nElif,elif@ornek.com,Kadıköy, İstanbul,2026-11-15\n"
                                "Hakan,hakan@ornek.com,Mersin\nCan,can@ornek.com,Antalya,2026-11-14\n")
        _, temiz, bozuk, _, _ = b.birlestir([y])
        self.assertEqual([t["ad"] for t in temiz], ["Can"])
        self.assertEqual([(x["satir"], x["neden"]) for x in bozuk],
                         [(2, "4 alan bekleniyordu, 5 geldi"), (3, "4 alan bekleniyordu, 3 geldi")])

    def test_13_ornek_dosyalar_uctan_uca(self):
        ornek_uret.uret(self.k / "girdi")
        g = self.k / "girdi"
        kod, out = sessiz(b.main, ["b", "birlestir", str(g / "magaza_kasim.csv"), str(g / "web_formu.csv"),
                                   str(g / "excel_listesi.txt"), "--cikti", str(self.k / "temiz.csv")])
        self.assertEqual(kod, 0)
        self.assertIn("okunan 17 · temiz 8 · tekrar 5 · bozuk 4", out)
        bas, *satirlar = oku(self.k / "temiz.csv")
        self.assertEqual(len(satirlar), 8)
        self.assertEqual({s[3] for s in satirlar if s[0] in ("Selin Koç", "Oğuz Aksoy")}, {"Konya", "Adana"})
        self.assertEqual(len(oku(self.k / "bozuk.csv")), 5)

    def test_14_dosya_acilamazsa_hicbir_sey_yazilmaz(self):
        iyi = self.dosya("iyi.csv", "ad,eposta\nAli,ali@ornek.com\n")
        kotu = self.dosya("kotu.csv", "urun;fiyat\nkalem;10\n")
        cikti = self.k / "temiz.csv"
        cikti.write_text("eski tablo\n")
        kod, out = sessiz(b.main, ["b", "birlestir", str(iyi), str(kotu), "--cikti", str(cikti)])
        self.assertEqual(kod, 1)
        self.assertIn("zorunlu sütun yok: ad", out)
        self.assertEqual(cikti.read_text(), "eski tablo\n")
        self.assertEqual(list(self.k.glob("*.part")), [])

    def test_15_excel_secenegi_ve_tekrar_birlestirme_ayni_sonuc(self):
        ornek_uret.uret(self.k / "girdi")
        girdiler = [str(p) for p in sorted((self.k / "girdi").iterdir())]
        sessiz(b.main, ["b", "birlestir", *girdiler, "--cikti", str(self.k / "t1.csv"), "--excel"])
        ham = (self.k / "t1.csv").read_bytes()
        self.assertTrue(ham.startswith(codecs.BOM_UTF8))
        self.assertTrue(ham.decode("utf-8-sig").startswith("ad;eposta;telefon;sehir;tarih"))
        sessiz(b.main, ["b", "birlestir", str(self.k / "t1.csv"), "--cikti", str(self.k / "t2.csv")])
        bir = list(csv.reader(io.StringIO(ham.decode("utf-8-sig")), delimiter=";"))
        iki = oku(self.k / "t2.csv")
        self.assertEqual(bir, iki)


if __name__ == "__main__":
    unittest.main()
