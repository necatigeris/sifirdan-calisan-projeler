"""Site Nöbetçisi testleri. İnternete çıkmaz: kendi sahte sitesini açar.
python3 -m unittest -v test_nobetci
"""
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import nobetci

MOD = {"hal": "iyi"}   # iyi | hata500 | yavas | yonlendir


class SahteSite(BaseHTTPRequestHandler):
    def do_GET(self):
        MOD["son_yol"] = self.path
        m = MOD["hal"]
        if m == "yavas":
            time.sleep(1.5)
        if m == "hata500":
            self.send_response(500); self.end_headers(); self.wfile.write(b"bozuk"); return
        if m == "yonlendir" and self.path == "/":
            self.send_response(301); self.send_header("Location", "/yeni"); self.end_headers(); return
        self.send_response(200); self.end_headers(); self.wfile.write(b"merhaba")

    def log_message(self, *a):
        pass


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), SahteSite)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        # HTTP konuşmayan bir port (ör. yanlışlıkla SSH portu yazılmış)
        cls.cop = socket.socket(); cls.cop.bind(("127.0.0.1", 0)); cls.cop.listen()
        cls.cop_url = f"http://127.0.0.1:{cls.cop.getsockname()[1]}/"

        def cop_sunucu():
            while True:
                try:
                    c, _ = cls.cop.accept()
                except OSError:
                    return
                c.recv(1024); c.sendall(b"SSH-2.0-OpenSSH_9.6\r\n"); c.close()
        threading.Thread(target=cop_sunucu, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.cop.close()

    def setUp(self):
        MOD["hal"] = "iyi"
        self.db = nobetci.baglan(":memory:")

    def test_01_ayakta_site(self):
        ok, kod, ms, hata = nobetci.yokla(self.url)
        self.assertTrue(ok); self.assertEqual(kod, 200); self.assertIsNone(hata)

    def test_02_500_hatasi(self):
        MOD["hal"] = "hata500"
        ok, kod, ms, hata = nobetci.yokla(self.url)
        self.assertFalse(ok); self.assertEqual(kod, 500); self.assertEqual(hata, "HTTP 500")

    def test_03_kapali_port(self):
        ok, kod, ms, hata = nobetci.yokla("http://127.0.0.1:9/")
        self.assertFalse(ok); self.assertIsNone(kod); self.assertTrue(hata)

    def test_04_zaman_asimi_yakalanir(self):
        MOD["hal"] = "yavas"
        ok, kod, ms, hata = nobetci.yokla(self.url, zaman_asimi=0.5)
        self.assertFalse(ok); self.assertEqual(hata, "zaman aşımı")

    def test_05_yonlendirme_basarili_sayilir(self):
        MOD["hal"] = "yonlendir"
        ok, kod, ms, hata = nobetci.yokla(self.url)
        self.assertTrue(ok); self.assertEqual(kod, 200)

    def test_06_tek_hata_alarm_degil(self):
        self.assertIsNone(nobetci.isle(self.db, "s", (False, 500, 10, "HTTP 500")))

    def test_07_iki_hata_coktu(self):
        nobetci.isle(self.db, "s", (False, 500, 10, "HTTP 500"))
        self.assertEqual(nobetci.isle(self.db, "s", (False, 500, 10, "HTTP 500")), "COKTU")

    def test_08_coktu_alarmi_bir_kez(self):
        olaylar = [nobetci.isle(self.db, "s", (False, 500, 10, "x")) for _ in range(6)]
        self.assertEqual(olaylar.count("COKTU"), 1)

    def test_09_duzeldi(self):
        for _ in range(3):
            nobetci.isle(self.db, "s", (False, 500, 10, "x"))
        self.assertEqual(nobetci.isle(self.db, "s", (True, 200, 40, None)), "DUZELDI")
        self.assertIsNone(nobetci.isle(self.db, "s", (True, 200, 40, None)))

    def test_10_calisma_orani(self):
        t = time.time()
        for i, ok in enumerate([True, True, True, False]):
            nobetci.isle(self.db, "s", (ok, 200 if ok else 500, 100, None), simdi=t - i)
        oran, ort = nobetci.calisma_orani(self.db, "s", simdi=t)
        self.assertEqual(oran, 75.0); self.assertEqual(ort, 100)

    def test_11_panel_kacis(self):
        ayar = {"siteler": [{"ad": "<script>x</script>", "url": self.url}]}
        html = nobetci.panel_html(self.db, ayar)
        self.assertNotIn("<script>x", html); self.assertIn("&lt;script&gt;", html)

    def test_12_uctan_uca_tur(self):
        ayar = {"siteler": [{"ad": "sahte", "url": self.url}], "zaman_asimi": 2}
        MOD["hal"] = "hata500"
        self.assertEqual(nobetci.tur(self.db, ayar), [])
        self.assertEqual(nobetci.tur(self.db, ayar), [("sahte", "COKTU")])
        MOD["hal"] = "iyi"
        self.assertEqual(nobetci.tur(self.db, ayar), [("sahte", "DUZELDI")])

    def test_13_turkce_adres(self):
        ok, kod, ms, hata = nobetci.yokla(self.url + "ürünler?kategori=çay")
        self.assertTrue(ok, hata)
        self.assertEqual(MOD["son_yol"], "/%C3%BCr%C3%BCnler?kategori=%C3%A7ay")

    def test_14_http_olmayan_cevap(self):
        ok, kod, ms, hata = nobetci.yokla(self.cop_url)
        self.assertFalse(ok); self.assertIsNone(kod); self.assertIn("geçersiz cevap", hata)

    def test_15_bir_site_digerlerini_durdurmaz(self):
        ayar = {"siteler": [{"ad": "bozuk", "url": self.cop_url}, {"ad": "iyi", "url": self.url}]}
        for _ in range(2):
            olaylar = nobetci.tur(self.db, ayar)
        self.assertEqual(olaylar, [("bozuk", "COKTU")])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM yoklama WHERE site='iyi'").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
