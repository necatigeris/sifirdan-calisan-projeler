"""Yerel test alıcısı: n8n akışının "gönderdiği" her şeyi kaydeder. Gerçek dış servis yok.

  POST /onay-istegi   → onay bekleyen içerik (resume_url ile)
  POST /gonder        → onaylanıp gönderilen içerik
  POST /hata-raporu   → doğrulamadan geçemeyen ya da reddedilen içerik
  GET  /kayitlar      → hepsi (JSON)
  POST /sifirla       → kayıtları temizler (testler için)

Çalıştırma: python3 alici.py [host] [port]   (varsayılan 127.0.0.1 47681)
"""
import json
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KUTULAR = ("onay-istegi", "gonder", "hata-raporu")
KAYIT = {k: [] for k in KUTULAR}
KILIT = threading.Lock()


class Alici(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def cevap(self, kod, veri):
        govde = json.dumps(veri, ensure_ascii=False).encode()
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        if self.path == "/kayitlar":
            with KILIT:
                return self.cevap(200, KAYIT)
        self.cevap(404, {"hata": "yok"})

    def do_POST(self):
        yol = self.path.strip("/")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 20_000:
            return self.cevap(413, {"hata": "çok büyük"})
        try:
            veri = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self.cevap(400, {"hata": "JSON değil"})
        with KILIT:
            if yol == "sifirla":
                for k in KUTULAR:
                    KAYIT[k].clear()
                return self.cevap(200, {"durum": "temiz"})
            if yol not in KUTULAR:
                return self.cevap(404, {"hata": "yok"})
            veri["_alindi"] = datetime.now(timezone.utc).strftime("%H:%M:%S")
            KAYIT[yol].append(veri)
        self.cevap(200, {"durum": "alındı", "kutu": yol})


if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 47681
    srv = ThreadingHTTPServer((host, port), Alici)
    print(f"Test alıcısı hazır: http://{host}:{port}/", flush=True)
    srv.serve_forever()
