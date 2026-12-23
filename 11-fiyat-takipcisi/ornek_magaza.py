"""Fiyat takipçisini denemek için yerel örnek mağaza. Ürünler uydurmadır; yalnız 127.0.0.1'de çalışır.
Gerçek bir mağaza sitesini kazımak yerine bunu kullan.
    python3 ornek_magaza.py                            # http://127.0.0.1:8081
    python3 ornek_magaza.py fiyat kulaklik-k200 1.099,90
    python3 ornek_magaza.py stok masa-lambasi yok      # ya da: var
Durum magaza.json dosyasında (MAGAZA_DOSYA ile değiştirilebilir); her istekte yeniden okunur.
"""
import html
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fiyat_takip import kurusa_cevir, tl

DOSYA = Path(os.environ.get("MAGAZA_DOSYA", "magaza.json"))
ILK = {   # bicim: jsonld (schema.org Product) ya da meta (yalnız itemprop=price etiketi)
    "kulaklik-k200": {"ad": "Kablosuz Kulaklık K-200 (örnek)", "fiyat": 129990, "stok": True, "bicim": "jsonld"},
    "termos-750": {"ad": "Çelik Termos 750 ml (örnek)", "fiyat": 44900, "stok": True, "bicim": "meta"},
    "masa-lambasi": {"ad": "LED Masa Lambası (örnek)", "fiyat": 84990, "stok": True, "bicim": "jsonld"},
}
ROBOTS = "User-agent: *\nDisallow: /kampanya/\nDisallow: /sepet\n"


def durum():
    return json.loads(DOSYA.read_text(encoding="utf-8")) if DOSYA.exists() else json.loads(json.dumps(ILK))


def sayfa(u):
    """Bir ürün sayfası: görünen fiyat Türkçe biçimde, JSON-LD'deki fiyat schema.org biçiminde (1299.90)."""
    ad, gorunen = html.escape(u["ad"]), tl(u["fiyat"]) if u["stok"] else "Tükendi"
    if u["bicim"] == "jsonld":
        teklif = {"@type": "Offer", "priceCurrency": "TRY"}
        if u["stok"]:
            teklif.update(price=f"{u['fiyat'] // 100}.{u['fiyat'] % 100:02d}", availability="https://schema.org/InStock")
        else:
            teklif["availability"] = "https://schema.org/OutOfStock"   # tükenince fiyat yazılmıyor
        ld = json.dumps({"@context": "https://schema.org", "@type": "Product", "name": u["ad"], "offers": teklif},
                        ensure_ascii=False)
        bas = f'<script type="application/ld+json">{ld}</script>'
    else:
        bas = f'<meta itemprop="price" content="{u["fiyat"] // 100}.{u["fiyat"] % 100:02d}">'
        if not u["stok"]:
            bas += '<meta itemprop="availability" content="https://schema.org/OutOfStock">'
    return (f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>{ad}</title>{bas}</head>'
            f'<body><h1>{ad}</h1><p class="fiyat">{gorunen}</p><p>Bu bir örnek mağazadır.</p></body></html>')


class Magaza(BaseHTTPRequestHandler):
    def do_GET(self):
        yol = self.path.split("?")[0]
        urunler = durum()
        if yol == "/robots.txt":
            return self.cevap(200, ROBOTS, "text/plain")
        if yol.startswith("/yavas/"):                # cevabı geciken sayfa (zaman aşımını denemek için)
            time.sleep(float(yol.rsplit("/", 1)[1] or 5))
            return self.cevap(200, "<html>geç geldi</html>")
        if yol.startswith("/kampanya/"):
            return self.cevap(200, sayfa({"ad": "Günün fırsatı (örnek)", "fiyat": 9990, "stok": True, "bicim": "jsonld"}))
        anahtar = yol.removeprefix("/urun/")
        if yol.startswith("/urun/") and anahtar in urunler:
            return self.cevap(200, sayfa(urunler[anahtar]))
        self.cevap(404, "<html>bulunamadı</html>")

    def cevap(self, kod, metin, tur="text/html"):
        veri = metin.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", f"{tur}; charset=utf-8")
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def log_message(self, *a):
        pass


def sunucu(port=8081):
    return ThreadingHTTPServer(("127.0.0.1", port), Magaza)


def main(argv):
    if len(argv) == 4 and argv[1] in ("fiyat", "stok"):
        urunler = durum()
        u = urunler[argv[2]]
        if argv[1] == "fiyat":
            u["fiyat"] = kurusa_cevir(argv[3])
        else:
            u["stok"] = argv[3] == "var"
        DOSYA.write_text(json.dumps(urunler, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{argv[2]}: {tl(u['fiyat'])}, {'stokta' if u['stok'] else 'tükendi'}")
        return 0
    if len(argv) > 1:
        print(__doc__)
        return 1
    s = sunucu(int(os.environ.get("MAGAZA_PORT", 8081)))
    print(f"örnek mağaza: http://127.0.0.1:{s.server_address[1]}  (Ctrl+C ile durur)", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
