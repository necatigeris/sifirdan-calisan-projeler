"""Yerel test alıcısı: gerçek e-posta hesabı, Discord ya da Slack olmadan botu denemek için.

    python3 yerel_alici.py                    # SMTP 127.0.0.1:8025 + webhook http://127.0.0.1:8026/
    python3 yerel_alici.py --sessiz-webhook   # webhook isteği alır ama hiç cevap vermez
Gelen her mesaj ekrana yazılır ve gelen/ klasörüne kaydedilir. Yalnızca 127.0.0.1'de dinler.
"""
import json
import socketserver
import sys
import threading
import time
from email import message_from_bytes, policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

GELEN = Path("gelen")
KILIT = threading.Lock()


def kaydet(tur, konu, govde):
    with KILIT:
        GELEN.mkdir(exist_ok=True)
        n = len(list(GELEN.iterdir())) + 1
        (GELEN / f"{n:03d}-{tur}.txt").write_text(f"{konu}\n\n{govde}\n", encoding="utf-8")
    print(f"[{tur}] {konu}", flush=True)


class SmtpIsleyici(socketserver.StreamRequestHandler):
    """SMTP'nin en küçük hâli: EHLO/HELO, MAIL, RCPT, DATA, QUIT. TLS ve kimlik doğrulama yok."""

    def satir(self, s):
        self.wfile.write(s.encode() + b"\r\n")

    def handle(self):
        self.satir("220 yerel-alici hazir")
        for ham in iter(self.rfile.readline, b""):
            komut = ham.decode("ascii", "replace").strip().upper()
            if komut.startswith("EHLO"):
                self.wfile.write(b"250-yerel-alici\r\n250 8BITMIME\r\n")
            elif komut.startswith(("HELO", "MAIL", "RCPT", "RSET", "NOOP")):
                self.satir("250 tamam")
            elif komut == "DATA":
                self.satir("354 bitirmek icin tek satirda nokta")
                parcalar = []
                for s in iter(self.rfile.readline, b""):
                    if s in (b".\r\n", b".\n"):
                        break
                    parcalar.append(s[1:] if s.startswith(b"..") else s)
                msg = message_from_bytes(b"".join(parcalar), policy=policy.default)
                kaydet("e-posta", msg["Subject"], msg.get_content().strip())
                self.satir("250 alindi")
            elif komut == "QUIT":
                self.satir("221 gule gule")
                return
            else:
                self.satir("502 desteklenmiyor")


class WebhookIsleyici(BaseHTTPRequestHandler):
    sessiz = 0        # >0 ise isteği alır, bu kadar saniye cevapsız bekler (takılan servis)
    hata_sayisi = 0   # ilk N isteğe 500 döner (tekrar deneme denemesi)

    def do_POST(self):
        govde = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        cls = type(self)
        if cls.sessiz:
            time.sleep(cls.sessiz)
            return
        if cls.hata_sayisi > 0:
            cls.hata_sayisi -= 1
            self.send_error(500)
            return
        veri = json.loads(govde)
        konu, _, metin = (veri.get("content") or veri.get("text") or "").partition("\n\n")
        kaydet("webhook", konu, metin)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):
        pass


class SmtpSunucu(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def baslat(smtp_port=8025, webhook_port=8026, sessiz=0, hata=0):
    """İki alıcıyı arka planda başlatır; (smtp, webhook) sunucularını döndürür. Port 0: boş port."""
    WebhookIsleyici.sessiz, WebhookIsleyici.hata_sayisi = sessiz, hata
    smtp = SmtpSunucu(("127.0.0.1", smtp_port), SmtpIsleyici)
    web = ThreadingHTTPServer(("127.0.0.1", webhook_port), WebhookIsleyici)
    for s in (smtp, web):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    return smtp, web


if __name__ == "__main__":
    sessiz = 3600 if "--sessiz-webhook" in sys.argv else 0
    baslat(sessiz=sessiz)
    print("dinleniyor: SMTP 127.0.0.1:8025 · webhook http://127.0.0.1:8026/"
          + (" (sessiz: cevap vermez)" if sessiz else ""), flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
