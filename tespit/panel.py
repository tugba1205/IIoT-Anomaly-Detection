"""IIoT Guvenlik Paneli (Streamlit).

Sol menuden sayfalar arasinda gezilir. Su deposu simulasyonu arka planda
calismaya devam eder; kural, model ve risk puanlamasi her adimda uygulanir.
Yuksek riskte saldirganin baglantisi aldatma ortamina (sahte PLC) yonlendirilir.
Calistirma (proje klasorunden): streamlit run tespit/panel.py
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

PROJE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJE / "denemeler"))  # depo.py dosyasini Python'a gosterir

from depo import (  # noqa: E402
    ALARM_UST, UST_SINIR, VANA_PERIYODU, SuDeposu, alarm_var_mi, plc_kurali,
)
from kural_tespit import supheli_mi  # noqa: E402
from ml_tespit import ozellik_vektoru  # noqa: E402
from risk import SIRA, etki_puani, olasilik_puani, risk_seviyesi  # noqa: E402
from ton_ag_siniflandirma import VERI as TON_VERI, analiz_et  # noqa: E402
from ag_gecidi import (  # noqa: E402
    ALDATMA_DOSYASI, OLAY_DOSYASI, TRAFIK_DOSYASI, YETKILI_YAZICILAR,
)

# ============================================================================
# Ayarlar
# ============================================================================
GUNCELLEME_SURESI = 0.5  # saniye: simulasyon bu araliklarla bir adim ilerler
GRAFIK_PENCERESI = 120   # grafikte gosterilen son adim sayisi
SAKIN_ADIM = 10          # bu kadar adim risk gorulmezse olay "bitti" sayilir

# Simulasyondaki adresler (gercek ortam kurulunca oradaki adresler kullanilacak)
SALDIRGAN_IP = "10.10.0.66"
PLC_IP = "10.10.0.10"
SAHTE_PLC_IP = "10.10.0.99"

RENK = {"yok": "#16a34a", "dusuk": "#16a34a", "orta": "#d97706", "yuksek": "#dc2626"}
ALDATMA_RENK = "#7c3aed"
RISK_ADI = {"yok": "YOK", "dusuk": "DÜŞÜK", "orta": "ORTA", "yuksek": "YÜKSEK"}
RISK_ETIKET = {"dusuk": "Düşük", "orta": "Orta", "yuksek": "Yüksek"}
DURUM_ADI = {"yok": "GÜVENLİ", "dusuk": "İZLENİYOR", "orta": "UYARI",
             "yuksek": "SALDIRI ALTINDA"}
TUR_ADI = {"pompa_sinir_ustunde_acik": "Sınır üstünde açık pompa",
           "tasma_alarmi": "Taşma alarmı",
           "bilinmeyen_anomali": "Bilinmeyen anomali",
           "yonlendirme": "Aldatma ortamına yönlendirildi",
           "yetkisiz_yazma": "Yetkisiz yazma", "dos": "DoS", "tarama": "Tarama"}
GERCEK = "Gerçek ortam"
AKTIF_SURE = 30  # gercek ortamda son kac saniyedeki kayitlar "aktif" sayilir
# ToN_IoT siniflarinin Turkce adlari (grafiklerde kullanilir)
AG_TUR_ADI = {"normal": "Normal", "backdoor": "Arka kapı", "ddos": "DDoS", "dos": "DoS",
              "injection": "Enjeksiyon", "mitm": "MITM (araya girme)",
              "password": "Parola saldırısı", "ransomware": "Fidye yazılımı",
              "scanning": "Tarama", "xss": "XSS"}

st.set_page_config(page_title="IIoT Güvenlik Paneli", page_icon=":material/shield:",
                   layout="wide")

# ============================================================================
# Gorunum (CSS)
# ============================================================================
st.markdown("""
<style>
/* ---- Genel ---- */
.block-container {padding-top: 2.2rem; padding-bottom: 2rem; max-width: 1400px;}
footer {visibility: hidden;}
h1 {font-weight: 800 !important; letter-spacing: -0.02em;}

