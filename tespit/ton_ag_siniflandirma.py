"""ToN_IoT ag trafigi verisinde saldiri turu siniflandirma (Random Forest).

Tekrarlanan satirlar silinir ve IP/port bilgisi kullanilmaz; boylece model ezberleyemez.
Calistirma (proje klasorunden): python tespit/ton_ag_siniflandirma.py
"""
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split

VERI = Path(__file__).resolve().parent.parent / "veri" / "ton_iot" / "train_test_network.csv"

# Sayisal ozellikler: baglantinin suresi, kac bayt ve paket gonderildigi vb.
SAYISAL = [
    "duration", "src_bytes", "dst_bytes", "missed_bytes", "src_pkts", "src_ip_bytes",
    "dst_pkts", "dst_ip_bytes", "dns_qclass", "dns_qtype", "dns_rcode",
    "http_trans_depth", "http_request_body_len", "http_response_body_len",
    "http_status_code",
]
# Kategorik ozellikler: protokol, servis, baglanti durumu vb.
KATEGORIK = [
    "proto", "service", "conn_state", "dns_AA", "dns_RD", "dns_RA", "dns_rejected",
    "ssl_version", "ssl_cipher", "ssl_resumed", "ssl_established", "http_method",
    "http_version", "http_orig_mime_types", "http_resp_mime_types", "weird_notice",
]


def analiz_et(veri_yolu=VERI):
    """Modeli egitir ve test eder; sonuclari bir sozluk olarak dondurur.

    Hem bu dosyanin main() fonksiyonu hem de panel bu fonksiyonu kullanir.
    """
    veri = pd.read_csv(veri_yolu, low_memory=False)
    toplam = len(veri)

    # 1) Temizlik: sayisal sutunlardaki bos/gecersiz degerleri 0 yap
    for sutun in SAYISAL:
        veri[sutun] = pd.to_numeric(veri[sutun], errors="coerce").fillna(0)
    veri[KATEGORIK] = veri[KATEGORIK].astype(str)

    # 2) Tekrarlari sil (ezberlemeyi onlemek icin)
    veri = veri[SAYISAL + KATEGORIK + ["type"]].drop_duplicates()

    # 3) Kategorik sutunlari sayiya cevir (one-hot encoding)
    X = pd.concat([veri[SAYISAL], pd.get_dummies(veri[KATEGORIK])], axis=1)
    y = veri["type"]

    # 4) %70 egitim, %30 test
    X_egitim, X_test, y_egitim, y_test = train_test_split(
        X, y, test_size=0.3, random_state=42, stratify=y)

    # 5) Modeli egit ve test et
    model = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
    model.fit(X_egitim, y_egitim)
    tahmin = model.predict(X_test)

    return {
        "toplam": toplam,
        "tekrarsiz": len(veri),
        "dagilim": y.value_counts(),
        "dogruluk": accuracy_score(y_test, tahmin),
        "macro_f1": f1_score(y_test, tahmin, average="macro"),
        "rapor_metni": classification_report(y_test, tahmin, digits=3),
        "rapor": pd.DataFrame(classification_report(y_test, tahmin, output_dict=True)).T,
        "matris": pd.crosstab(y_test, tahmin, rownames=["gercek"], colnames=["tahmin"]),
        # 6) Model en cok hangi ozelliklere bakti?
        "onem": pd.Series(model.feature_importances_, index=X.columns).nlargest(10),
    }


def main():
    sonuc = analiz_et()
    print(f"Toplam satir: {sonuc['toplam']}")
    print(f"Tekrarlar silindikten sonra: {sonuc['tekrarsiz']}")
    print()
    print(f"Dogruluk (accuracy)     : %{100 * sonuc['dogruluk']:.1f}")
    print(f"Ortalama F1 (macro F1)  : %{100 * sonuc['macro_f1']:.1f}")
    print()
    print("Ture gore sonuclar:")
    print(sonuc["rapor_metni"])

    print("Karisiklik matrisi (satir = gercek tur, sutun = tahmin):")
    print(sonuc["matris"].to_string())

    print()
    print("En onemli 10 ozellik:")
    for ad, deger in sonuc["onem"].items():
        print(f"  {ad:<28} {deger:.3f}")


if __name__ == "__main__":
    main()