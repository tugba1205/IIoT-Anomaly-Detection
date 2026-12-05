"""ToN_IoT Modbus verisinin incelenmesi: model gercekten ogreniyor mu, yoksa ezberliyor mu?

Calistirma (proje klasorunden): python tespit/ton_modbus_analiz.py
"""
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

VERI = Path(__file__).resolve().parent.parent / "veri" / "ton_iot" / "Train_Test_IoT_Modbus.csv"
OZELLIKLER = [
    "FC1_Read_Input_Register",
    "FC2_Read_Discrete_Value",
    "FC3_Read_Holding_Register",
    "FC4_Read_Coil",
]


def dogruluk(X, y):
    """Veriyi %70 egitim, %30 test olarak boler; modelin test dogrulugunu dondurur."""
    X_egitim, X_test, y_egitim, y_test = train_test_split(
        X, y, test_size=0.3, random_state=42, stratify=y)
    model = RandomForestClassifier(n_estimators=100, random_state=42)
    model.fit(X_egitim, y_egitim)
    return model.score(X_test, y_test)


def main():
    veri = pd.read_csv(VERI)

    print("1) VERIYE GENEL BAKIS")
    print(f"Toplam satir: {len(veri)}")
    print(f"Birbirinden farkli satir: {len(veri[OZELLIKLER].drop_duplicates())}")
    print("Ture gore satir sayisi:")
    print(veri["type"].value_counts().to_string())
    print()

    print("2) SINIFLANDIRMA: normal mi, saldiri mi? (Random Forest)")
    a = dogruluk(veri[OZELLIKLER], veri["label"])
    print(f"A) Tekrarlar dahil, rastgele bolme : %{100 * a:.1f}")
    tekrarsiz = veri[OZELLIKLER + ["label"]].drop_duplicates()
    b = dogruluk(tekrarsiz[OZELLIKLER], tekrarsiz["label"])
    print(f"B) Tekrarlar silinerek bolme       : %{100 * b:.1f}")
    print(f"   (Hep cogunluk sinifini tahmin et: %{100 * tekrarsiz['label'].value_counts(normalize=True).max():.1f})")
    print()

    print("3) ANOMALI TESPITI: model sadece normali ogrenip saldirilari bulabiliyor mu? (LOF)")
    normal = veri[veri["type"] == "normal"]
    sinir = int(len(normal) * 0.7)
    egitim = normal.iloc[:sinir]
    test = pd.concat([normal.iloc[sinir:], veri[veri["type"] != "normal"]])
    model = make_pipeline(StandardScaler(),
                          LocalOutlierFactor(n_neighbors=20, novelty=True))
    model.fit(egitim[OZELLIKLER])
    test = test.assign(anomali=model.predict(test[OZELLIKLER]) == -1)
    oranlar = test.groupby("type")["anomali"].mean() * 100
    print("Anomali olarak isaretlenen satirlarin orani:")
    for tur, oran in oranlar.items():
        print(f"  {tur:<10} %{oran:.1f}")


if __name__ == "__main__":
    main()