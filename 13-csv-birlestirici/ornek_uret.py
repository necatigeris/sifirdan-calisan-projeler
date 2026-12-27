"""Deneme dosyaları: aynı müşteri listesinin üç farklı kaynaktan gelmiş hâli.
    python3 ornek_uret.py girdi
magaza_kasim.csv  : Windows Excel, cp1254, ';' ayraç, Türkçe başlıklar, 03.11.2026 tarih
web_formu.csv     : UTF-8 + BOM, ',' ayraç, İngilizce başlıklar, 2026-11-12 tarih
excel_listesi.txt : Excel "Unicode metin" dışa aktarımı, UTF-16 + sekme, 21/11/2026 tarih
Bilerek konan sorunlar: tekrar eden kişiler (büyük harfli e-posta, farklı yazılmış telefon),
tırnaksız virgül, eksik alanlı satır, geçersiz e-posta, olmayan tarih (31 Kasım). Kişiler uydurmadır.
"""
import sys
from pathlib import Path

MAGAZA = """Ad Soyad;E-posta;Telefon;Şehir;Kayıt Tarihi
Ayşe Yılmaz;ayse.yilmaz@ornek.com;0532 111 22 33;İstanbul;03.11.2026
Mehmet Öztürk;mehmet.ozturk@ornek.com;0533 222 33 44;Ankara;05.11.2026
Gülşen Çelik;gulsen@ornek.com;0544 333 44 55;İzmir;07.11.2026
İsmail Şahin;ismail.sahin@ornek.com;0505 444 55 66;Bursa;31.11.2026
Zeynep Ağaoğlu;;0542 555 66 77;Eskişehir;10.11.2026
Ayşe Yılmaz;ayse.yilmaz@ornek.com;0532 111 22 33;İstanbul;03.11.2026
"""
WEB = """name,email,phone,city,created_at
Ayşe Yılmaz,AYSE.YILMAZ@ornek.com ,+90 532 111 22 33,İstanbul,2026-11-12
Can Yıldız,can.yildiz@ornek.com,+905051234567,Antalya,2026-11-14
Elif Kaya,elif.kaya@ornek.com,05301112233,Kadıköy, İstanbul,2026-11-15
Burak Demir,burak(at)ornek.com,05321239876,İzmir,2026-11-16
"Deniz Aydın, Dr.",deniz.aydin@ornek.com,0536 777 88 99,Trabzon,2026-11-18
Mehmet Öztürk,mehmet.ozturk@ornek.com,,Ankara,2026-11-20
"""
EXCEL = """Adı\tMail\tGSM\tİl\tTarih
Selin Koç\tselin.koc@ornek.com\t0532 987 65 43\tKonya\t21/11/2026
Zeynep Ağaoğlu\t\t(0542) 555 66 77\tEskişehir\t22/11/2026
Oğuz Aksoy\toguz.aksoy@ornek.com\t0555 111 00 99\tAdana\t23/11/2026
Hakan Er\thakan.er@ornek.com\t0532 444 12 12\tMersin
Gülşen Çelik\tGULSEN@ornek.com\t0544 333 44 55\tİzmir\t25/11/2026
"""


def uret(klasor):
    k = Path(klasor)
    k.mkdir(parents=True, exist_ok=True)
    crlf = lambda s: s.replace("\n", "\r\n")          # Windows satır sonu
    (k / "magaza_kasim.csv").write_bytes(crlf(MAGAZA).encode("cp1254"))
    (k / "web_formu.csv").write_bytes(WEB.encode("utf-8-sig"))
    (k / "excel_listesi.txt").write_bytes(crlf(EXCEL).encode("utf-16"))   # BOM + UTF-16 LE
    return sorted(p.name for p in k.iterdir())


if __name__ == "__main__":
    print("\n".join(uret(sys.argv[1] if len(sys.argv) > 1 else "girdi")))
