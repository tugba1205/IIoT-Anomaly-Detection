"""Ag gecidini denemek icin test senaryosu: bir HMI normal okuma yapar, belirli bir
sure sonra baska bir adresten saldiri baslar. En sonda yalitim kontrol edilir.

Sadece bu bilgisayarin icinde (127.0.0.x) calisir.
Calistirma: python tespit/test_senaryo.py yazma   (veya: tarama, dos)
"""
import socket
import struct
import sys
import threading
import time

GECIT = ("127.0.0.1", 5020)
HMI_ADRESI = "127.0.0.1"
SALDIRGAN_ADRESI = "127.0.0.2"   # ayni bilgisayarda farkli bir kaynak adresi
SURE = 20                        # senaryonun suresi (sn)
SALDIRI_BASLANGICI = 5           # saldirinin baslayacagi saniye


class ModbusIstemci:
    """Modbus TCP istemcisi. Cerceveleri elle olusturur, boylece ne gonderildigi gorulur."""

    def __init__(self, kaynak_adresi):
        try:
            self.soket = socket.create_connection(GECIT, source_address=(kaynak_adresi, 0), timeout=3)
        except ConnectionRefusedError:
            raise SystemExit("Ağ geçidine bağlanılamadı. ag_gecidi.py çalışıyor mu?")
        except OSError as hata:
            raise SystemExit(f"{kaynak_adresi} adresinden bağlanılamadı: {hata}")
        self.islem_no = 0

    def _istek(self, pdu):
        self.islem_no = (self.islem_no + 1) % 65536
        # MBAP basligi: islem no, protokol (0), uzunluk, cihaz no (1)
        cerceve = struct.pack(">HHHB", self.islem_no, 0, len(pdu) + 1, 1) + pdu
        self.soket.sendall(cerceve)
        baslik = self._oku(7)
        uzunluk = struct.unpack(">HHHB", baslik)[2]
        return self._oku(uzunluk - 1)

    def _oku(self, n):
        veri = b""
        while len(veri) < n:
            parca = self.soket.recv(n - len(veri))
            if not parca:
                raise ConnectionError("baglanti kapandi")
            veri += parca
        return veri

    def oku(self, adres, adet=1):
        cevap = self._istek(struct.pack(">BHH", 3, adres, adet))
        if cevap[0] & 0x80:
            return None  # PLC hata dondurdu (ornegin olmayan adres)
        return list(struct.unpack(f">{adet}H", cevap[2:2 + 2 * adet]))

    def yaz(self, adres, deger):
        cevap = self._istek(struct.pack(">BHH", 6, adres, deger))
        return not cevap[0] & 0x80

    def kapat(self):
        self.soket.close()


def hmi(dur):
    """Operator ekrani: her saniye seviye, pompa ve vana kayitlarini okur."""
    istemci = ModbusIstemci(HMI_ADRESI)
    istemci.yaz(0, 50)  # baslangic seviyesi (HMI yetkili yazici)
    while not dur.is_set():
        istemci.oku(0, 3)
        time.sleep(1)
    istemci.kapat()


def saldiri(tur):
    istemci = ModbusIstemci(SALDIRGAN_ADRESI)
    if tur == "yazma":
        for _ in range(8):
            istemci.yaz(1, 1)               # pompayi zorla ac
            seviye = istemci.oku(0)
            print(f"  [saldırgan] pompa=1 yazıldı, okunan seviye: {seviye}")
            time.sleep(1)
    elif tur == "tarama":
        for adres in range(0, 30):
            istemci.oku(adres)
            time.sleep(0.1)
        print("  [saldırgan] 0-29 arası adresler tarandı")
        istemci.yaz(1, 1)
    elif tur == "dos":
        for _ in range(300):
            istemci.oku(0)
        print("  [saldırgan] 300 istek gönderildi")
    istemci.kapat()


def main():
    tur = sys.argv[1] if len(sys.argv) > 1 else "yazma"
    if tur not in ("yazma", "tarama", "dos"):
        raise SystemExit("Kullanım: python tespit/test_senaryo.py yazma|tarama|dos")
    dur = threading.Event()
    hmi_is = threading.Thread(target=hmi, args=(dur,))
    hmi_is.start()
    print(f"HMI çalışıyor ({HMI_ADRESI}). {SALDIRI_BASLANGICI} sn sonra '{tur}' saldırısı başlayacak...")
    time.sleep(SALDIRI_BASLANGICI)
    print(f"Saldırı başladı ({SALDIRGAN_ADRESI})")
    saldiri(tur)
    time.sleep(max(0, SURE - SALDIRI_BASLANGICI - 8))
    dur.set()
    hmi_is.join()

    # Yalitim kontrolu: gercek PLC'deki pompa kaydi saldirgandan etkilendi mi?
    kontrol = ModbusIstemci(HMI_ADRESI)
    pompa = kontrol.oku(1)[0]
    kontrol.kapat()
    print()
    print(f"Gerçek PLC'de pompa kaydı: {pompa}")
    if tur == "dos":
        print("DoS senaryosunda yazma yapılmadı.")
    elif pompa == 0:
        print("YALITIM SAĞLAM: saldırganın yazma komutu gerçek PLC'ye ulaşmadı.")
    else:
        print("DİKKAT: saldırganın yazma komutu gerçek PLC'ye ulaştı!")


if __name__ == "__main__":
    main()
