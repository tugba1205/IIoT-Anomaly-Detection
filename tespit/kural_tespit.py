"""Kural tabanli tespit: sensor verisini okur, supheli adimlari isaretler ve sonucu olcer.

Calistirma (proje klasorunden): python tespit/kural_tespit.py
"""
import csv
from pathlib import Path

VERI = Path(__file__).resolve().parent.parent / "veri" / "sensor_verisi.csv"

UST_SINIR = 80   # PLC pompayi bu seviyede kapatmali
ALARM_UST = 95


def supheli_mi(satir):
    """Bir adim supheliyse nedenini, degilse None dondurur."""
    seviye = float(satir["seviye"])
    pompa = satir["pompa"] == "1"
    if seviye > ALARM_UST:
        return "tasma_alarmi"
    if seviye > UST_SINIR and pompa:
        return "pompa_sinir_ustunde_acik"
    return None


def main():
    with open(VERI, encoding="utf-8") as dosya:
        satirlar = list(csv.DictReader(dosya))

    dp = yp = yn = dn = 0  # dogru/yanlis pozitif, yanlis/dogru negatif
    senaryolar = {}
    for satir in satirlar:
        neden = supheli_mi(satir)
        tespit = neden is not None
        saldiri = satir["etiket"] == "1"
        if tespit and saldiri:
            dp += 1
        elif tespit and not saldiri:
            yp += 1
        elif not tespit and saldiri:
            yn += 1
        else:
            dn += 1

        bilgi = senaryolar.setdefault(satir["senaryo"], {"baslangic": None, "tespit": None, "alarm": None})
        adim = int(satir["adim"])
        if saldiri and bilgi["baslangic"] is None:
            bilgi["baslangic"] = adim
        if tespit and bilgi["tespit"] is None:
            bilgi["tespit"] = (adim, neden)
        if satir["alarm"] == "1" and bilgi["alarm"] is None:
            bilgi["alarm"] = adim

    print("Senaryo    Saldiri basi  Klasik alarm  Kural tespiti  Gecikme  Neden")
    for ad, bilgi in senaryolar.items():
        bas = bilgi["baslangic"]
        alarm = bilgi["alarm"] if bilgi["alarm"] is not None else "-"
        if bilgi["tespit"] is None:
            print(f"{ad:<10} {str(bas or '-'):<13} {str(alarm):<13} {'-':<14} {'-':<8} -")
            continue
        adim, neden = bilgi["tespit"]
        gecikme = adim - bas if bas is not None else "-"
        print(f"{ad:<10} {str(bas):<13} {str(alarm):<13} {adim:<14} {str(gecikme):<8} {neden}")

    print()
    print(f"Dogru tespit edilen saldiri adimi : {dp}")
    print(f"Yanlis alarm (normalde alarm)     : {yp}")
    print(f"Kacirilan saldiri adimi           : {yn}")
    print(f"Dogru 'normal' denen adim         : {dn}")
    print(f"Yanlis alarm orani                : %{100 * yp / (yp + dn):.1f}")


if __name__ == "__main__":
    main()