"""B5 ödevinin çözümü: SSL sertifikasının bitmesine kaç gün kaldı? 14 günden az kaldıysa uyar.
python3 odev_sertifika.py www.python.org github.com
"""
import socket
import ssl
import sys
import time

UYARI_GUN = 14


def sertifika_gun(host, port=443, zaman_asimi=5):
    """Sertifikanın bitmesine kalan tam gün. Geçersiz/süresi dolmuş sertifikada ssl hatası yükselir."""
    baglam = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=zaman_asimi) as sok:
        with baglam.wrap_socket(sok, server_hostname=host) as s:
            bitis = ssl.cert_time_to_seconds(s.getpeercert()["notAfter"])
    return int((bitis - time.time()) // 86400)


if __name__ == "__main__":
    for host in sys.argv[1:]:
        try:
            gun = sertifika_gun(host)
            print(f"{'UYARI' if gun < UYARI_GUN else 'tamam'}  {host}: {gun} gün kaldı")
        except ssl.SSLCertVerificationError as e:
            print(f"HATA   {host}: {e.verify_message}")
        except OSError as e:
            print(f"HATA   {host}: {e}")
