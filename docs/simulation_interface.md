# Simülasyon arayüzü (B08)

`simulation.environment.TrafficSignalEnv`, algoritmadan bağımsız ve RL
uyumlu simülasyon arayüzüdür. Gymnasium, PyTorch gibi bağımlılıkları yoktur.
Mevcut bileşenleri değiştirmeden kullanır:

- `SumoSimulation`: SUMO süreci, etiketli TraCI bağlantısı.
- `SafeSignalController`: minimum yeşil, sarı, all-red ve çakışma kuralları.
- B06 ambulans öncelik katmanı.
- B07 `MetricsCollector`.

## Yaşam döngüsü

```python
from simulation.environment import EnvConfig, TrafficSignalEnv

env = TrafficSignalEnv(EnvConfig(scenario_id="rush_hour", observation_profile="standard_v1"))
observation, info = env.reset(seed=42)      # trafik (talep + SUMO) seed'i
result = env.step(1)                        # bir karar aralığı ilerler
observation = env.get_observation()         # son gözlem
report = env.get_metrics()                  # B07 MetricsReport (o ana kadar)
env.close()                                 # SUMO'yu kapatır; tekrar çağrılabilir
```

| Metot | Dönüş | Açıklama |
|---|---|---|
| `reset(seed=None)` | `(Observation, info: dict)` | Önceki SUMO sürecini kapatır. Simülasyonu, metrikleri, controller durumlarını, ambulans kayıtlarını ve zamanlayıcıları sıfırdan kurar. `seed` verilmezse sırasıyla `EnvConfig.traffic_seed`, ardından senaryonun seed'i kullanılır. Sinyal kontrolü t=0'da güvenlik katmanına geçer. |
| `step(action)` | `StepResult` | Aksiyonu karar anında güvenlik katmanına iletir ve `decision_interval_s` kadar (son adımda daha az) simülasyonu ilerletir. |
| `get_observation()` | `Observation` | Mevcut durumun gözlemi. |
| `get_metrics()` | `MetricsReport` | B07 raporu; formüller docs/metrics.md'dedir. |
| `close()` | – | SUMO'yu güvenle kapatır. `with` bloğu da desteklenir. |

`info` sözlüğü şunları içerir: `scenario_id`, `traffic_seed`, `duration_s`,
`demand_fingerprint`, `planned_vehicles`, `observation_profile`,
`observation_schema_id`, `observation_size`, `action_space_id`,
`decision_interval_s`, `ambulance_priority`.

### Bitiş koşulları

- **`truncated`:** Yapılandırılan simülasyon süresine ulaşıldı (zaman sınırı).
- **`terminated`:** Doğal bitiş. Süre dolmadan planlanan bütün araçlar ağa
  girip çıktı ve giriş bekleyen araç kalmadı.
- Bölüm bitince `step()` `RuntimeError` verir; önce `reset()` çağrılmalıdır.

### Birden fazla ortam

Her ortam kendi SUMO sürecini ve etiketli TraCI bağlantısını kullanır, bu
yüzden aynı Python sürecinde bağımsız ortamlar yan yana çalışabilir
(testlerde iki ortam iç içe adımlanarak doğrulanmıştır). Ortamlar paralel
süreçlerde de çalıştırılabilir.

## Yapılandırma (`EnvConfig`)

| Alan | Varsayılan | Açıklama |
|---|---|---|
| `scenario_id` | `balanced_traffic` | B04 senaryosu |
| `duration_s` | senaryonun süresi | Bölüm süresi (s) |
| `traffic_seed` | senaryonun seed'i | `reset()`'e seed verilmediğinde kullanılır |
| `decision_interval_s` | 5,0 | Karar aralığı (s) |
| `observation_profile` | `standard_v1` | `standard_v1` veya `human_centric_v1` |
| `ambulance_priority` | `None` (kapalı) | `EmergencyPriorityConfig`; kapalıyken ambulanslar yine izlenir |
| `timings` | 10 s / 4 s / 2 s | `SafetyTimings`: minimum yeşil, sarı, all-red |
| `waiting_threshold_s` | 90 | B07 adalet eşiği |
| `invalid_action` | `raise` | `raise` veya `keep` (bkz. aksiyonlar) |
| `scenario_overrides` | `{}` | `with_overrides` argümanları (`density`, `bus_share`, `ambulances`, ...) |
| `output_dir` | `simulation/scenarios/generated` | Üretilen rota dosyalarının yeri |

Aynı senaryo, parametreler ve seed her zaman aynı rota dosyasını üretir
(B04). Aynı seed ile aynı aksiyon dizisi aynı gözlemleri, sinyalleri ve
metrikleri verir (testlerle doğrulanmıştır).

## Gözlem (`Observation`)

| Alan | Tip | Açıklama |
|---|---|---|
| `profile` | str | `standard_v1` / `human_centric_v1` |
| `schema_id` | str | Profil + özellik adları, birimleri ve ölçeklerinin hash'i |
| `time_s` | float | Simülasyon zamanı |
| `values` | tuple[float] | Ham değerler (aşağıdaki birimlerle) |
| `normalized` | tuple[float] | `clip(değer / ölçek, 0, 1)`; modele bu verilir |

