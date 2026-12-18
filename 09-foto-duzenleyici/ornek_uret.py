"""Deneme fotoğrafları üretir (gerçek fotoğrafların yerine; sadece standart kütüphane).

Her dosya geçerli, açılabilen küçük bir JPEG/PNG'dir. EXIF bloğu (çekim tarihi) elle yazılır:
telefon fotoğrafları 'II' (Intel), fotoğraf makinesininkiler 'MM' (Motorola) bayt sırasıyla.
    python3 ornek_uret.py ornek/
"""
import base64
import struct
import sys
import zlib
from pathlib import Path

# 16x16 tek renk JPEG (632 bayt). EXIF, FF D8'den hemen sonra araya eklenir.
_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABQODxIPDRQSEBIXFRQYHjIhHhwcHj0sLiQySUBMS0dARkVQWnNiUFVtVkVGZIhlbXd7gYKBTmCNl4x9"
    "lnN+gXz/2wBDARUXFx4aHjshITt8U0ZTfHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHz/wAARCAAQABAD"
    "ASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKB"
    "kaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZ"
    "mqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQF"
    "BgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5"
    "OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX"
    "2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwCSiiivPPRP/9k=")


def exif_blogu(cekim=None, kayit=None, sira="<", model="Ornek"):
    """APP1 'Exif' segmenti. cekim -> DateTimeOriginal (0x9003), kayit -> DateTime (0x0132).
    Tarihler 'YYYY:AA:GG SS:DD:ss' metni. sira '<' = II (Intel), '>' = MM (Motorola)."""
    def asc(s):
        return s.encode("ascii") + b"\0"
    ifd0 = [(0x0110, 2, asc(model))]                 # Model
    if kayit:
        ifd0.append((0x0132, 2, asc(kayit)))
    ifd0.append((0x8769, 4, None))                   # Exif alt listesinin ofseti
    alt = [(0x9003, 2, asc(cekim))] if cekim else []
    bas = 8
    alt_ofset = bas + 2 + 12 * len(ifd0) + 4
    veri_ofset = alt_ofset + 2 + 12 * len(alt) + 4
    ek = b""

    def girdi(etiket, tip, deger):
        nonlocal ek
        if tip == 4:
            return struct.pack(sira + "HHII", etiket, 4, 1, alt_ofset)
        o = veri_ofset + len(ek)
        ek += deger
        return struct.pack(sira + "HHII", etiket, tip, len(deger), o)
    g0 = b"".join(girdi(*e) for e in ifd0)
    g1 = b"".join(girdi(*e) for e in alt)
    tiff = (b"II" if sira == "<" else b"MM") + struct.pack(sira + "HI", 42, bas)
    tiff += struct.pack(sira + "H", len(ifd0)) + g0 + b"\0\0\0\0"
    tiff += struct.pack(sira + "H", len(alt)) + g1 + b"\0\0\0\0" + ek
    govde = b"Exif\0\0" + tiff
    return b"\xff\xe1" + struct.pack(">H", len(govde) + 2) + govde


def jpeg(cekim=None, kayit=None, sira="<", model="Ornek"):
    if cekim is None and kayit is None:
        return _JPEG + model.encode()                # EXIF'siz (WhatsApp EXIF'i siler); sondaki ek içeriği ayırır
    return _JPEG[:2] + exif_blogu(cekim, kayit, sira, model) + _JPEG[2:]


def png(renk=(40, 90, 200)):
    def blok(tur, veri):
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri))
    return (b"\x89PNG\r\n\x1a\n" + blok(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + blok(b"IDAT", zlib.compress(b"\0" + bytes(renk))) + blok(b"IEND", b""))


ORNEK = {
    "telefon/IMG_0001.jpg": dict(cekim="2024:08:15 14:03:22", model="Telefon"),
    "telefon/IMG_0002.jpg": dict(cekim="2024:08:15 18:40:05", model="Telefon"),
    "telefon/IMG_0003.jpg": dict(cekim="2024:12:31 23:58:41", model="Telefon"),
    "makine/DSC_0412.JPG": dict(cekim="2024:08:16 09:12:30", sira=">", model="Makine"),
    "makine/DSC_0413.JPG": dict(cekim="2024:08:16 09:13:02", sira=">", model="Makine"),
    "zeynep/IMG_0001.jpg": dict(cekim="2024:08:17 10:05:00", model="Esimin telefonu"),
    "zeynep/IMG_0002 (1).jpg": dict(cekim="2024:08:15 18:40:05", model="Telefon"),   # telefon/IMG_0002 ile aynı
    "whatsapp/IMG-20240901-WA0003.jpg": dict(model="WhatsApp"),
}


def uret(klasor):
    klasor = Path(klasor)
    for ad, alan in ORNEK.items():
        (klasor / ad).parent.mkdir(parents=True, exist_ok=True)
        (klasor / ad).write_bytes(jpeg(**alan))
    (klasor / "ekran").mkdir(exist_ok=True)
    (klasor / "ekran/Screenshot_20241105-101500.png").write_bytes(png())
    return len(ORNEK) + 1


if __name__ == "__main__":
    print(f"{uret(sys.argv[1] if len(sys.argv) > 1 else 'ornek')} deneme dosyası yazıldı")
