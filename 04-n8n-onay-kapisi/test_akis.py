"""Çalışan n8n akışını uçtan uca test eder: gerçek HTTP istekleri, gerçek onay linkleri.

Ortam: n8n http://127.0.0.1:5679 (akış yayında), test alıcısı http://127.0.0.1:47681
Çalıştırma: python3 -m unittest -v test_akis
"""
import json
import os
import time
import unittest
import urllib.error
import urllib.request
import uuid

N8N = os.environ.get("N8N_URL", "http://127.0.0.1:5679")
ALICI = os.environ.get("ALICI_URL", "http://127.0.0.1:47681")
FORM = N8N + "/webhook/icerik"


def istek(url, veri=None, method=None):
    govde = json.dumps(veri).encode() if veri is not None else None
    r = urllib.request.Request(url, data=govde, method=method or ("POST" if govde else "GET"),
                               headers={"Content-Type": "application/json"} if govde else {})
    try:
        with urllib.request.urlopen(r, timeout=15) as cevap:
            metin = cevap.read().decode()
            return cevap.status, (json.loads(metin) if metin.startswith(("{", "[")) else metin)
    except urllib.error.HTTPError as e:
        metin = e.read().decode()
        return e.code, (json.loads(metin) if metin.startswith(("{", "[")) else metin)


def kayitlar():
    return istek(ALICI + "/kayitlar")[1]


def bekle(kutu, id, saniye=10):
    """Alıcıda bu id için kayıt görünene kadar bekler; bulamazsa None."""
    son = time.time() + saniye
    while time.time() < son:
        for k in kayitlar()[kutu]:
            if k.get("id") == id:
                return k
        time.sleep(0.3)
    return None


def icerik(id=None, baslik="Haftalık bülten", metin="Bu hafta üç yeni bölüm yayında."):
    return {"id": id or "t-" + uuid.uuid4().hex[:8], "baslik": baslik, "metin": metin}


class OnayKapisiTests(unittest.TestCase):
    def setUp(self):
        istek(ALICI + "/sifirla", {})

    def test_01_gecerli_icerik_onay_bekler(self):
        v = icerik()
        self.assertEqual(istek(FORM, v), (202, {"durum": "onay_bekliyor", "id": v["id"]}))
        self.assertIsNotNone(bekle("onay-istegi", v["id"]))
        time.sleep(1)
        self.assertEqual([k for k in kayitlar()["gonder"] if k["id"] == v["id"]], [])  # onaysız gönderim yok

    def test_02_onaylaninca_bir_kez_gonderilir(self):
        v = icerik()
        istek(FORM, v)
        onay = bekle("onay-istegi", v["id"])
        self.assertEqual(istek(onay["onay_linki"])[0], 200)
        gonderilen = bekle("gonder", v["id"])
        self.assertEqual((gonderilen["baslik"], gonderilen["metin"]), (v["baslik"], v["metin"]))
        self.assertEqual(len([k for k in kayitlar()["gonder"] if k["id"] == v["id"]]), 1)

    def test_03_reddedilince_gonderilmez(self):
        v = icerik()
        istek(FORM, v)
        onay = bekle("onay-istegi", v["id"])
        istek(onay["red_linki"])
        rapor = bekle("hata-raporu", v["id"])
        self.assertIn("onaylanmadı", rapor["sebep"])
        self.assertEqual([k for k in kayitlar()["gonder"] if k["id"] == v["id"]], [])

    def test_04_bozuk_veri_hata_dalina_duser(self):
        v = icerik(baslik="", metin="kısa")
        kod, cevap = istek(FORM, v)
        self.assertEqual(kod, 400)
        self.assertEqual(cevap["hatalar"], ["baslik 3-120 karakter olmalı", "metin 10-2000 karakter olmalı"])
        self.assertIsNotNone(bekle("hata-raporu", v["id"]))
        self.assertEqual(kayitlar()["onay-istegi"], [])

    def test_05_yasakli_ifade(self):
        kod, cevap = istek(FORM, icerik(metin="Hesap için IBAN numaranı buraya yaz."))
        self.assertEqual((kod, cevap["hatalar"]), (400, ["yasaklı ifade: iban"]))

    def test_06_ayni_kayit_iki_kez_islenmez(self):
        v = icerik()
        self.assertEqual(istek(FORM, v)[0], 202)
        self.assertEqual(istek(FORM, v), (200, {"durum": "tekrar", "id": v["id"]}))
        bekle("onay-istegi", v["id"])
        time.sleep(1)
        self.assertEqual(len([k for k in kayitlar()["onay-istegi"] if k["id"] == v["id"]]), 1)


if __name__ == "__main__":
    unittest.main()