- **Veri tipi:** `float32` olarak saklanmalıdır (`np.asarray(obs.normalized, dtype=np.float32)`).
- **Boyut:** `standard_v1` 36, `human_centric_v1` 44.
- **Şema kimlikleri:** `standard_v1:0596199b0360`, `human_centric_v1:afb8dc31d8f7`.
- **Normalizasyon:** Sabit ölçekler kullanılır; öğrenilmez, eğitimde ve
  değerlendirmede aynıdır. Ölçekleri veya sırayı değiştirmek yeni bir profil
  sürümü gerektirir.
- **Eksik değerler:** NaN üretilmez. Boş yönde değerler 0'dır. Giriş yolunda
  ambulans yoksa mesafe 0 ve `ambulance.distance_missing = 1` olur.
- **Yönler:** Sıra her zaman kuzey, güney, doğu, batı. Önce özellik, sonra yön
  gelir; örneğin 0–3 araç sayıları, 4–7 kuyruk sayıları.
- **Bekleme kaynağı:** Bekleme değerleri B07'nin birikimli beklemesidir
  (araç başına, 0,1 m/s altında geçen süre), SUMO'nun anlık bekleme süresi
  değildir.
- **Faz grubu:** Faz grubu bayrağı, gösterilen veya sarı/all-red ile
  boşaltılan yeşil grubu belirtir.

### Profiller arasındaki fark

- **`standard_v1` (Standard DQN):** Yalnızca araç odaklı 36 temel özellik.
  Yolcu sayısı ve insan ağırlıklı değer içermez.
- **`human_centric_v1` (Human-Centric DQN):** Aynı 36 özellik **aynı
  indekslerde**, ardından 8 insan özelliği: yön başına yolcu sayısı ve yolcu
  ağırlıklı birikimli bekleme.

| # | Özellik | Birim | Ölçek | Profil |
|---|---|---|---|---|
| 0 | `north.vehicle_count` | vehicles | 60 | her ikisi |
| 1 | `south.vehicle_count` | vehicles | 60 | her ikisi |
| 2 | `east.vehicle_count` | vehicles | 60 | her ikisi |
| 3 | `west.vehicle_count` | vehicles | 60 | her ikisi |
| 4 | `north.queue_vehicles` | vehicles | 60 | her ikisi |
| 5 | `south.queue_vehicles` | vehicles | 60 | her ikisi |
| 6 | `east.queue_vehicles` | vehicles | 60 | her ikisi |
| 7 | `west.queue_vehicles` | vehicles | 60 | her ikisi |
| 8 | `north.queue_length_m` | m | 150 | her ikisi |
| 9 | `south.queue_length_m` | m | 150 | her ikisi |
| 10 | `east.queue_length_m` | m | 150 | her ikisi |
| 11 | `west.queue_length_m` | m | 150 | her ikisi |
| 12 | `north.vehicle_waiting_s` | vehicle·s | 3000 | her ikisi |
| 13 | `south.vehicle_waiting_s` | vehicle·s | 3000 | her ikisi |
| 14 | `east.vehicle_waiting_s` | vehicle·s | 3000 | her ikisi |
| 15 | `west.vehicle_waiting_s` | vehicle·s | 3000 | her ikisi |
| 16 | `north.max_vehicle_waiting_s` | s | 300 | her ikisi |
| 17 | `south.max_vehicle_waiting_s` | s | 300 | her ikisi |
| 18 | `east.max_vehicle_waiting_s` | s | 300 | her ikisi |
| 19 | `west.max_vehicle_waiting_s` | s | 300 | her ikisi |
| 20 | `signal.group_north_south` | flag | 1 | her ikisi |
| 21 | `signal.group_east_west` | flag | 1 | her ikisi |
| 22 | `signal.kind_green` | flag | 1 | her ikisi |
| 23 | `signal.kind_yellow` | flag | 1 | her ikisi |
| 24 | `signal.kind_all_red` | flag | 1 | her ikisi |
| 25 | `signal.stage_elapsed_s` | s | 120 | her ikisi |
| 26 | `signal.min_green_reached` | flag | 1 | her ikisi |
| 27 | `signal.switch_pending` | flag | 1 | her ikisi |
| 28 | `ambulance.present` | flag | 1 | her ikisi |
| 29 | `ambulance.approach_north` | flag | 1 | her ikisi |
| 30 | `ambulance.approach_south` | flag | 1 | her ikisi |
| 31 | `ambulance.approach_east` | flag | 1 | her ikisi |
| 32 | `ambulance.approach_west` | flag | 1 | her ikisi |
| 33 | `ambulance.distance_to_stop_line_m` | m | 150 | her ikisi |
| 34 | `ambulance.distance_missing` | flag | 1 | her ikisi |
| 35 | `ambulance.priority_active` | flag | 1 | her ikisi |
| 36 | `north.passenger_count` | persons | 600 | yalnız human_centric_v1 |
| 37 | `south.passenger_count` | persons | 600 | yalnız human_centric_v1 |
| 38 | `east.passenger_count` | persons | 600 | yalnız human_centric_v1 |
| 39 | `west.passenger_count` | persons | 600 | yalnız human_centric_v1 |
| 40 | `north.person_waiting_s` | person·s | 30000 | yalnız human_centric_v1 |
| 41 | `south.person_waiting_s` | person·s | 30000 | yalnız human_centric_v1 |
| 42 | `east.person_waiting_s` | person·s | 30000 | yalnız human_centric_v1 |
| 43 | `west.person_waiting_s` | person·s | 30000 | yalnız human_centric_v1 |

