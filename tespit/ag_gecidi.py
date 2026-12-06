"""Modbus TCP ag gecidi: PLC'nin onunde durur, gelen her istegi gorur ve kaydeder,
supheli davranisi tespit eder ve yuksek riskli kaynaklari sahte PLC'ye yonlendirir.

Istemciler (HMI, saldirgan) dogrudan PLC'ye degil, bu gecide baglanir.
Calistirma (proje klasorunden): python tespit/ag_gecidi.py
"""
import asyncio
import json
import struct
import time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

from risk import risk_seviyesi

# ============================================================================
# Ayarlar (gercek ortam kurulunca adresler buradan degistirilir)
# ============================================================================
GECIT = ("127.0.0.1", 5020)        # istemcilerin baglandigi adres
GERCEK_PLC = ("127.0.0.1", 5021)   # gercek PLC
SAHTE_PLC = ("127.0.0.1", 5022)    # aldatma ortamindaki sahte PLC

YETKILI_YAZICILAR = {"127.0.0.1"}  # PLC'ye yazmasina izin verilen adresler (HMI)
KAYIT_HARITASI = {0: "seviye", 1: "pompa", 2: "vana"}  # PLC'de kullanilan kayitlar
DOS_ESIGI = 20                     # bir kaynaktan saniyede bu kadar istek gelirse DoS sayilir
TARAMA_ESIGI = 5                   # haritada olmayan bu kadar adres sorulursa tarama sayilir
OLAY_ARALIGI = 10                  # ayni kaynak ve kural icin olaylar arasindaki en kisa sure (sn)

VERI = Path(__file__).resolve().parent.parent / "veri"
TRAFIK_DOSYASI = VERI / "ag_trafigi.jsonl"
OLAY_DOSYASI = VERI / "ag_olaylari.jsonl"
ALDATMA_DOSYASI = VERI / "aldatma_kayitlari.jsonl"

FONKSIYON_ADI = {1: "Read Coils", 2: "Read Discrete Inputs", 3: "Read Holding Registers",
                 4: "Read Input Registers", 5: "Write Single Coil", 6: "Write Single Register",
                 15: "Write Multiple Coils", 16: "Write Multiple Registers"}
YAZMA_KODLARI = {5, 6, 15, 16}

# ============================================================================
# Durum
# ============================================================================
istek_zamanlari = defaultdict(deque)   # kaynak -> son 1 saniyedeki istek zamanlari
bilinmeyen_adresler = defaultdict(set)  # kaynak -> haritada olmayan sorulan adresler
son_olay = {}                           # (kaynak, kural) -> son olay zamani
yonlendirilenler = set()                # sahte PLC'ye yonlendirilen kaynaklar
hazirlanan = set()                      # sahte PLC'si gercek degerlerle doldurulan kaynaklar


def simdi():
    return datetime.now().strftime("%H:%M:%S")


def dosyaya_ekle(dosya, kayit):
    VERI.mkdir(exist_ok=True)
    kayit = {**kayit, "ts": round(time.time(), 3)}  # panelin zamana gore siralamasi icin
    with open(dosya, "a", encoding="utf-8") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


# ============================================================================
# Modbus cercevesi
# ============================================================================
async def cerceve_oku(okuyucu):
    """Bir Modbus TCP cercevesi okur: 7 baytlik MBAP basligi + PDU."""
    baslik = await okuyucu.readexactly(7)
    _, _, uzunluk, _ = struct.unpack(">HHHB", baslik)
    govde = await okuyucu.readexactly(uzunluk - 1)
    return baslik + govde


def cerceve_coz(cerceve):
    """Istegin fonksiyon kodunu, adresini ve degerini/adedini cikarir."""
    fk = cerceve[7]
    adres = deger = None
    if len(cerceve) >= 12:
        adres, deger = struct.unpack(">HH", cerceve[8:12])
    return fk, adres, deger


