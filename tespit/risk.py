"""Risk puanlama: kural ve model sonuclarini birlestirir, risk seviyesi verir ve olay kaydi uretir.

Risk = Olasilik x Etki
Calistirma (proje klasorunden): python tespit/risk.py
"""
import csv
import json
from pathlib import Path

from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from kural_tespit import supheli_mi
from ml_tespit import EGITIM_ADIMI, ozellik_vektoru

PROJE = Path(__file__).resolve().parent.parent
VERI = PROJE / "veri" / "sensor_verisi.csv"
OLAYLAR = PROJE / "veri" / "olaylar.jsonl"


def olasilik_puani(kural_neden, model_anomali):
    """Saldiri olma ihtimali: iki yontem de yakaladiysa en yuksek."""
    if kural_neden and model_anomali:
        return 3
    if kural_neden:
        return 2  # bilinen bir kural ihlal edildi
    if model_anomali:
        return 1  # normalden sapma var ama nedeni belirsiz
    return 0


def etki_puani(seviye):
    """Olasi zarar: depo tasmaya ne kadar yakin?"""
    if seviye > 95:
        return 3
    if seviye > 80:
        return 2
    return 1


def risk_seviyesi(puan):
    if puan >= 6:
        return "yuksek"
    if puan >= 3:
        return "orta"
    if puan >= 1:
        return "dusuk"
    return "yok"


SIRA = {"yok": 0, "dusuk": 1, "orta": 2, "yuksek": 3}


def main():
    with open(VERI, encoding="utf-8") as dosya:
        satirlar = list(csv.DictReader(dosya))

    egitim = [s for s in satirlar
              if s["senaryo"] == "normal" and int(s["adim"]) < EGITIM_ADIMI]
    test = [s for s in satirlar if s not in egitim]

    model = make_pipeline(StandardScaler(),
                          LocalOutlierFactor(n_neighbors=20, novelty=True))
    model.fit([ozellik_vektoru(s) for s in egitim])
    tahminler = model.predict([ozellik_vektoru(s) for s in test])

    olaylar = []
    son_seviye = {}  # her senaryoda en son bildirilen risk seviyesi
    for satir, tahmin in zip(test, tahminler):
        kural_neden = supheli_mi(satir)
        model_anomali = tahmin == -1
        seviye = float(satir["seviye"])

        olasilik = olasilik_puani(kural_neden, model_anomali)
        etki = etki_puani(seviye)
        puan = olasilik * etki
        risk = risk_seviyesi(puan)

        # Sadece risk yukseldiginde yeni olay uret (her adimda tekrar etme)
        senaryo = satir["senaryo"]
        if SIRA[risk] <= SIRA[son_seviye.get(senaryo, "yok")]:
            continue
        son_seviye[senaryo] = risk

        olaylar.append({
            "senaryo": senaryo,
            "adim": int(satir["adim"]),
            "kaynak": "bilinmiyor",  # ag izleme eklenince doldurulacak
            "hedef": "plc",
            "saldiri_turu": kural_neden or "bilinmeyen_anomali",
            "risk_puani": puan,
            "risk_seviyesi": risk,
            "aciklama": f"seviye %{seviye:.0f}, pompa "
                        f"{'acik' if satir['pompa'] == '1' else 'kapali'}, "
                        f"kural={'evet' if kural_neden else 'hayir'}, "
                        f"model={'evet' if model_anomali else 'hayir'}",
        })

    with open(OLAYLAR, "w", encoding="utf-8") as dosya:
        for olay in olaylar:
            dosya.write(json.dumps(olay, ensure_ascii=False) + "\n")

    print("Senaryo    Adim  Puan  Risk    Aciklama")
    for olay in olaylar:
        print(f"{olay['senaryo']:<10} {olay['adim']:<5} {olay['risk_puani']:<5} "
              f"{olay['risk_seviyesi']:<7} {olay['aciklama']}")
    print()
    print(f"{len(olaylar)} olay yazildi: {OLAYLAR}")


if __name__ == "__main__":
    main()