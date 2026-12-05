"""Su deposu simulasyonundan etiketli sensor verisi uretir ve CSV dosyasina yazar.

Gecici veri kaynagidir. Tugba'nin ortami hazir olunca gercek veri oradan gelecek.
Calistirma (proje klasorunden): python tespit/veri_uret.py
"""
import csv
import sys
from pathlib import Path

PROJE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJE / "denemeler"))  # depo.py dosyasini Python'a gosterir
from depo import calistir  # noqa: E402

CIKTI = PROJE / "veri" / "sensor_verisi.csv"
SUTUNLAR = ["senaryo", "adim", "seviye", "pompa", "vana", "alarm", "etiket"]

# (senaryo adi, adim sayisi, saldirinin basladigi adim; None = saldiri yok)
SENARYOLAR = [
    ("normal", 1000, None),
    ("saldiri_1", 200, 20),
    ("saldiri_2", 200, 60),
    ("saldiri_3", 200, 100),
    ("saldiri_4", 200, 140),
]


def main():
    CIKTI.parent.mkdir(exist_ok=True)
    satir_sayisi = 0
    with open(CIKTI, "w", newline="", encoding="utf-8") as dosya:
        yazici = csv.writer(dosya)
        yazici.writerow(SUTUNLAR)
        for ad, adim_sayisi, saldiri_adimi in SENARYOLAR:
            gecmis = calistir(adim_sayisi, saldiri_adimi, bekleme=0, yazdir=False)
            for adim, seviye, pompa, vana, alarm in gecmis:
                saldiri_var = saldiri_adimi is not None and adim >= saldiri_adimi
                yazici.writerow([ad, adim, seviye, int(pompa), int(vana),
                                 int(alarm), int(saldiri_var)])
                satir_sayisi += 1
    print(f"{satir_sayisi} satir yazildi: {CIKTI}")


if __name__ == "__main__":
    main()