def ayrinti_yaz(fk, adres, deger):
    kayit_adi = KAYIT_HARITASI.get(adres, "haritada yok")
    if fk in (5, 6):
        return f"kayıt {adres} ({kayit_adi}) = {deger}"
    if adres is not None:
        return f"kayıt {adres} ({kayit_adi}), {deger} adet"
    return ""


async def basit_istek(okuyucu, yazici, pdu):
    """Gecidin kendisinin gonderdigi tek bir Modbus istegi."""
    yazici.write(struct.pack(">HHHB", 1, 0, len(pdu) + 1, 1) + pdu)
    await yazici.drain()
    return (await cerceve_oku(okuyucu))[7:]


async def sahte_plc_hazirla():
    """Gercek PLC'deki guncel degerleri sahte PLC'ye kopyalar. Boylece saldirgan
    yonlendirildigi anda okudugu degerlerin degistigini fark etmez."""
    g_ok, g_yaz = await asyncio.open_connection(*GERCEK_PLC)
    s_ok, s_yaz = await asyncio.open_connection(*SAHTE_PLC)
    try:
        adet = len(KAYIT_HARITASI)
        cevap = await basit_istek(g_ok, g_yaz, struct.pack(">BHH", 3, 0, adet))
        degerler = struct.unpack(f">{adet}H", cevap[2:2 + 2 * adet])
        for adres, deger in enumerate(degerler):
            await basit_istek(s_ok, s_yaz, struct.pack(">BHH", 6, adres, deger))
        print(f"  >>> Sahte PLC gerçek değerlerle dolduruldu: {list(degerler)}")
    finally:
        g_yaz.close()
        s_yaz.close()


# ============================================================================
# Tespit
# ============================================================================
def olay_uret(kaynak, kural, puan, aciklama):
    """Risk puanini seviyeye cevirir, olayi kaydeder; yuksek riskte yonlendirir."""
    anahtar = (kaynak, kural)
    if time.time() - son_olay.get(anahtar, 0) < OLAY_ARALIGI:
        return
    son_olay[anahtar] = time.time()
    seviye = risk_seviyesi(puan)
    hedef = f"{SAHTE_PLC[0]}:{SAHTE_PLC[1]}" if kaynak in yonlendirilenler else "plc"
    olay = {"zaman": simdi(), "kaynak": kaynak, "hedef": hedef, "saldiri_turu": kural,
            "risk_puani": puan, "risk_seviyesi": seviye, "aciklama": aciklama}
    dosyaya_ekle(OLAY_DOSYASI, olay)
    print(f"  !!! [{seviye.upper()}] {kural}: {aciklama} (kaynak {kaynak})")

    if seviye == "yuksek" and kaynak not in yonlendirilenler:
        yonlendirilenler.add(kaynak)
        dosyaya_ekle(ALDATMA_DOSYASI, {
            "zaman": simdi(), "kaynak": kaynak, "hedef": f"{SAHTE_PLC[0]}:{SAHTE_PLC[1]}",
            "komut": "Bağlantı yönlendirildi", "ayrinti": f"sebep: {kural}"})
        print(f"  >>> {kaynak} bundan sonra SAHTE PLC'ye yönlendiriliyor")
        dosyaya_ekle(OLAY_DOSYASI, {
            "zaman": simdi(), "kaynak": kaynak, "hedef": f"{SAHTE_PLC[0]}:{SAHTE_PLC[1]}",
            "saldiri_turu": "yonlendirme", "risk_puani": 9, "risk_seviyesi": "yuksek",
            "aciklama": f"{kaynak} bağlantısı sahte PLC'ye aktarıldı"})


