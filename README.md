## Tespit ve panel (Buse)

### Kurulum

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

ToN_IoT verisi için: https://research.unsw.edu.au/projects/toniot-datasets adresinden `Train_Test_IoT_Modbus.csv` ve `train_test_network.csv` dosyalarını indirip `veri/ton_iot/` klasörüne koyun.

### Dosyalar

| Dosya | Ne yapar? |
|---|---|
| `tespit/veri_uret.py` | Su deposu simülasyonundan etiketli sensör verisi üretir |
| `tespit/kural_tespit.py` | Kural tabanlı tespit |
| `tespit/ml_tespit.py` | Makine öğrenmesiyle anomali tespiti (LOF) |
| `tespit/risk.py` | Risk puanlama (Olasılık × Etki) ve olay kaydı |
| `tespit/ton_modbus_analiz.py` | ToN_IoT Modbus verisinin incelenmesi (veri sızıntısı bulgusu) |
| `tespit/ton_ag_siniflandirma.py` | ToN_IoT ağ trafiğinde saldırı türü sınıflandırma |
| `tespit/panel.py` | Streamlit güvenlik paneli |

### Paneli çalıştırma

```
streamlit run tespit\panel.py
```

### Aldatma ortamı ile bağlantı

Panel şu an aldatma ortamını simülasyonla gösteriyor. Gerçek sahte PLC, gelen her isteği `veri/aldatma_kayitlari.jsonl` dosyasına şu formatta yazmalı:

```json
{"zaman": "23:17:59", "kaynak": "10.10.0.66", "hedef": "10.10.0.99", "komut": "Write Single Register", "ayrinti": "kayıt 1 (pompa) = 1"}
```