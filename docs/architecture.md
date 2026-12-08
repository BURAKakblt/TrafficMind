# TrafficMind mimarisi

Katmanlar, veri SUMO'dan arayüze aşağıdaki sırayla aktarılacak şekilde
ayrılmıştır. Her katman yalnızca bir alttakini kullanır. Algoritmalar
TraCI'ye doğrudan erişmez; backend ve frontend SUMO ayrıntılarını bilmez.

```text
SUMO 1.29 (eclipse-sumo)
  └─ simulation/adapters        SumoSimulation: TraCI bağlantısı, gözlemciler, SafeSignalController
       ├─ simulation/controllers  fixed_time, density_based, ambulans önceliği, learned (DQN sözleşmesi), registry
       ├─ simulation/metrics      MetricsCollector: araç/insan beklemesi, adalet, kuyruk, geçiş, CO₂
       ├─ simulation/scenarios    5 senaryo, seed'li talep üretimi, rota dosyaları
       └─ simulation/environment  TrafficSignalEnv: RL arayüzü (gözlem profilleri, aksiyon alanı, RewardSignals)
            ├─ reinforcement_learning/   Gym adaptörü, ödüller, ajanlar, eğitim (Sude)
            └─ experiments/              Çoklu seed deneyleri, JSON/CSV kayıtları, istatistik
backend/   FastAPI: REST + /ws/simulation; tek simülasyon worker'ı
frontend/  React + TypeScript: canlı kavşak, kontrol, grafikler, deney karşılaştırması
```

## Katmanlar

| Katman | Sorumluluk | Belge |
|---|---|---|
| `simulation/networks`, `routes` | Sürüm kontrollü ağ ve rota kaynakları; `net.xml`, `netconvert` ile kaynaklarından üretilir | README |
| `simulation/scenarios` | Senaryo tanımları; aynı senaryo + seed her zaman aynı rota dosyasını üretir | README (B04) |
| `simulation/adapters` | SUMO sürecini ve TraCI'yi yönetir; sinyal değişikliklerini güvenlik katmanından geçirir | simulation_interface.md |
| `simulation/controllers` | Karar verir (`ControlDecision`); ışığı doğrudan değiştirmez. `registry` algoritmaları kimlikle seçer | README (B05/B06), ai_integration.md |
| `simulation/metrics` | Bütün metriklerin tek hesaplandığı yer | metrics.md |
| `simulation/environment` | Algoritmadan bağımsız RL arayüzü | simulation_interface.md |
| `simulation/controllers/runner.py` | `ControlledSession`: adım adım kontrol döngüsü; deneyler ve backend aynı döngüyü kullanır | backend.md |
| `experiments` | Deney ızgaraları, her koşu ayrı süreçte; JSON/CSV kayıt, eşleştirilmiş istatistik | metrics.md |
| `backend` | HTTP/WebSocket sınırı; tek worker thread TraCI'nin tek sahibidir | backend.md |
| `frontend` | Kullanıcı arayüzü; yalnızca backend API'sini kullanır | frontend.md |
| `reinforcement_learning` | Sude'nin alanı: Gym adaptörü, ödül, ajan, eğitim, model kaydı | handoff.md |

## Temel ilkeler

- **Tek metrik kaynağı:** Deney, canlı simülasyon ve RL ortamı aynı
  `MetricsCollector`'ı kullanır. Aynı aksiyon dizisi her yolda aynı
  metrikleri verir (testlerle doğrulanmıştır).
- **Güvenlik her algoritma için zorunlu:** Minimum yeşil, sarı, all-red ve
  çakışma kuralları güvenlik katmanında uygulanır. DQN dahil hiçbir
  algoritma bunları aşamaz.
- **Gizli geri dönüş yok:** Kullanılamayan bir algoritma seçilirse açık bir
  hata verilir. Sistem kendiliğinden başka bir algoritmaya geçmez.
- **Eklenti ile genişleme:** Yeni controller'lar
  `TRAFFICMIND_CONTROLLER_MODULES` ile kaydedilir. Backend, deney alt
  süreçleri ve frontend bunu kod değişikliği olmadan görür.
- **Tekrarlanabilirlik:** Ağ, rota ve senaryo tanımları Git'tedir. Üretilen
  rota dosyaları, simülasyon çıktıları, deney sonuçları ve model
  ağırlıkları yeniden üretilebilir artefakttır ve Git dışında tutulur.
  Model kartları (`model_card.json`) izlenebilir.

## Sahiplik

- **Burak:** SUMO simülasyonu, klasik algoritmalar, metrikler, deney sistemi,
  RL ortamı ve model sözleşmesi, backend, frontend.
- **Sude:** `reinforcement_learning/` (Gym adaptörü, ödül, DQN, eğitim,
  kayıt modülü) ve `models/` altındaki eğitilmiş modeller.
