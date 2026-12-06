"""Tekrarlanabilirlik testi: tespit yontemleri gurultulu veride ve farkli
rastgele baslangiclarla tekrar tekrar calistirilir; sonuclarin ortalamasi ve
sapmasi raporlanir.

Calistirma (proje klasorunden): python tespit/tekrarlanabilirlik.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

PROJE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJE / "denemeler"))  # depo.py dosyasini Python'a gosterir
from depo import VANA_PERIYODU, SuDeposu, plc_kurali  # noqa: E402
from kural_tespit import supheli_mi  # noqa: E402

TEKRAR = 10                      # her gurultu seviyesinde kac kez tekrarlanacak
GURULTU_SEVIYELERI = [0, 1, 2]   # sensor olcumundeki gurultunun standart sapmasi (%)
CIKTI = PROJE / "veri" / "tekrarlanabilirlik_sonuclari.csv"


def senaryo(rng, adim_sayisi, saldiri_adimi, gurultu):
    """Bir senaryo calistirir. Gercek seviye fiziksel olarak hesaplanir; sensorun
    olctugu seviyeye ise gurultu eklenir (tespit yontemleri olculen degeri gorur)."""
    depo = SuDeposu()
    depo.seviye = float(rng.integers(30, 80))   # rastgele baslangic seviyesi
    evre = int(rng.integers(0, VANA_PERIYODU))  # vananin rastgele zamanlamasi
    satirlar = []
    for t in range(adim_sayisi):
        if (t + evre) % VANA_PERIYODU == 0:
            depo.vana = not depo.vana
        saldiri = saldiri_adimi is not None and t >= saldiri_adimi
        if saldiri:
            depo.pompa = True
        else:
            plc_kurali(depo)
        depo.adim()
        olculen = float(np.clip(depo.seviye + rng.normal(0, gurultu), 0, 100))
        satirlar.append({"adim": t, "seviye": olculen, "pompa": int(depo.pompa),
                         "vana": int(depo.vana), "etiket": int(saldiri)})
    return pd.DataFrame(satirlar)


def bir_deneme(tohum, gurultu):
    """Bir tekrar: veri uret, modeli egit, uc yontemi olc."""
    rng = np.random.default_rng(tohum)

    # Egitim: yalnizca normal calisma (20 farkli baslangic seviyesi ve vana zamanlamasi)
    egitim = pd.concat([senaryo(rng, 300, None, gurultu) for _ in range(20)])
    model = make_pipeline(StandardScaler(),
                          LocalOutlierFactor(n_neighbors=20, novelty=True))
    model.fit(egitim[["seviye", "pompa", "vana"]])

    # Test: 2 normal + 6 saldiri senaryosu, saldiri baslangici rastgele
    testler = [(senaryo(rng, 300, None, gurultu), None) for _ in range(2)]
    for _ in range(6):
        bas = int(rng.integers(20, 120))
        testler.append((senaryo(rng, 200, bas, gurultu), bas))

    sonuc = {}
    for yontem in ["Kural", "Model (LOF)", "Birleşik"]:
        tum_etiket, tum_tahmin, gecikmeler, yakalanan = [], [], [], 0
        for veri, bas in testler:
            kural = veri.apply(lambda s: supheli_mi(
                {"seviye": s["seviye"], "pompa": str(int(s["pompa"]))}) is not None, axis=1)
            mod = pd.Series(model.predict(veri[["seviye", "pompa", "vana"]]) == -1,
                            index=veri.index)
            tahmin = {"Kural": kural, "Model (LOF)": mod, "Birleşik": kural | mod}[yontem]
            tum_etiket.extend(veri["etiket"])
            tum_tahmin.extend(tahmin.astype(int))
            if bas is not None:
                sonra = veri[(veri["adim"] >= bas) & tahmin]
                if not sonra.empty:
                    yakalanan += 1
                    gecikmeler.append(int(sonra["adim"].iloc[0]) - bas)
        etiket, tahmin = np.array(tum_etiket), np.array(tum_tahmin)
        normal = etiket == 0
        sonuc[yontem] = {
            "f1": f1_score(etiket, tahmin),
            "yanlis_alarm": tahmin[normal].mean(),
            "yakalama": yakalanan / 6,
            "gecikme": np.mean(gecikmeler) if gecikmeler else np.nan,
        }
    return sonuc


def main():
    kayitlar = []
    for gurultu in GURULTU_SEVIYELERI:
        for tohum in range(TEKRAR):
            for yontem, d in bir_deneme(tohum, gurultu).items():
                kayitlar.append({"gurultu": gurultu, "tohum": tohum, "yontem": yontem, **d})
    veri = pd.DataFrame(kayitlar)
    CIKTI.parent.mkdir(exist_ok=True)
    veri.to_csv(CIKTI, index=False)

    print(f"Her satir {TEKRAR} tekrarin ortalamasi ± standart sapmasidir.\n")
    for gurultu in GURULTU_SEVIYELERI:
        print(f"=== Sensor gurultusu: ±%{gurultu} ===")
        print(f"{'Yontem':<13} {'F1':>13} {'Yanlis alarm':>15} {'Yakalama':>14} {'Gecikme (adim)':>16}")
        alt = veri[veri["gurultu"] == gurultu]
        for yontem in ["Kural", "Model (LOF)", "Birleşik"]:
            y = alt[alt["yontem"] == yontem]
            print(f"{yontem:<13} "
                  f"{y['f1'].mean():>6.3f} ± {y['f1'].std():.3f} "
                  f"{100 * y['yanlis_alarm'].mean():>7.1f}% ± {100 * y['yanlis_alarm'].std():.1f} "
                  f"{100 * y['yakalama'].mean():>6.0f}% ± {100 * y['yakalama'].std():.0f} "
                  f"{y['gecikme'].mean():>8.1f} ± {y['gecikme'].std():.1f}")
        print()
    print(f"Tum sonuclar kaydedildi: {CIKTI}")


if __name__ == "__main__":
    main()
