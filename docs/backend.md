# TrafficMind backend (B09)

FastAPI + Pydantic. Varsayılan olarak yalnızca localhost'ta çalışır;
kimlik doğrulama, veritabanı veya Docker yoktur.

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
# Swagger UI: http://127.0.0.1:8000/docs   OpenAPI: /openapi.json
```

## Mimari

```text
backend/
  main.py                 create_app(): lifespan, CORS, hata işleyicileri, router'lar
  core/                   config (Settings), logging, errors (tek tip hata gövdesi)
  schemas/                Pydantic modelleri: catalog, simulation, experiments, network, websocket
  services/
    simulation_manager.py tek aktif simülasyonun TEK sahibi (worker thread)
    catalog.py            senaryo/controller katalogları, start isteği doğrulama
    network.py            net.xml'den kavşak geometrisi
    experiments.py        B07 sonuçlarının salt okunur erişimi
  api/                    HTTP router'ları (system, catalog, simulation, experiments, network)
  websocket/              /ws/simulation ve bağlantı hub'ı
```

Yeniden kullanılan bileşenler:

- **Senaryolar:** B04 senaryo kaydı (`get_scenario`, `with_overrides`) ve
  `materialize` / `build_settings`.
- **Controller'lar:** Controller kaydı (`create_controller`,
  `describe_controllers`).
- **Kontrol döngüsü:** `simulation.controllers.runner.ControlledSession`.
  `run_controlled`'ın kontrol döngüsü bu sınıfa çıkarıldı; deneylerle aynı
  `SumoSimulation`, güvenlik katmanı, ambulans önceliği ve
  `MetricsCollector`'ı kullanır.
- **Deneyler:** B07 `ResultStore` ve `statistics.summarize`.

### Simülasyon yönetimi

- **Tek sahip:** Bütün SUMO/TraCI işlemleri tek bir worker thread'inde
  çalışır. HTTP işleyicileri komut kuyruğuna istek koyar ve cevabı
  `await` ile bekler. FastAPI event loop'u bloke olmaz, TraCI'ye eşzamanlı
  erişim olmaz.
- **Durumlar:** `idle`, `running`, `paused`, `stopped`, `completed`, `error`.

| Komut | İzin verilen durum | Sonuç |
|---|---|---|
| start | idle, stopped, completed, error | running (çalışırken veya duraklatılmışken 409) |
| pause | running | paused |
| resume | paused | running |
| stop | running, paused | stopped; SUMO kapanır, son metrikler korunur |
| reset | her durum | idle; `restart=true` ise son yapılandırma t=0'dan yeniden başlar |
| speed | her durum | Yalnızca oynatma hızı |

- **Tek simülasyon:** Aynı anda tek simülasyon çalışır. Senaryo veya
  algoritma çalışan bir koşuda değiştirilemez; önce `stop` veya `reset`
  gerekir.
- **Hız:** `speed` = gerçek saniye başına simüle edilen saniye (0,1–100).
  Yalnızca adımlar arasındaki bekleme süresini değiştirir; SUMO'nun adım
  süresi (1 s) ve metrikler değişmez (testle doğrulanmıştır).
- **Kaynakların kapatılması:** Koşu `duration_s`'ye ulaşınca SUMO kapatılır
  ve durum `completed` olur; son rapor saklanır. Backend kapanırken
  (lifespan) worker SUMO'yu ve TraCI bağlantısını kapatıp durur.

## Hata gövdesi

```json
{"error": {"code": "controller_unavailable", "message": "controller 'standard_dqn' (Standard DQN) is unavailable: ...", "details": null}}
```

| HTTP | code | Ne zaman |
|---|---|---|
| 404 | `not_found` | Bilinmeyen senaryo veya deney grubu; henüz simülasyon verisi yok (`/state`) |
| 409 | `conflict` | Duruma uymayan komut (ör. idle'da pause, çalışırken start) |
| 409 | `controller_unavailable` | DQN gibi kullanılamayan controller; başka algoritmaya geçilmez |
| 422 | `invalid_request` | Şema hatası, bilinmeyen alan, geçersiz senaryo veya controller parametresi, geçersiz grup kimliği |
| 500 | `simulation_error` | SUMO başlatılamadı veya worker cevap vermedi |

## REST API

| Metot | Yol | Açıklama |
|---|---|---|
| GET | `/api/health` | Sağlık, API sürümü, simülasyon durumu, SUMO sürümü |
| GET | `/api/scenarios` | Beş senaryonun özeti |
| GET | `/api/scenarios/{scenario_id}` | Talep, yolcu varsayımları, ambulanslar |
| GET | `/api/controllers` | Dört mod: kimlik, ad, açıklama, kullanılabilirlik, neden, parametreler |
| POST | `/api/simulation/start` | Başlat (`SimulationStartRequest`) |
| POST | `/api/simulation/pause` | Duraklat |
| POST | `/api/simulation/resume` | Devam ettir |
| POST | `/api/simulation/stop` | Durdur |
| POST | `/api/simulation/reset` | `{"restart": false}` |
| PATCH | `/api/simulation/speed` | `{"speed": 5}` |
| GET | `/api/simulation/status` | `SimulationStatus` |
| GET | `/api/simulation/state` | Son canlı kare (WebSocket `frame` ile aynı) |
| GET | `/api/simulation/metrics` | B07 raporu (koşu sırasında anlık, bitince son) |
| GET | `/api/experiments` | Deney grupları (boşsa `{"groups": []}`) |
| GET | `/api/experiments/{group_id}` | Kayıtlar; `scenario_id`, `controller_id`, `ambulance_priority` filtreleri; başarılı/başarısız ayrı |
| GET | `/api/experiments/{group_id}/summary` | Çoklu seed istatistik + `reference` (varsayılan `fixed_time`) ile eşleştirilmiş karşılaştırma |
| GET | `/api/network` | Kavşak geometrisi |
| WS | `/ws/simulation` | Canlı veri |

### Örnek: başlatma

```http
POST /api/simulation/start
{
  "scenario_id": "public_transport_heavy",
  "controller_id": "density_based",
  "seed": 43,
  "duration_s": 300,
  "speed": 5,
  "ambulance_priority": false,
  "density": 1.2,
  "passengers": {"car": 1, "bus": 40, "ambulance": 2},
  "controller_params": {"max_green_s": 50}
}
```

```json
{
  "state": "running", "speed": 5.0, "time_s": 0.0, "step": 0, "duration_s": 300.0, "progress": 0.0,
  "config": {
    "scenario_id": "public_transport_heavy", "controller_id": "density_based", "seed": 43,
    "duration_s": 300.0, "ambulance_priority": false, "density": 1.2,
    "passengers": {"car": 1, "bus": 40, "ambulance": 2},
    "controller_params": {"min_green_s": 10.0, "max_green_s": 50.0, "...": "...",
                          "ambulance_priority": {"enabled": false, "...": "..."}},
    "demand_fingerprint": "…"
  },
  "error": null, "started_at": "2026-12-08T21:00:00+03:00", "finished_at": null
}
```

Kullanılamayan bir controller seçilince yanıt `409` ve
`{"error": {"code": "controller_unavailable", ...}}` olur. Bilinmeyen bir
alan gönderilince `422` döner.

## WebSocket: `/ws/simulation`

Her mesaj aynı zarfı kullanır (şema sürümü `"1"`):

```json
{"schema_version": "1", "type": "frame", "sequence": 42, "sent_at": "2026-12-08T21:00:05.120+03:00", "payload": {}}
```

| `type` | Ne zaman | `payload` |
|---|---|---|
| `hello` | Bağlantının ilk mesajı | `{status, frame}`: güncel durum ve son kare (yoksa null) |
| `status` | start, pause, resume, stop, reset, hız değişimi | `{status, event}` |
| `frame` | Koşarken, en fazla 10/s (`max_frame_rate_hz`) | `SimulationFrame` |
| `completed` | Süre doldu | `{status, report}`: son B07 raporu |
| `error` | SUMO veya adım hatası | `{status, message}` |
| `pong` | İstemci `{"type": "ping"}` gönderince | `{}` |

`SimulationFrame` alanları (tamamı gerçek simülasyondan gelir):

- **Zaman ve durum:** `time_s`, `step`, `state`, `speed`.
- **`vehicles[]`:** `id`, `type`, `vehicle_class`, `x`, `y`, `heading_deg`,
  `speed_mps`, `passengers`, `waiting_time_s` (anlık duruş),
  `accumulated_waiting_s` (B07 birikimli), `road_id`, `lane_id`, `approach`.
- **`signal`:** `tls_id`, `mode`, `kind` (green/yellow/all_red),
  `phase_index`, `phase_name`, `state` (12 bağlantılık SUMO durum dizisi),
  `elapsed_s`, `duration_s`, `target_phase_index`, `pending_phase_index`.
- **`approaches`:** Yön başına `vehicle_count`, `passenger_count`,
  `queue_vehicles`, `queue_length_m`, `max_waiting_time_s`.
- **`ambulances[]`:** `id`, `x`, `y`, `approach`, `stage`, `exit_approach`,
  `distance_to_stop_line_m`, `speed_mps`, `waiting_time_s`,
  `priority_active`; ayrıca `priority_vehicle`.
- **`throughput`:** Kavşaktan geçen araç ve yolcu sayıları (toplam ve yön bazlı).
- **`instant`:** Aktif ve duran araç/yolcu sayıları, kuyruk, giriş bekleyen araçlar.
- **`cumulative`:** Giren ve tamamlanan araç/yolcu, birikimli araç/insan
  beklemesi, en uzun bekleme, giriş gecikmesi, yeşil faz değişimleri.

**Akış kontrolü:**

- **Yavaş istemci:** Her istemcinin kuyruğu 32 mesajla sınırlıdır. Dolunca
  en eski mesaj düşer; bellek sınırlı kalır ve yavaş istemci diğerlerini ya
  da simülasyonu yavaşlatmaz.
- **Kopma ve yeniden bağlanma:** Kopan istemci kaldırılır. Yeniden bağlanan
  istemci `hello` ile güncel durumu ve son kareyi alır.
- **`sequence`:** Artan bir sayıdır; aradaki boşluk, mesaj düştüğünü gösterir.

## Kavşak geometrisi: `GET /api/network`

Kaynak, sürüm kontrollü `simulation/networks/basic_intersection.net.xml`
dosyasıdır (ElementTree ile okunur ve önbelleklenir).

- **Koordinatlar:** SUMO ağ koordinatları, metre cinsinden; x doğuya, y
  kuzeye doğru artar. Araç konumları da aynı sistemdedir. Ekranda çizerken
  y eksenini ters çevirin (`screenY = maxY - y`).
- **Açılar:** 0° kuzey (+y), saat yönünde (SUMO kuralı; aracın
  `heading_deg` değeriyle aynı).
- **`bounds`:** Ağ sınırları (`convBoundary`). `net_offset`, SUMO'nun ağa
  uyguladığı kaydırmadır.
- **`edges[]`:**
  - `role`: `approach`, `exit`, `feeder_in` veya `feeder_out`.
  - `direction`: kuzey, güney, doğu veya batı.
  - `lanes[]`: `shape` (çoklu çizgi), `width_m`, `length_m`, `speed_mps`,
    `heading_deg`.
- **`internal_lanes[]`:** Kavşak içindeki dönüş yolları.
- **`junctions[]`:** Düğüm konumu ve çokgen `shape`.
- **`traffic_lights[].signals[]`:** Bağlantı başına `link_index`, giriş
  şeridi, çıkış yolu, `turn` (r/s/l) ve `x,y` (durma çizgisi, yani giriş
  şeridinin sonu). Canlı `signal.state` dizisinin `i`. karakteri
  `link_index = i` olan sinyalin rengidir: `g`/`G` yeşil, `y` sarı, `r`
  kırmızı.

## Frontend entegrasyonu (B10 için)

1. **Başlangıç:** `GET /api/network` ile kavşağı bir kez çiz.
   `GET /api/scenarios` ve `GET /api/controllers` ile formları doldur;
   `available: false` olan controller'ı devre dışı göster ve
   `unavailable_reason`'ı yaz.
2. **Canlı akış:** `/ws/simulation`'a bağlan. İlk `hello` mesajıyla durumu
   kur, `frame` mesajlarıyla araçları ve sinyalleri güncelle. Kopunca
   yeniden bağlan; `hello` mesajı durumu yeniden kurar.
3. **Kontrol:** `start`, `pause`, `resume`, `stop`, `reset` ve `speed`
   HTTP çağrılarıyla yapılır. Sonuçlar ayrıca WebSocket'ten `status`
   mesajı olarak da gelir.
4. **Sonuçlar:** `GET /api/simulation/metrics` (canlı veya son rapor) ile
   `/api/experiments...` uç noktaları.
5. **Tarayıcı kaynakları:** `localhost` ve `127.0.0.1` için varsayılan
   portlar 5173, 3000 ve 8000’dir. CORS, simülasyonu değiştiren REST
   istekleri ve WebSocket aynı kaynak listesini kullanır. Değiştirmek için
   `TRAFFICMIND_CORS_ORIGINS="http://localhost:5173,..."` kullanın.
   Origin başlığı göndermeyen komut satırı istemcileri çalışmaya devam eder.
   Sonuç klasörü `TRAFFICMIND_RESULTS_ROOT` ile değiştirilebilir.

## Sınırlamalar

- **Tek simülasyon:** Aynı anda tek simülasyon çalışır; ilk sürüm için
  tasarım kararıdır.
- **Erişim:** Kimlik doğrulama yoktur; yalnızca yerel kullanım içindir.
- **Kare hızı:** Saniyede en fazla 10 kare gönderilir. Yüksek hızlarda
  aradaki adımlar akışa gönderilmez ama simülasyonda ve metriklerde yer
  alır.
- **Deneyler:** API deney kayıtlarını yalnızca okur; yeni deney başlatma
  servisi yoktur (CLI kullanılır).
- **DQN modları:** Kart, ağırlık veya bağımlılık sorunlarında katalog
  gerekçeyi bildirir ve başlatma `409 controller_unavailable` döndürür.
  Klasik controller'lar model bağımlılığı olmadan çalışır.

## S08 REST ve WebSocket alanları

`/api/controllers` mevcut DQN paketlerinde kompakt `model` bilgisi döndürür.
`/api/simulation/state` ve WebSocket v1 `frame` mesajlarına isteğe bağlı
`policy_decision` ve koşu içi `fairness_interventions` eklendi. Model olayı
karar zamanını, önerilen ve sinyale sunulan aksiyonu, karar anındaki fazı,
hedefi, güvenli geçiş durumunu ve müdahalenin kaynağını taşır. Ambulans
devraldığında öneri boştur. Güncel fiziksel sinyal durumu `signal` alanındadır.

DQN başlatma isteğinde ambulans önceliği belirtilmezse eğitim ayarı olan
açık kullanılır. Açıkça verilen değerler ve klasik controller varsayılanları
korunur. Deney sonuçları ve özetleri `seed` sorgu parametresiyle filtrelenir.
Yüzde farkına yalnız talep parmak izi ve rota özeti eşleşen çiftler girer.
[Model yükleme](rl_integration.md)