Özellik açıklamalarının tamamı `schema.describe()` ile alınabilir. Tablo bu
çıktıdan üretilmiştir.

## Aksiyon

Aksiyon alanı sabit ve sürümlüdür: `ACTION_SPACE_ID = "two_phase_v1"`,
`Discrete(3)`.

| id | Ad | Anlamı |
|---|---|---|
| 0 | `keep` | Mevcut yeşili korur. Minimum yeşili bekleyen (kuyruktaki) bir geçişi iptal eder. Başlamış sarı/all-red geçişi her zaman tamamlanır; geçiş sırasında talep gönderilmez. |
| 1 | `north_south_green` | Kuzey-güney yeşilini talep eder. |
| 2 | `east_west_green` | Doğu-batı yeşilini talep eder. |

- **Güvenlik:** Aksiyonlar TraCI'ye doğrudan uygulanmaz; yalnızca
  `SafeSignalController.request_phase` üzerinden **talep** edilir.
  - Minimum yeşil dolmamışsa talep kuyruğa alınır (`queued`).
  - Geçiş sürüyorsa hedef değiştirilir (`redirected`).
  - Her yeşil, sarı (4 s) ve all-red (2 s) sonrasında gelir.
  - Çakışan akışlara aynı anda yeşil verilemez.
- **Geçersiz aksiyon:** 0–2 dışındaki değerler, `bool`, `str`, `float` ve
  `None` geçersizdir.
  - `invalid_action="raise"` (varsayılan): `InvalidActionError` verir ve
    simülasyon ilerlemez.
  - `invalid_action="keep"`: aksiyon `keep` olarak uygulanır ve metadata'da
    `action_valid=False` görünür.
- **Ambulans önceliği:** Öncelik aktifken ambulansın fazı istenir. Ajanın
  aksiyonu bu aralıkta düşürülür, sonradan uygulanmaz.

## Karar aralığı

Varsayılan değer **5 s**'dir (`decision_interval_s`). Aksiyon, aralığın ilk
simülasyon adımında iletilir. Sonraki adımlarda yeni talep yapılmaz; güvenlik
katmanı kuyruktaki geçişi zamanı gelince kendisi başlatır, ambulans katmanı
da her adımda güncellenir. Bölüm süresi aralığın katı değilse son aralık
kısalır.

## Step sonucu (`StepResult`)

| Alan | Açıklama |
|---|---|
| `observation` | Aralığın sonundaki gözlem |
| `signals` | `RewardSignals`: ödül hesabı için ham veriler (bkz. docs/ai_integration.md) |
| `terminated`, `truncated` | Bitiş koşulları |
| `info` | `StepMetadata` |

### Step metadata (`StepMetadata`)

| Alan | Açıklama |
|---|---|
| `time_s`, `steps_advanced` | Aralık sonundaki zaman ve ilerlenen SUMO adımı sayısı |
| `requested_action`, `action_valid` | Ajanın gönderdiği ham değer ve geçerli olup olmadığı |
| `applied_action`, `applied_action_name` | Karar anında güvenlik katmanına gerçekten iletilen aksiyon (ambulans önceliği o an aktifse ambulansın fazı) |
| `requested_phase`, `request_status` | İletilen faz ve güvenlik katmanının cevabı: `already_active`, `queued`, `transition_started`, `redirected`, `rejected` |
| `emergency_override` | Ambulans önceliği aralığın herhangi bir anında kontrolü aldı |
| `emergency_override_at_decision` | Öncelik karar anında aktifti (`applied_action` ajanınkinden farklı olabilir) |
| `emergency_vehicle` | Öncelikteki ambulans (yoksa `None`) |
| `signal_before`, `signal_after` | `kind`, `phase`, `elapsed_s`, `pending_phase_index`, `target_phase_index` |

## Güvenlik kuralları (özet)

1. Faz değişikliğinin tek yolu `SafeSignalController.request_phase`'tir.
   Uygulanan her durum, ağın `foes` matrisinden türetilen çakışma
   denetiminden geçer (B03).
2. Minimum yeşil 10 s, sarı 4 s, all-red 2 s. Ayarlanabilir ama 5/3/1 s'nin
   altına inilemez.
3. Ambulans önceliği de aynı yolu kullanır ve bu kuralları aşamaz (B06).
4. Aynı kurallar klasik controller'lar, ortam ve ileride öğrenilmiş
   politikalar için geçerlidir.
