"""Makine ogrenmesiyle anomali tespiti (Local Outlier Factor).

Model yalnizca normal veriyle egitilir, sonra normalden sapan adimlari isaretler.
Calistirma (proje klasorunden): python tespit/ml_tespit.py
"""
import csv
from pathlib import Path

from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

VERI = Path(__file__).resolve().parent.parent / "veri" / "sensor_verisi.csv"
OZELLIKLER = ["seviye", "pompa", "vana"]  # modelin baktigi sutunlar
EGITIM_ADIMI = 700  # normal senaryonun ilk 700 adimi egitim icin kullanilir


def ozellik_vektoru(satir):
    return [float(satir[ad]) for ad in OZELLIKLER]


def main():
    with open(VERI, encoding="utf-8") as dosya:
        satirlar = list(csv.DictReader(dosya))

    # 1) Veriyi ikiye ayir: egitim (sadece normal) ve test (geri kalan her sey)
    egitim, test = [], []
    for satir in satirlar:
        if satir["senaryo"] == "normal" and int(satir["adim"]) < EGITIM_ADIMI:
            egitim.append(satir)
        else:
            test.append(satir)

    # 2) Modeli normal davranisla egit
    model = make_pipeline(
        StandardScaler(),  # sutunlari ayni olcege getirir
        LocalOutlierFactor(n_neighbors=20, novelty=True),
    )
    model.fit([ozellik_vektoru(s) for s in egitim])

    # 3) Test verisinde tahmin yap: -1 = anomali, 1 = normal
    tahminler = model.predict([ozellik_vektoru(s) for s in test])

    # 4) Tahminleri etiketlerle karsilastir
    dp = yp = yn = dn = 0
    senaryolar = {}
    for satir, tahmin in zip(test, tahminler):
        tespit = tahmin == -1
        saldiri = satir["etiket"] == "1"
        if tespit and saldiri:
            dp += 1
        elif tespit and not saldiri:
            yp += 1
        elif not tespit and saldiri:
            yn += 1
        else:
            dn += 1

        bilgi = senaryolar.setdefault(satir["senaryo"], {"baslangic": None, "tespit": None})
        adim = int(satir["adim"])
        if saldiri and bilgi["baslangic"] is None:
            bilgi["baslangic"] = adim
        if tespit and bilgi["tespit"] is None:
            bilgi["tespit"] = adim

    print(f"Egitim: {len(egitim)} normal adim, Test: {len(test)} adim")
    print()
    print("Senaryo    Saldiri basi  ML tespiti  Gecikme")
    for ad, bilgi in senaryolar.items():
        bas = bilgi["baslangic"]
        ilk = bilgi["tespit"]
        gecikme = ilk - bas if (bas is not None and ilk is not None) else "-"
        print(f"{ad:<10} {str(bas if bas is not None else '-'):<13} "
              f"{str(ilk if ilk is not None else '-'):<11} {gecikme}")

    print()
    print(f"Dogru tespit edilen saldiri adimi : {dp}")
    print(f"Yanlis alarm (normalde alarm)     : {yp}")
    print(f"Kacirilan saldiri adimi           : {yn}")
    print(f"Dogru 'normal' denen adim         : {dn}")
    print(f"Yanlis alarm orani                : %{100 * yp / (yp + dn):.1f}")


if __name__ == "__main__":
    main()