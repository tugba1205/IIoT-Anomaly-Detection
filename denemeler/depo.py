"""Su deposu simulasyonu. Calistirma: python depo.py  veya  python depo.py saldiri"""
import sys
import time

ALT_SINIR = 30      # seviye bunun altina inince pompa acilir
UST_SINIR = 80      # seviye buna ulasinca pompa kapanir
ALARM_UST = 95
ALARM_ALT = 10
DOLUM_HIZI = 2.0    # pompa acikken her adimda eklenen seviye
BOSALMA_HIZI = 1.0  # vana acikken her adimda azalan seviye
VANA_PERIYODU = 10  # vana kac adimda bir durum degistirir


class SuDeposu:
    def __init__(self):
        self.seviye = 50.0
        self.pompa = False
        self.vana = False

    def adim(self):
        if self.pompa:
            self.seviye += DOLUM_HIZI
        if self.vana:
            self.seviye -= BOSALMA_HIZI
        self.seviye = max(0.0, min(100.0, self.seviye))


def plc_kurali(depo):
    """PLC'nin normal kontrol mantigi."""
    if depo.seviye < ALT_SINIR:
        depo.pompa = True
    elif depo.seviye >= UST_SINIR:
        depo.pompa = False


def alarm_var_mi(seviye):
    return seviye > ALARM_UST or seviye < ALARM_ALT


def calistir(adim_sayisi=120, saldiri_adimi=None, bekleme=0.2, yazdir=True):
    depo = SuDeposu()
    gecmis = []
    for t in range(adim_sayisi):
        if t % VANA_PERIYODU == 0:
            depo.vana = not depo.vana
        saldiri = saldiri_adimi is not None and t >= saldiri_adimi
        if saldiri:
            depo.pompa = True   # saldirgan pompayi zorla acik tutuyor
        else:
            plc_kurali(depo)
        depo.adim()
        alarm = alarm_var_mi(depo.seviye)
        gecmis.append((t, depo.seviye, depo.pompa, depo.vana, alarm))
        if yazdir:
            print(f"t={t:3d} seviye=%{depo.seviye:5.1f} "
                  f"pompa={'ACIK ' if depo.pompa else 'KAPALI'} "
                  f"vana={'ACIK ' if depo.vana else 'KAPALI'}"
                  f"{'  <-- ALARM' if alarm else ''}")
            time.sleep(bekleme)
    return gecmis


if __name__ == "__main__":
    saldiri_modu = len(sys.argv) > 1 and sys.argv[1] == "saldiri"
    calistir(saldiri_adimi=60 if saldiri_modu else None)