/* ---- Koyu kenar cubugu ---- */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0b1220 0%, #111a2e 55%, #16213a 100%);
    border-right: 1px solid #1e293b;
}
[data-testid="stSidebar"] p, [data-testid="stSidebar"] label,
[data-testid="stSidebar"] span, [data-testid="stSidebar"] small {color: #cbd5e1;}
[data-testid="stSidebar"] hr {border-color: rgba(148, 163, 184, 0.18);}
[data-testid="stSidebarContent"] {overflow-x: hidden;}

/* Menu baglantilari */
[data-testid="stSidebar"] a[data-testid^="stPageLink"] {
    border-radius: 10px; padding: 8px 12px; margin: 2px 0;
    transition: background 0.15s ease;
}
[data-testid="stSidebar"] a[data-testid^="stPageLink"]:hover {
    background: rgba(148, 163, 184, 0.12);
}
[data-testid="stSidebar"] a[data-testid^="stPageLink"] p,
[data-testid="stSidebar"] a[data-testid^="stPageLink"] span {
    color: #e2e8f0 !important; font-weight: 500;
}
[data-testid="stSidebar"] a[data-testid^="stPageLink"][aria-current="page"],
[data-testid="stSidebar"] a[data-testid^="stPageLink"][aria-current="true"] {
    background: linear-gradient(90deg, rgba(37, 99, 235, 0.35), rgba(37, 99, 235, 0.08));
    box-shadow: inset 3px 0 0 #3b82f6;
}

/* Dugmeler */
[data-testid="stSidebar"] .stButton button {
    background: rgba(255, 255, 255, 0.05); color: #f1f5f9;
    border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 10px;
    transition: all 0.15s ease;
}
[data-testid="stSidebar"] .stButton button:hover {
    background: rgba(255, 255, 255, 0.10); border-color: #3b82f6; color: #ffffff;
}
[data-testid="stSidebar"] .stButton button[kind="primary"] {
    background: linear-gradient(135deg, #ef4444, #b91c1c); border: none; color: #ffffff;
    box-shadow: 0 4px 14px rgba(220, 38, 38, 0.35);
}
[data-testid="stSidebar"] .stButton button p {color: inherit !important;}

/* Kenar cubugu parcalari */
.marka {display: flex; align-items: center; gap: 12px; padding: 4px 2px 14px 2px;}
.marka .logo {width: 42px; height: 42px; border-radius: 12px;
              background: linear-gradient(135deg, #3b82f6, #7c3aed);
              display: flex; align-items: center; justify-content: center;
              box-shadow: 0 6px 18px rgba(59, 130, 246, 0.35);}
.marka .ad {color: #f8fafc; font-weight: 800; font-size: 1.08rem; line-height: 1.1;}
.marka .alt {color: #94a3b8; font-size: 0.75rem; margin-top: 3px;}
.bolum {color: #64748b; font-size: 0.7rem; font-weight: 700; letter-spacing: 0.12em;
        margin: 14px 0 6px 4px;}
.durum-kart {background: rgba(255, 255, 255, 0.04); border: 1px solid rgba(148, 163, 184, 0.18);
             border-radius: 14px; padding: 14px; margin: 4px 0 12px 0;}
.durum-kart .ust {display: flex; align-items: center; gap: 8px; font-weight: 700;
                  font-size: 0.9rem;}
.durum-kart .isik {width: 10px; height: 10px; border-radius: 50%;
                   animation: nabiz 1.4s infinite;}
.durum-kart .izgara {display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px;
                     margin-top: 12px;}
.durum-kart .hucre {background: rgba(255, 255, 255, 0.04); border-radius: 8px;
                    padding: 6px 8px;}
.durum-kart .hucre .k {color: #64748b; font-size: 0.65rem; font-weight: 700;
                       letter-spacing: 0.06em;}
.durum-kart .hucre .d {color: #f1f5f9; font-size: 0.95rem; font-weight: 700;}
.alt-bilgi {color: #475569; font-size: 0.72rem; margin-top: 18px; text-align: center;}

/* ---- Ana alan ---- */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #ffffff; border-radius: 14px !important;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
}
.kart {background: #ffffff; border: 1px solid #e2e8f0; border-radius: 14px;
       padding: 16px 18px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06); height: 100%;
       border-top: 3px solid var(--vurgu, #e2e8f0);}
.kart .baslik {color: #64748b; font-size: 0.78rem; font-weight: 700;
               text-transform: uppercase; letter-spacing: 0.06em;}
.kart .deger {color: #0f172a; font-size: 1.85rem; font-weight: 800; margin-top: 4px;}
.kart .alt {color: #94a3b8; font-size: 0.8rem; margin-top: 2px;}
.bant {color: #ffffff; padding: 16px 22px; border-radius: 14px; font-size: 1.25rem;
       font-weight: 800; display: flex; align-items: center; gap: 12px;
       box-shadow: 0 6px 18px rgba(15, 23, 42, 0.14);}
.bant .ek {margin-left: auto; font-size: 0.85rem; font-weight: 600; opacity: 0.9;}
.nokta {width: 12px; height: 12px; border-radius: 50%; background: #ffffff;
        animation: nabiz 1.4s infinite;}
@keyframes nabiz {0% {opacity: 1;} 50% {opacity: 0.3;} 100% {opacity: 1;}}
.sayfa-alt {color: #64748b; margin-top: -10px; margin-bottom: 18px;}
</style>
""", unsafe_allow_html=True)


def kart(baslik, deger, alt="", renk=None):
    """Tek bir gosterge karti (HTML). Renk verilirse ust kenar ve deger o renkte olur."""
    vurgu = f' style="--vurgu:{renk}"' if renk else ""
    stil = f' style="color:{renk}"' if renk else ""
    alt_html = f'<div class="alt">{alt}</div>' if alt else ""
    return (f'<div class="kart"{vurgu}><div class="baslik">{baslik}</div>'
            f'<div class="deger"{stil}>{deger}</div>{alt_html}</div>')


def kart_satiri(kartlar):
    """Kartlari yan yana dizer."""
    for sutun, icerik in zip(st.columns(len(kartlar)), kartlar):
        sutun.markdown(icerik, unsafe_allow_html=True)


def sayfa_basligi(baslik, aciklama):
    st.title(baslik)
    st.markdown(f'<div class="sayfa-alt">{aciklama}</div>', unsafe_allow_html=True)


# ============================================================================
# Model: normal calismayla bir kez egitilir, sonra hafizada tutulur
# ============================================================================
def normal_veri_uret():
    """Modelin egitimi icin cesitli normal calisma ornekleri uretir.

    Tek bir baslangictan uretilen veri, deponun dongusunun yalnizca bir halini
    icerir; saldiri sonrasi sistem farkli bir evrede donmeye devam ettiginde model
    bunlari yanlislikla supheli bulur. Bu yuzden farkli baslangic seviyeleri ve
    vana evreleriyle calistiriyoruz. Ayni durum binlerce kez tekrarlanirsa model
    yeni gelen her noktayi "seyrek" sanar; bu yuzden tekrarlari siliyoruz.
    """
    ornekler = set()
    for baslangic in range(20, 101):
        for evre in range(VANA_PERIYODU * 2):
            depo = SuDeposu()
            depo.seviye = float(baslangic)
            for t in range(150):
                if (t + evre) % VANA_PERIYODU == 0:
                    depo.vana = not depo.vana
                plc_kurali(depo)
                depo.adim()
                ornekler.add((depo.seviye, int(depo.pompa), int(depo.vana)))
    return [{"seviye": s, "pompa": p, "vana": v} for s, p, v in sorted(ornekler)]


@st.cache_resource
def model_egit():
    egitim = normal_veri_uret()
    model = make_pipeline(StandardScaler(),
                          LocalOutlierFactor(n_neighbors=20, novelty=True))
    model.fit([ozellik_vektoru(s) for s in egitim])
    return model


@st.cache_data(show_spinner="ToN_IoT verisi okunuyor ve model eğitiliyor (ilk açılışta biraz sürer)...")
def ton_sonuclari():
    return analiz_et()


# ============================================================================
# Simulasyon durumu (sayfalar arasinda gezinirken korunur)
# ============================================================================
def sifirla():
    st.session_state.depo = SuDeposu()        # gercek su deposu
    st.session_state.sahte_depo = None        # aldatma ortamindaki sahte depo
    st.session_state.adim = 0
    st.session_state.saldiri = False
    st.session_state.yonlendirildi = False    # saldirgan aldatma ortaminda mi?
    st.session_state.yonlendirme_adimi = None
    st.session_state.gecmis = []
    st.session_state.olaylar = []
    st.session_state.aldatma_kayitlari = []   # saldirganin sahte PLC'ye gonderdikleri
    st.session_state.yonlendirme_sayisi = 0
    st.session_state.son_risk = "yok"
    st.session_state.sakin = 0


if "depo" not in st.session_state:
    sifirla()


def olay_ekle(adim, tur, puan, risk, aciklama, kaynak="bilinmiyor", hedef="plc"):
    st.session_state.olaylar.append({
        "zaman": datetime.now().strftime("%H:%M:%S"), "adim": adim,
        "kaynak": kaynak, "hedef": hedef, "saldiri_turu": tur,
        "risk_puani": puan, "risk_seviyesi": risk, "aciklama": aciklama,
    })


def aldatma_kaydi(adim, komut, ayrinti):
    st.session_state.aldatma_kayitlari.append({
        "zaman": datetime.now().strftime("%H:%M:%S"), "adim": adim,
        "kaynak": SALDIRGAN_IP, "hedef": SAHTE_PLC_IP,
        "komut": komut, "ayrinti": ayrinti,
    })


def saldirgani_yonlendir(adim):
    """Saldirganin baglantisini sahte PLC'ye aktarir. Sahte depo, gercek deponun
    o anki kopyasidir; saldirgan farki anlamaz."""
    durum = st.session_state
    gercek = durum.depo
    sahte = SuDeposu()
    sahte.seviye, sahte.pompa, sahte.vana = gercek.seviye, gercek.pompa, gercek.vana
    durum.sahte_depo = sahte
    durum.yonlendirildi = True
    durum.yonlendirme_adimi = adim
    durum.yonlendirme_sayisi += 1
    olay_ekle(adim, "yonlendirme", 9, "yuksek",
              f"{SALDIRGAN_IP} bağlantısı sahte PLC'ye ({SAHTE_PLC_IP}) aktarıldı",
              kaynak=SALDIRGAN_IP, hedef=SAHTE_PLC_IP)
    aldatma_kaydi(adim, "Bağlantı yönlendirildi",
                  f"{PLC_IP} yerine {SAHTE_PLC_IP} cevap veriyor")


def aldatma_adimi(adim):
    """Saldirgan sahte PLC'ye komut gondermeye devam eder; her sey kaydedilir."""
    sahte = st.session_state.sahte_depo
    if adim % VANA_PERIYODU == 0:
        sahte.vana = not sahte.vana
    sahte.pompa = True  # saldirgan pompayi acik tutmaya calisiyor
    sahte.adim()
    sira = (adim - st.session_state.yonlendirme_adimi) % 4
    if sira == 1:
        aldatma_kaydi(adim, "Write Single Register", "kayıt 1 (pompa) = 1 → AÇIK")
    elif sira == 3:
        aldatma_kaydi(adim, "Read Holding Registers",
                      f"kayıt 0 (seviye) → %{sahte.seviye:.0f} (sahte değer)")


def bir_adim_ilerle():
    """Simulasyonu bir adim calistirir; tespit, risk ve aldatma adimlarini uygular."""
    durum = st.session_state
    depo = durum.depo
    adim = durum.adim

    # 1) Fiziksel sistem. Saldirgan aldatma ortamina yonlendirildiyse gercek
    #    pompaya ulasamaz; gercek sistem yeniden PLC kontrolune gecer.
    if adim % VANA_PERIYODU == 0:
        depo.vana = not depo.vana
    if durum.saldiri and not durum.yonlendirildi:
        depo.pompa = True  # saldirgan pompayi zorla acik tutuyor
    else:
        plc_kurali(depo)
    depo.adim()
    if durum.yonlendirildi:
        aldatma_adimi(adim)

    # 2) Tespit: kural + model (her zaman gercek sistem uzerinde)
    satir = {"seviye": depo.seviye, "pompa": "1" if depo.pompa else "0",
             "vana": "1" if depo.vana else "0"}
    kural_neden = supheli_mi(satir)
    model_anomali = model_egit().predict([ozellik_vektoru(satir)])[0] == -1

    # 3) Risk puani
    puan = olasilik_puani(kural_neden, model_anomali) * etki_puani(depo.seviye)
    risk = risk_seviyesi(puan)

    durum.gecmis.append({
        "adim": adim, "seviye": depo.seviye, "pompa": int(depo.pompa),
        "vana": int(depo.vana), "alarm": alarm_var_mi(depo.seviye),
        "saldiri": durum.saldiri, "risk": risk,
        "yonlendirildi": durum.yonlendirildi,
        "sahte_seviye": durum.sahte_depo.seviye if durum.yonlendirildi else None,
    })
    durum.gecmis = durum.gecmis[-GRAFIK_PENCERESI:]

    # 4) Olay kaydi: sadece risk yukseldiginde yeni olay uret.
    #    Risk SAKIN_ADIM boyunca hic gorulmezse olay bitmis sayilir.
    if risk == "yok":
        durum.sakin += 1
        if durum.sakin >= SAKIN_ADIM:
            durum.son_risk = "yok"
    else:
        durum.sakin = 0
    if risk != "yok" and SIRA[risk] > SIRA[durum.son_risk]:
        durum.son_risk = risk
        olay_ekle(adim, kural_neden or "bilinmeyen_anomali", puan, risk,
                  f"seviye %{depo.seviye:.0f}, "
                  f"pompa {'açık' if depo.pompa else 'kapalı'}, "
                  f"kural={'evet' if kural_neden else 'hayır'}, "
                  f"model={'evet' if model_anomali else 'hayır'}")

    # 5) Proaktif savunma: yuksek riskte saldirgani aldatma ortamina yonlendir
    if risk == "yuksek" and durum.saldiri and not durum.yonlendirildi:
        saldirgani_yonlendir(adim)

    durum.adim += 1


def saldiri_durdur():
    durum = st.session_state
    if durum.yonlendirildi:
        aldatma_kaydi(durum.adim, "Bağlantı kapandı", "Saldırgan bağlantıyı sonlandırdı")
    durum.saldiri = False
    durum.yonlendirildi = False
    durum.sahte_depo = None


def gorunen_durum():
    """Panelde gosterilecek durum adi ve rengi."""
    durum = st.session_state
    if durum.yonlendirildi:
        return "SALDIRGAN ALDATMA ORTAMINDA", ALDATMA_RENK
    return DURUM_ADI[durum.son_risk], RENK[durum.son_risk]


def olay_tablosu(olaylar):
    """Olay listesini Turkce basliklarla bir tabloya cevirir (en yeni ustte)."""
    veri = pd.DataFrame(olaylar[::-1])
    return pd.DataFrame({
        "Zaman": veri["zaman"],
        "Adım": veri["adim"] if "adim" in veri else "–",
        "Kaynak": veri["kaynak"],
        "Hedef": veri["hedef"],
        "Tür": veri["saldiri_turu"].map(TUR_ADI),
        "Risk puanı": veri["risk_puani"],
        "Risk": veri["risk_seviyesi"].map(RISK_ETIKET),
        "Açıklama": veri["aciklama"],
    })


# ============================================================================
# Gercek ortam: ag gecidinin kayit dosyalarini okuma
# ============================================================================
def gercek_mod():
    return st.session_state.get("veri_kaynagi") == GERCEK


def jsonl_oku(dosya):
    """Ag gecidinin yazdigi dosyayi okur; dosya yoksa bos liste dondurur."""
    if not Path(dosya).exists():
        return []
    kayitlar = []
    with open(dosya, encoding="utf-8") as f:
        for satir in f:
            try:
                kayitlar.append(json.loads(satir))
            except json.JSONDecodeError:
                pass  # gecit o anda satiri yaziyorsa yarim kalmis olabilir
    return kayitlar


def gercek_durum():
    """Gercek ortamin anlik durumunu kayitlardan hesaplar."""
    simdi = time.time()
    trafik = jsonl_oku(TRAFIK_DOSYASI)
    olaylar = jsonl_oku(OLAY_DOSYASI)
    yakin_trafik = [t for t in trafik if simdi - t.get("ts", 0) < AKTIF_SURE]
    yakin_olay = [o for o in olaylar if simdi - o.get("ts", 0) < AKTIF_SURE]
    yonlendirilen = {o["kaynak"] for o in olaylar if o["saldiri_turu"] == "yonlendirme"}
    sahte_aktif = any(t["hedef"] == "SAHTE PLC" for t in yakin_trafik)
    risk = max((o["risk_seviyesi"] for o in yakin_olay), key=lambda r: SIRA[r], default="yok")
    if sahte_aktif:
        ad, renk = "SALDIRGAN ALDATMA ORTAMINDA", ALDATMA_RENK
    else:
        ad, renk = DURUM_ADI[risk], RENK[risk]
    return {"trafik": trafik, "olaylar": olaylar, "yakin_trafik": yakin_trafik,
            "yonlendirilen": yonlendirilen, "sahte_aktif": sahte_aktif,
            "risk": risk, "ad": ad, "renk": renk}


def kayitlari_temizle():
    for dosya in (TRAFIK_DOSYASI, OLAY_DOSYASI, ALDATMA_DOSYASI):
        Path(dosya).unlink(missing_ok=True)


def istek_ayrintisi(t):
    if t.get("adres") is None:
        return ""
    if str(t.get("fonksiyon", "")).startswith("Write"):
        return f"kayıt {t['adres']} = {t['deger']}"
    return f"kayıt {t['adres']}, {t['deger']} adet"


# ============================================================================
# Kenar cubugu
# ============================================================================
LOGO_SVG = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="white" '
            'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'
            '<path d="M9 12l2 2 4-4"/></svg>')


def marka():
    st.markdown(
        f'<div class="marka"><div class="logo">{LOGO_SVG}</div>'
        f'<div><div class="ad">IIoT Güvenlik</div>'
        f'<div class="alt">Anomali tespiti · Siber aldatma</div></div></div>',
        unsafe_allow_html=True)


def durum_karti(ad, renk, hucreler):
    icerik = "".join(f'<div class="hucre"><div class="k">{k}</div><div class="d">{d}</div></div>'
                     for k, d in hucreler)
    st.markdown(
        f'<div class="durum-kart"><div class="ust" style="color:{renk}">'
        f'<div class="isik" style="background:{renk}"></div>{ad}</div>'
        f'<div class="izgara">{icerik}</div></div>', unsafe_allow_html=True)


@st.fragment(run_every=GUNCELLEME_SURESI)
def kontrol_paneli():
    durum = st.session_state
    if gercek_mod():
        st.markdown('<div class="bolum">GERÇEK ORTAM</div>', unsafe_allow_html=True)
        g = gercek_durum()
        durum_karti(g["ad"], g["renk"], [
            ("İSTEK", len(g["trafik"])), ("OLAY", len(g["olaylar"])),
            ("İZOLE", len(g["yonlendirilen"]))])
        if st.button("Kayıtları temizle", icon=":material/delete_sweep:",
                     use_container_width=True):
            kayitlari_temizle()
        st.caption("Kayıtlar ağ geçidinden canlı okunuyor. Demo öncesi kayıtları "
                   "temizleyip ağ geçidini yeniden başlatın.")
        return

    st.markdown('<div class="bolum">SİMÜLASYON</div>', unsafe_allow_html=True)
    calisiyor = st.toggle("Simülasyonu çalıştır", key="calisiyor")
    if durum.saldiri:
        if st.button("Saldırıyı durdur", icon=":material/stop_circle:",
                     use_container_width=True):
            saldiri_durdur()
    else:
        if st.button("Saldırı başlat", icon=":material/bolt:", type="primary",
                     use_container_width=True):
            durum.saldiri = True
    if st.button("Sıfırla", icon=":material/restart_alt:", use_container_width=True):
        sifirla()

    if calisiyor:
        bir_adim_ilerle()

    ad, renk = gorunen_durum()
    st.markdown(
        f'<div class="durum-kart">'
        f'<div class="ust" style="color:{renk}"><div class="isik" style="background:{renk}">'
        f'</div>{ad}</div>'
        f'<div class="izgara">'
        f'<div class="hucre"><div class="k">ADIM</div><div class="d">{durum.adim}</div></div>'
        f'<div class="hucre"><div class="k">SEVİYE</div>'
        f'<div class="d">%{durum.depo.seviye:.0f}</div></div>'
        f'<div class="hucre"><div class="k">OLAY</div>'
        f'<div class="d">{len(durum.olaylar)}</div></div>'
        f'</div></div>', unsafe_allow_html=True)


# ============================================================================
# Sayfa 1: Canli Izleme
# ============================================================================
def seviye_grafigi(gecmis):
    """Su seviyesi alani, sinir cizgileri, risk noktalari ve yonlendirme ani."""
    veri = pd.DataFrame(gecmis)
    veri["risk_adi"] = veri["risk"].map(RISK_ETIKET)
    x_ekseni = alt.X("adim:Q", title="Adım", axis=alt.Axis(format="d", tickMinStep=1))
    alan = alt.Chart(veri).mark_area(
        line={"color": "#2563eb"}, color="#2563eb", opacity=0.12,
    ).encode(
        x=x_ekseni,
        y=alt.Y("seviye:Q", title="Su seviyesi (%)", scale=alt.Scale(domain=[0, 100])),
    )
    sinirlar = alt.Chart(pd.DataFrame({
        "deger": [UST_SINIR, ALARM_UST],
        "ad": ["Pompa kapanma sınırı (%80)", "Taşma alarmı (%95)"],
    })).mark_rule(strokeDash=[6, 4], color="#94a3b8").encode(
        y="deger:Q", tooltip=alt.Tooltip("ad:N", title="Sınır"))
    riskli = veri[veri["risk"] != "yok"]
    noktalar = alt.Chart(riskli).mark_circle(size=80, opacity=1).encode(
        x=x_ekseni,
        y="seviye:Q",
        color=alt.Color(
            "risk_adi:N", title="Risk",
            scale=alt.Scale(domain=["Düşük", "Orta", "Yüksek"],
                            range=[RENK["dusuk"], RENK["orta"], RENK["yuksek"]])),
        tooltip=[alt.Tooltip("adim:Q", title="Adım"),
                 alt.Tooltip("seviye:Q", title="Seviye (%)"),
                 alt.Tooltip("risk_adi:N", title="Risk")],
    )
    katmanlar = alan + sinirlar + noktalar

    # Yonlendirme anlarini mor dikey cizgiyle isaretle
    gecis = veri[veri["yonlendirildi"] & ~veri["yonlendirildi"].shift(fill_value=False)]
    if not gecis.empty:
        katmanlar += alt.Chart(gecis).mark_rule(color=ALDATMA_RENK, strokeWidth=2).encode(
            x="adim:Q",
            tooltip=[alt.Tooltip("adim:Q", title="Aldatma ortamına yönlendirme")])
    return katmanlar.properties(height=340)


def trafik_grafigi(trafik):
    """Son kayittan geriye 2 dakika: saniye basina istek sayisi; gercek ve sahte PLC
    ayri renkte. Boylece demo bittikten sonra da son saldiri incelenebilir."""
    veri = pd.DataFrame(trafik)
    veri = veri[veri["ts"] > veri["ts"].max() - 120]
    veri["saniye"] = pd.to_datetime(veri["ts"].astype(int), unit="s", utc=True).dt.tz_convert("Europe/Istanbul").dt.tz_localize(None)
    sayim = veri.groupby(["saniye", "hedef"]).size().reset_index(name="istek")
    sayim["hedef"] = sayim["hedef"].map({"PLC": "Gerçek PLC", "SAHTE PLC": "Sahte PLC"})
    return alt.Chart(sayim).mark_bar().encode(
        x=alt.X("saniye:T", title="Zaman", axis=alt.Axis(format="%H:%M:%S")),
        y=alt.Y("istek:Q", title="İstek / saniye", stack=True),
        color=alt.Color("hedef:N", title="Hedef",
                        scale=alt.Scale(domain=["Gerçek PLC", "Sahte PLC"],
                                        range=["#2563eb", ALDATMA_RENK])),
        tooltip=[alt.Tooltip("saniye:T", title="Zaman", format="%H:%M:%S"),
                 alt.Tooltip("hedef:N", title="Hedef"), alt.Tooltip("istek:Q", title="İstek")],
    ).properties(height=300)


def canli_gercek():
    g = gercek_durum()
    ek = ""
    if g["sahte_aktif"]:
        ek = (f'<div class="ek">Gerçek sistem korunuyor · '
              f'{", ".join(sorted(g["yonlendirilen"]))} → sahte PLC</div>')
    st.markdown(
        f'<div class="bant" style="background:{g["renk"]}"><div class="nokta"></div>'
        f'Sistem durumu: {g["ad"]}{ek}</div>', unsafe_allow_html=True)
    st.write("")
    kaynaklar = {t["kaynak"] for t in g["yakin_trafik"]}
    kart_satiri([
        kart(f"İstek (son {AKTIF_SURE} sn)", len(g["yakin_trafik"]),
             f"Toplam {len(g['trafik'])} istek", "#2563eb"),
        kart("Aktif kaynak", len(kaynaklar), ", ".join(sorted(kaynaklar)) or "–", "#0ea5e9"),
        kart("İzole edilen kaynak", len(g["yonlendirilen"]),
             ", ".join(sorted(g["yonlendirilen"])) or "Yönlendirme yok", ALDATMA_RENK),
        kart("Risk seviyesi", RISK_ADI[g["risk"]], f"Son {AKTIF_SURE} sn", RENK[g["risk"]]),
    ])
    st.write("")

    if not g["trafik"]:
        st.info("Ağ geçidinden henüz kayıt gelmedi. Terminallerde gerçek PLC'yi, sahte PLC'yi, "
                "ağ geçidini ve test senaryosunu çalıştırın.", icon=":material/lan:")
        return

    with st.container(border=True):
        st.markdown("**Ağ trafiği (son kayıttan geriye 2 dakika)**")
        if any("ts" in t for t in g["trafik"]):
            st.altair_chart(trafik_grafigi([t for t in g["trafik"] if "ts" in t]),
                            use_container_width=True)
        else:
            st.caption("Kayıtlarda zaman bilgisi yok. Kayıtları temizleyip ağ geçidini "
                       "yeniden başlatın.")

    sol, sag = st.columns(2)
    with sol, st.container(border=True):
        st.markdown("**Son ağ istekleri**")
        son = pd.DataFrame(g["trafik"][-12:][::-1])
        st.dataframe(pd.DataFrame({
            "Zaman": son["zaman"], "Kaynak": son["kaynak"], "Hedef": son["hedef"],
            "Komut": son["fonksiyon"], "Ayrıntı": son.apply(istek_ayrintisi, axis=1),
        }), hide_index=True, use_container_width=True, height=360)
    with sag, st.container(border=True):
        st.markdown("**Son olaylar**")
        if g["olaylar"]:
            tablo = olay_tablosu(g["olaylar"][-8:])
            st.dataframe(tablo[["Zaman", "Kaynak", "Tür", "Risk", "Açıklama"]],
                         hide_index=True, use_container_width=True, height=360)
        else:
            st.caption("Henüz olay yok.")


@st.fragment(run_every=GUNCELLEME_SURESI)
def canli_icerik():
    if gercek_mod():
        canli_gercek()
        return
    durum = st.session_state
    risk = durum.son_risk
    depo = durum.depo
    ad, renk = gorunen_durum()

    ek = ""
    if durum.yonlendirildi:
        ek = f'<div class="ek">Gerçek sistem korunuyor · {SALDIRGAN_IP} → {SAHTE_PLC_IP}</div>'
    st.markdown(
        f'<div class="bant" style="background:{renk}"><div class="nokta"></div>'
        f'Sistem durumu: {ad}{ek}</div>', unsafe_allow_html=True)
    st.write("")

    if durum.yonlendirildi:
        pompa_alt = "PLC kontrolünde · saldırgan izole"
    elif durum.saldiri:
        pompa_alt = "Saldırgan pompayı zorluyor"
    else:
        pompa_alt = "PLC kontrolünde"
    kart_satiri([
        kart("Su seviyesi", f"%{depo.seviye:.0f}", "Pompa %30'da açılır, %80'de kapanır",
             "#2563eb"),
        kart("Pompa / Vana",
             f"{'AÇIK' if depo.pompa else 'KAPALI'} / {'AÇIK' if depo.vana else 'KAPALI'}",
             pompa_alt, "#0ea5e9"),
        kart("Aktif tehdit", "VAR" if risk != "yok" or durum.yonlendirildi else "YOK",
             f"Toplam {len(durum.olaylar)} olay",
             RENK[risk] if risk != "yok" else None),
        kart("Risk seviyesi", RISK_ADI[risk], "Olasılık × Etki", RENK[risk]),
    ])
    st.write("")

    with st.container(border=True):
        st.markdown("**Su seviyesi (gerçek sistem)**")
        if durum.gecmis:
            st.altair_chart(seviye_grafigi(durum.gecmis), use_container_width=True)
        else:
            st.info("Başlamak için soldaki 'Simülasyonu çalıştır' anahtarını açın.",
                    icon=":material/play_circle:")

    with st.container(border=True):
        st.markdown("**Son olaylar**")
        if durum.olaylar:
            tablo = olay_tablosu(durum.olaylar[-5:])
            st.dataframe(tablo[["Zaman", "Adım", "Tür", "Risk", "Açıklama"]],
                         hide_index=True, use_container_width=True)
        else:
            st.caption("Henüz olay yok.")


def canli_sayfa():
    if gercek_mod():
        sayfa_basligi("Canlı İzleme", "Gerçek ortam · Modbus TCP ağ geçidi kayıtları")
    else:
        sayfa_basligi("Canlı İzleme",
                      "Su deposu kontrol sistemi · Modbus TCP · Anomali tespiti ve risk puanlama")
    canli_icerik()


# ============================================================================
# Sayfa 2: Olaylar
# ============================================================================
@st.fragment(run_every=1)
def olaylar_icerik():
    olaylar = jsonl_oku(OLAY_DOSYASI) if gercek_mod() else st.session_state.olaylar
    sayilar = pd.Series([o["risk_seviyesi"] for o in olaylar], dtype=object).value_counts()
    kart_satiri([
        kart("Toplam olay", len(olaylar), renk="#2563eb"),
        kart("Yüksek", int(sayilar.get("yuksek", 0)), renk=RENK["yuksek"]),
        kart("Orta", int(sayilar.get("orta", 0)), renk=RENK["orta"]),
        kart("Düşük", int(sayilar.get("dusuk", 0)), renk=RENK["dusuk"]),
    ])
    st.write("")

    if not olaylar:
        st.info("Henüz olay yok. Simülasyonda bir saldırı başlatın ya da gerçek ortamda "
                "test senaryosunu çalıştırın.", icon=":material/info:")
        return

    tablo = olay_tablosu(olaylar)
    f1, f2 = st.columns(2)
    secili_risk = f1.multiselect("Risk seviyesi", ["Yüksek", "Orta", "Düşük"],
                                 default=["Yüksek", "Orta", "Düşük"], key="filtre_risk")
    turler = sorted(tablo["Tür"].unique())
    secili_tur = f2.multiselect("Tür", turler, default=turler, key="filtre_tur")
    filtreli = tablo[tablo["Risk"].isin(secili_risk) & tablo["Tür"].isin(secili_tur)]

    st.dataframe(filtreli, hide_index=True, use_container_width=True)
    st.download_button(
        "CSV olarak indir", icon=":material/download:",
        data=filtreli.to_csv(index=False).encode("utf-8-sig"),  # Excel Turkce karakterler icin
        file_name=f"olaylar_{datetime.now():%Y%m%d_%H%M}.csv", mime="text/csv",
    )


def olaylar_sayfa():
    sayfa_basligi("Olaylar", "Tespit edilen tüm güvenlik olayları · filtrelenebilir ve indirilebilir")
    olaylar_icerik()


# ============================================================================
# Sayfa 3: Ag Trafigi Analizi (ToN_IoT)
# ============================================================================
def ag_sayfa():
    sayfa_basligi("Ağ Trafiği Analizi",
                  "ToN_IoT ağ trafiği verisinde saldırı türü sınıflandırma · Random Forest")

    if not Path(TON_VERI).exists():
        st.warning("ToN_IoT dosyası bulunamadı: veri/ton_iot/train_test_network.csv",
                   icon=":material/warning:")
        return

    s = ton_sonuclari()
    turler = [t for t in s["rapor"].index if t not in ("accuracy", "macro avg", "weighted avg")]
    kart_satiri([
        kart("Doğruluk", f"%{100 * s['dogruluk']:.1f}", "Tüm tahminlerin doğru oranı",
             "#2563eb"),
        kart("Ortalama F1", f"%{100 * s['macro_f1']:.1f}", "Her türe eşit ağırlık", "#7c3aed"),
        kart("Bağlantı sayısı", f"{s['tekrarsiz']:,}".replace(",", "."),
             f"Tekrarlar silinmeden önce {s['toplam']:,}".replace(",", "."), "#0ea5e9"),
        kart("Sınıf sayısı", len(turler), "Normal + 9 saldırı türü", "#16a34a"),
    ])
    st.write("")
    st.caption("Ezberlemeyi önlemek için tekrarlanan bağlantılar silindi ve IP/port "
               "bilgisi kullanılmadı. Not: Bu veri seti Modbus trafiği içermez; model "
               "protokolden bağımsız bağlantı özelliklerine dayanır.")

    sol, sag = st.columns(2)
    with sol, st.container(border=True):
        st.markdown("**Saldırı türlerinin dağılımı**")
        dagilim = s["dagilim"].rename_axis("tur").reset_index(name="sayi")
        dagilim["tur"] = dagilim["tur"].map(AG_TUR_ADI)
        st.altair_chart(
            alt.Chart(dagilim).mark_bar(cornerRadiusEnd=4, color="#2563eb").encode(
                x=alt.X("sayi:Q", title="Bağlantı sayısı"),
                y=alt.Y("tur:N", title=None, sort="-x"),
                tooltip=[alt.Tooltip("tur:N", title="Tür"),
                         alt.Tooltip("sayi:Q", title="Sayı")],
            ).properties(height=320),
            use_container_width=True)

    with sag, st.container(border=True):
        st.markdown("**Türe göre başarı (F1)**")
        f1 = s["rapor"].loc[turler, ["f1-score"]].rename_axis("tur").reset_index()
        f1["tur"] = f1["tur"].map(AG_TUR_ADI)
        f1["durum"] = f1["f1-score"].apply(lambda d: "Zayıf" if d < 0.8 else "İyi")
        st.altair_chart(
            alt.Chart(f1).mark_bar(cornerRadiusEnd=4).encode(
                x=alt.X("f1-score:Q", title="F1", scale=alt.Scale(domain=[0, 1])),
                y=alt.Y("tur:N", title=None, sort="-x"),
                color=alt.Color("durum:N", legend=None,
                                scale=alt.Scale(domain=["İyi", "Zayıf"],
                                                range=["#16a34a", "#d97706"])),
                tooltip=[alt.Tooltip("tur:N", title="Tür"),
                         alt.Tooltip("f1-score:Q", title="F1", format=".3f")],
            ).properties(height=320),
            use_container_width=True)

    with st.container(border=True):
        st.markdown("**Karışıklık matrisi** · satır = gerçek tür, sütun = modelin tahmini")
        matris = s["matris"].rename(index=AG_TUR_ADI, columns=AG_TUR_ADI)
        matris.index.name, matris.columns.name = "gercek", "tahmin"
        uzun = matris.reset_index().melt(id_vars="gercek", var_name="tahmin", value_name="sayi")
        uzun["oran"] = uzun["sayi"] / uzun.groupby("gercek")["sayi"].transform("sum")
        temel = alt.Chart(uzun).encode(
            x=alt.X("tahmin:N", title="Tahmin", axis=alt.Axis(labelAngle=-30)),
            y=alt.Y("gercek:N", title="Gerçek"),
        )
        hucreler = temel.mark_rect().encode(
            color=alt.Color("oran:Q", title="Satır oranı", scale=alt.Scale(scheme="blues")),
            tooltip=[alt.Tooltip("gercek:N", title="Gerçek"),
                     alt.Tooltip("tahmin:N", title="Tahmin"),
                     alt.Tooltip("sayi:Q", title="Sayı"),
                     alt.Tooltip("oran:Q", title="Oran", format=".1%")],
        )
        yazilar = temel.mark_text(fontSize=11).encode(
            text="sayi:Q",
            color=alt.condition("datum.oran > 0.5", alt.value("white"), alt.value("#0f172a")),
        )
        st.altair_chart((hucreler + yazilar).properties(height=420),
                        use_container_width=True)

    with st.container(border=True):
        st.markdown("**Modelin en çok baktığı 10 özellik**")
        onem = s["onem"].rename_axis("ozellik").reset_index(name="onem")
        st.altair_chart(
            alt.Chart(onem).mark_bar(cornerRadiusEnd=4, color="#7c3aed").encode(
                x=alt.X("onem:Q", title="Önem"),
                y=alt.Y("ozellik:N", title=None, sort="-x"),
                tooltip=[alt.Tooltip("ozellik:N", title="Özellik"),
                         alt.Tooltip("onem:Q", title="Önem", format=".3f")],
            ).properties(height=300),
            use_container_width=True)


# ============================================================================
# Sayfa 4: Aldatma Ortami
# ============================================================================
def aldatma_grafigi(gecmis):
    """Yonlendirmeden sonra gercek ve sahte deponun seviyeleri yan yana."""
    veri = pd.DataFrame(gecmis)
    veri = veri[veri["sahte_seviye"].notna()]
    uzun = pd.concat([
        pd.DataFrame({"adim": veri["adim"], "seviye": veri["seviye"],
                      "depo": "Gerçek depo (PLC kontrolünde)"}),
        pd.DataFrame({"adim": veri["adim"], "seviye": veri["sahte_seviye"].astype(float),
                      "depo": "Sahte depo (saldırganın gördüğü)"}),
    ])
    return alt.Chart(uzun).mark_line(strokeWidth=2.5).encode(
        x=alt.X("adim:Q", title="Adım", axis=alt.Axis(format="d", tickMinStep=1)),
        y=alt.Y("seviye:Q", title="Su seviyesi (%)", scale=alt.Scale(domain=[0, 100])),
        color=alt.Color("depo:N", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(range=["#2563eb", ALDATMA_RENK])),
        tooltip=[alt.Tooltip("depo:N", title="Depo"), alt.Tooltip("adim:Q", title="Adım"),
                 alt.Tooltip("seviye:Q", title="Seviye (%)")],
    ).properties(height=300)


def aldatma_gercek():
    g = gercek_durum()
    kayitlar = jsonl_oku(ALDATMA_DOSYASI)
    yonlendirme = [k for k in kayitlar if k["komut"] == "Bağlantı yönlendirildi"]
    komutlar = [k for k in kayitlar if k["komut"] not in ("Bağlantı yönlendirildi", "Bağlantı kapandı")]
    yazma = sum(1 for k in komutlar if k["komut"].startswith("Write"))
    # Yalitim: yetkisiz bir kaynagin yazma istegi gercek PLC'ye ulasti mi?
    ihlal = [t for t in g["trafik"] if str(t["fonksiyon"]).startswith("Write")
             and t["kaynak"] not in YETKILI_YAZICILAR and t["hedef"] == "PLC"]

    if g["sahte_aktif"]:
        st.markdown(
            f'<div class="bant" style="background:{ALDATMA_RENK}"><div class="nokta"></div>'
            f'Saldırgan sahte PLC ile konuşuyor<div class="ek">'
            f'{", ".join(sorted(g["yonlendirilen"]))}</div></div>', unsafe_allow_html=True)
    else:
        st.markdown(
            '<div class="bant" style="background:#334155"><div class="nokta"></div>'
            'Aldatma ortamı hazır · yönlendirme bekleniyor</div>', unsafe_allow_html=True)
    st.write("")

    if not yonlendirme:
        yalitim = ("–", "Yönlendirme olunca test edilir", None)
    elif ihlal:
        yalitim = ("İHLAL", f"{len(ihlal)} yetkisiz yazma gerçek PLC'ye ulaştı", RENK["yuksek"])
    else:
        yalitim = ("SAĞLAM", "Yetkisiz yazmaların hiçbiri gerçek PLC'ye ulaşmadı", "#16a34a")
    saldirganlar = sorted({k["kaynak"] for k in kayitlar})
    kart_satiri([
        kart("Yönlendirilen bağlantı", len(yonlendirme), "Yüksek riskte otomatik", ALDATMA_RENK),
        kart("Kaydedilen komut", len(komutlar), f"{yazma} yazma girişimi", "#0ea5e9"),
        kart("Yalıtım", *yalitim),
        kart("Saldırgan adresi", saldirganlar[0] if len(saldirganlar) == 1
             else (len(saldirganlar) or "–"), "Ağ geçidi kaydı", "#64748b"),
    ])
    st.write("")

    if not kayitlar:
        st.info("Henüz yönlendirme yok. Ağ geçidi yüksek riskli bir kaynak tespit ettiğinde "
                "kayıtlar burada görünecek.", icon=":material/info:")
        return
    sol, sag = st.columns([1, 1.3])
    with sol, st.container(border=True):
        st.markdown("**Saldırganın komutları**")
        sayim = pd.Series([k["komut"] for k in komutlar], dtype=object).value_counts()
        if not sayim.empty:
            veri = sayim.rename_axis("komut").reset_index(name="sayi")
            st.altair_chart(
                alt.Chart(veri).mark_bar(cornerRadiusEnd=4, color=ALDATMA_RENK).encode(
                    x=alt.X("sayi:Q", title="Sayı"), y=alt.Y("komut:N", title=None, sort="-x"),
                    tooltip=[alt.Tooltip("komut:N", title="Komut"),
                             alt.Tooltip("sayi:Q", title="Sayı")],
                ).properties(height=240), use_container_width=True)
        st.caption("Saldırgan komutlarının gerçek PLC'ye ulaştığını sanıyor; "
                   "cevaplar sahte PLC'den geliyor.")
    with sag, st.container(border=True):
        st.markdown("**Sahte PLC'ye gönderilenler**")
        tablo = pd.DataFrame(kayitlar[::-1][:100])
        st.dataframe(tablo[["zaman", "kaynak", "hedef", "komut", "ayrinti"]].rename(columns={
            "zaman": "Zaman", "kaynak": "Kaynak", "hedef": "Hedef", "komut": "Komut",
            "ayrinti": "Ayrıntı"}), hide_index=True, use_container_width=True, height=300)


@st.fragment(run_every=GUNCELLEME_SURESI)
def aldatma_icerik():
    if gercek_mod():
        aldatma_gercek()
        return
    durum = st.session_state
    kayitlar = durum.aldatma_kayitlari
    komutlar = [k for k in kayitlar if k["komut"] in
                ("Write Single Register", "Read Holding Registers")]
    yazma = sum(1 for k in komutlar if k["komut"] == "Write Single Register")

    if durum.yonlendirildi:
        sure = durum.adim - durum.yonlendirme_adimi
        st.markdown(
            f'<div class="bant" style="background:{ALDATMA_RENK}"><div class="nokta"></div>'
            f'Saldırgan sahte PLC ile konuşuyor<div class="ek">{sure} adımdır izleniyor</div>'
            f'</div>', unsafe_allow_html=True)
        yalitim, yalitim_alt, yalitim_renk = ("SAĞLAM", "Saldırganın komutları gerçek "
                                              "pompaya ulaşmıyor", "#16a34a")
    else:
        st.markdown(
            '<div class="bant" style="background:#334155"><div class="nokta"></div>'
            'Aldatma ortamı hazır · yönlendirme bekleniyor</div>', unsafe_allow_html=True)
        yalitim, yalitim_alt, yalitim_renk = "–", "Yönlendirme olunca test edilir", None
    st.write("")

    kart_satiri([
        kart("Yönlendirilen bağlantı", durum.yonlendirme_sayisi,
             "Yüksek riskte otomatik", ALDATMA_RENK),
        kart("Kaydedilen komut", len(komutlar), f"{yazma} yazma girişimi", "#0ea5e9"),
        kart("Yalıtım", yalitim, yalitim_alt, yalitim_renk),
        kart("Saldırgan adresi", SALDIRGAN_IP if durum.yonlendirme_sayisi else "–",
             "Simülasyon", "#64748b"),
    ])
    st.write("")

    sol, sag = st.columns([1.1, 1])
    with sol, st.container(border=True):
        st.markdown("**Gerçek depo ve sahte depo**")
        gecmis = durum.gecmis
        if gecmis and any(g["sahte_seviye"] is not None for g in gecmis):
            st.altair_chart(aldatma_grafigi(gecmis), use_container_width=True)
            st.caption("Saldırgan sahte depoyu doldurduğunu sanırken gerçek depo "
                       "normal çalışmasına devam ediyor.")
        else:
            st.info("Saldırı yüksek riske ulaştığında saldırgan buraya yönlendirilecek. "
                    "Soldan simülasyonu çalıştırıp bir saldırı başlatın.",
                    icon=":material/info:")

    with sag, st.container(border=True):
        st.markdown("**Saldırganın gönderdikleri**")
        if kayitlar:
            tablo = pd.DataFrame(kayitlar[::-1][:50])
            st.dataframe(
                tablo.rename(columns={"zaman": "Zaman", "adim": "Adım", "kaynak": "Kaynak",
                                      "hedef": "Hedef", "komut": "Komut",
                                      "ayrinti": "Ayrıntı"}),
                hide_index=True, use_container_width=True, height=300)
        else:
            st.caption("Henüz kayıt yok.")

    st.caption("Simülasyon modu. Ağ geçidinin gerçek kayıtlarını görmek için soldan "
               "'Gerçek ortam' seçin.")


def aldatma_sayfa():
    sayfa_basligi("Aldatma Ortamı",
                  "Şüpheli bağlantıların yönlendirildiği sahte PLC ve saldırgan faaliyetleri")
    aldatma_icerik()


# ============================================================================
# Sayfa yapisi: ozel sol menu + kontroller
# ============================================================================
SAYFALAR = [
    st.Page(canli_sayfa, title="Canlı İzleme", icon=":material/monitor_heart:", default=True),
    st.Page(olaylar_sayfa, title="Olaylar", icon=":material/list_alt:"),
    st.Page(ag_sayfa, title="Ağ Trafiği Analizi", icon=":material/lan:"),
    st.Page(aldatma_sayfa, title="Aldatma Ortamı", icon=":material/theater_comedy:"),
]
sayfa = st.navigation(SAYFALAR, position="hidden")

with st.sidebar:
    marka()
    st.markdown('<div class="bolum">MENÜ</div>', unsafe_allow_html=True)
    for s in SAYFALAR:
        st.page_link(s)
    st.markdown('<div class="bolum">VERİ KAYNAĞI</div>', unsafe_allow_html=True)
    st.radio("Veri kaynağı", ["Simülasyon", GERCEK], key="veri_kaynagi",
             label_visibility="collapsed")
    kontrol_paneli()
    st.markdown('<div class="alt-bilgi">Tasarım Projesi · 2026–2027</div>',
                unsafe_allow_html=True)

sayfa.run()