def istegi_incele(kaynak, fk, adres, deger):
    """Ag duzeyindeki kurallar."""
    # 1) DoS: bir saniyede cok fazla istek
    zamanlar = istek_zamanlari[kaynak]
    t = time.time()
    zamanlar.append(t)
    while zamanlar and t - zamanlar[0] > 1:
        zamanlar.popleft()
    if len(zamanlar) > DOS_ESIGI:
        olay_uret(kaynak, "dos", 6, f"saniyede {len(zamanlar)} istek")

    # 2) Yetkisiz yazma: izin listesinde olmayan bir adresten PLC'ye yazma
    if fk in YAZMA_KODLARI and kaynak not in YETKILI_YAZICILAR:
        olay_uret(kaynak, "yetkisiz_yazma", 9,
                  f"{FONKSIYON_ADI.get(fk, fk)}: {ayrinti_yaz(fk, adres, deger)}")

    # 3) Tarama: haritada olmayan adreslerin ya da bilinmeyen fonksiyonlarin sorulmasi
    if fk not in FONKSIYON_ADI:
        olay_uret(kaynak, "tarama", 3, f"bilinmeyen fonksiyon kodu {fk}")
    elif adres is not None and adres not in KAYIT_HARITASI:
        bilinmeyen_adresler[kaynak].add(adres)
        sayi = len(bilinmeyen_adresler[kaynak])
        if sayi >= TARAMA_ESIGI:
            olay_uret(kaynak, "tarama", 3, f"haritada olmayan {sayi} farklı adres soruldu")


# ============================================================================
# Gecit
# ============================================================================
async def istemci_baglandi(okuyucu, yazici):
    kaynak = yazici.get_extra_info("peername")[0]
    print(f"[{simdi()}] Yeni bağlantı: {kaynak}")
    ust = {}  # hedef adres -> (okuyucu, yazici)
    try:
        while True:
            istek = await cerceve_oku(okuyucu)
            fk, adres, deger = cerceve_coz(istek)
            istegi_incele(kaynak, fk, adres, deger)

            if kaynak in yonlendirilenler and kaynak not in hazirlanan:
                hazirlanan.add(kaynak)
                await sahte_plc_hazirla()
            hedef = SAHTE_PLC if kaynak in yonlendirilenler else GERCEK_PLC
            hedef_adi = "SAHTE PLC" if hedef == SAHTE_PLC else "PLC"
            kayit = {"zaman": simdi(), "kaynak": kaynak, "hedef": hedef_adi,
                     "fonksiyon": FONKSIYON_ADI.get(fk, f"kod {fk}"), "adres": adres, "deger": deger}
            dosyaya_ekle(TRAFIK_DOSYASI, kayit)
            print(f"[{kayit['zaman']}] {kaynak:<10} -> {hedef_adi:<9} "
                  f"{kayit['fonksiyon']:<23} {ayrinti_yaz(fk, adres, deger)}")
            if hedef == SAHTE_PLC:
                dosyaya_ekle(ALDATMA_DOSYASI, {
                    "zaman": kayit["zaman"], "kaynak": kaynak,
                    "hedef": f"{SAHTE_PLC[0]}:{SAHTE_PLC[1]}",
                    "komut": kayit["fonksiyon"], "ayrinti": ayrinti_yaz(fk, adres, deger)})

            if hedef not in ust:
                ust[hedef] = await asyncio.open_connection(*hedef)
            ust_okuyucu, ust_yazici = ust[hedef]
            ust_yazici.write(istek)
            await ust_yazici.drain()
            cevap = await cerceve_oku(ust_okuyucu)
            yazici.write(cevap)
            await yazici.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    except OSError as hata:
        print(f"  Hedefe bağlanılamadı: {hata}. PLC sunucuları çalışıyor mu?")
    finally:
        for _, ust_yazici in ust.values():
            ust_yazici.close()
        yazici.close()


async def main():
    sunucu = await asyncio.start_server(istemci_baglandi, *GECIT)
    print(f"Ağ geçidi çalışıyor: {GECIT[0]}:{GECIT[1]}")
    print(f"  Gerçek PLC : {GERCEK_PLC[0]}:{GERCEK_PLC[1]}")
    print(f"  Sahte PLC  : {SAHTE_PLC[0]}:{SAHTE_PLC[1]}")
    print("Durdurmak için Ctrl+C\n")
    async with sunucu:
        await sunucu.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nAğ geçidi durduruldu.")