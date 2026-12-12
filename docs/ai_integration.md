# Yapay zekâ entegrasyonu

Standard DQN ve Human-Centric DQN, S08 aşamasında mevcut B08 sözleşmesiyle
kayıt sistemine bağlandı. Canlı uygulama, CLI ve deney alt süreçleri aynı
model yükleyicisini kullanır. Çalıştırma ve hata ayıklama adımları
[RL entegrasyonu](rl_integration.md) belgesinde yer alır.

## Klasörler

| Klasör | Sahibi | Amaç |
|---|---|---|
| `reinforcement_learning/environments/` | Sude | `TrafficSignalEnv` için Gymnasium sarmalayıcısı |
| `reinforcement_learning/rewards/` | Sude | `RewardSignals`'tan ödül hesaplayan fonksiyonlar |
| `reinforcement_learning/agents/` | Sude | DQN ağları, `PolicyModel`/`ModelLoader` uygulamaları, controller kaydı |
| `reinforcement_learning/training/` | Sude | Eğitim döngüleri ve betikleri |
| `models/<controller_id>/<koşu_adı>/` | Sude | Ağırlık dosyası ve `model_card.json`. İncelenmiş iki nihai paket sürüm kontrolündedir. |
| `simulation/environment/` | Burak | Ortam, gözlem şeması, aksiyon alanı, ödül sinyalleri |
| `simulation/controllers/learned.py` | Burak | Model sözleşmesi ve inference controller'ı |

## Kullanılacak sınıflar

| Sınıf / fonksiyon | Modül | Kullanım |
|---|---|---|
| `TrafficSignalEnv`, `EnvConfig` | `simulation.environment` | `reset(seed)`, `step(action)`, `get_observation()`, `get_metrics()`, `close()` |
| `Observation`, `STANDARD_V1`, `HUMAN_CENTRIC_V1`, `get_schema` | `simulation.environment` | Sabit sıralı gözlem; `normalized` modele verilir |
| `Action`, `ActionSpace`, `ACTION_SPACE_ID` | `simulation.environment` | 0 `keep`, 1 `north_south_green`, 2 `east_west_green` |
| `StepResult`, `StepMetadata`, `RewardSignals` | `simulation.environment` | Adım çıktısı, metadata, ödül verileri |
| `ModelCard`, `PolicyModel`, `ModelLoader`, `LearnedPolicyController`, `LearnedControllerConfig` | `simulation.controllers.learned` | Model sözleşmesi ve inference |
| `register_controller`, `ControllerSpec`, `create_controller`, `describe_controllers` | `simulation.controllers.registry` | Controller kaydı |

## Gymnasium ortamını bağlama

Gymnasium, `requirements-rl.txt` ile kurulur. Mevcut sarmalayıcı
`reinforcement_learning/environments/gym_env.py` dosyasındadır. Aşağıdaki
örnek ortam ile ödülün nasıl bağlandığını gösterir.

```python
# reinforcement_learning/environments/gym_env.py  (örnek, Sude'nin alanı)
import gymnasium as gym
import numpy as np

from simulation.environment import ActionSpace, EnvConfig, TrafficSignalEnv, get_schema


class TrafficMindGymEnv(gym.Env):
    def __init__(self, config: EnvConfig, reward_fn):
        self.env = TrafficSignalEnv(config)
        self.reward_fn = reward_fn                      # RewardSignals -> float (Sude tanımlar)
        size = get_schema(config.observation_profile).size
        self.observation_space = gym.spaces.Box(0.0, 1.0, shape=(size,), dtype=np.float32)
        self.action_space = gym.spaces.Discrete(ActionSpace().n)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)                        # ajanın RNG'si
        traffic_seed = (options or {}).get("traffic_seed", seed)
        observation, info = self.env.reset(seed=traffic_seed)
        return np.asarray(observation.normalized, dtype=np.float32), info

    def step(self, action):
        result = self.env.step(int(action))
        reward = self.reward_fn(result.signals)
        observation = np.asarray(result.observation.normalized, dtype=np.float32)
        return observation, reward, result.terminated, result.truncated, result.info.to_dict()

    def close(self):
        self.env.close()
```

**Seed'ler:**

- **Trafik seed'i** (`env.reset(seed=...)`): Talebi ve SUMO'yu belirler.
  Aynı seed aynı rota dosyasını verir.
- **Eğitim seed'i:** Ajanın ve ağın rastgeleliği içindir; Sude'nin eğitim
  kodunda tutulur.

İkisini ayrı tutmak, değerlendirmede eğitimde görülmemiş trafik seed'leri
kullanmayı sağlar. Deney sistemi eğitim seed'ini `--training-seed` ile
kaydeder.

**Profil seçimi:**

- Standard DQN: `observation_profile="standard_v1"` (36 özellik, yolcu bilgisi yok).
- Human-Centric DQN: `observation_profile="human_centric_v1"` (44 özellik).
- İlk 36 özellik iki profilde de aynıdır.

## Ödül için sağlanan veriler (`RewardSignals`)

Her `step()` sonunda, son karar aralığına ait değerler sağlanır. Hepsi B07
`MetricsCollector`'dan gelir ve docs/metrics.md ile aynı formülleri kullanır.
Uygulanan ödül ağırlıkları [ödül tasarımında](reward_design.md) açıklanır.

| Alan | Birim | Anlamı |
|---|---|---|
| `interval_s` | s | Aralığın süresi (son aralıkta kısa olabilir) |
| `vehicle_waiting_delta_s` | araç·s | Birikimli araç beklemesindeki artış |
| `person_waiting_delta_s` | kişi·s | Birikimli insan beklemesindeki artış (yolcu ağırlıklı) |
| `queue_vehicles_total`, `queue_vehicles_by_approach`, `queue_length_m_by_approach` | araç, m | Aralık sonundaki kuyruklar |
| `crossed_vehicles_delta`, `crossed_passengers_delta` | araç, kişi | Kavşağı geçenlerdeki artış |
| `completed_vehicles_delta`, `completed_passengers_delta` | araç, kişi | Rotasını tamamlayanlardaki artış |
| `max_active_vehicle_waiting_s` | s | Ağdaki araçlar arasında en büyük birikimli bekleme |
| `max_vehicle_waiting_s` | s | Bölüm boyunca görülen en büyük bireysel bekleme |
| `blocked_vehicles_now` | araç | Giriş yolu dolu olduğu için ağa giremeyen araçlar |
| `blocked_vehicle_seconds_delta`, `blocked_person_seconds_delta` | araç·s, kişi·s | Giriş gecikmesindeki artış |
| `inserted_depart_delay_delta_s` | s | Aralıkta giren araçların SUMO kalkış gecikmeleri toplamı |
| `green_switches`, `phase_changed` | adet, bool | Aralıktaki yeşil faz değişiklikleri |
| `emergency_priority_active`, `emergency_vehicle`, `emergency_override` | – | Ambulans öncelik durumu |

Bölüm boyunca `*_delta` değerlerinin toplamı, `env.get_metrics()`
raporundaki toplamlara eşittir (testlerle doğrulanmıştır). Standard DQN'in
araç odaklı kalması için ödülünde `person_*` ve `*_passengers_*` alanlarının
kullanılmaması beklenir. Bu, gözlemde zaten zorunludur; ödül tarafında
Sude'nin tasarım kararıdır.

## Yerleşik DQN kaydı

`standard_dqn` ve `human_centric_dqn` varsayılan registry’den yüklenir.
`reinforcement_learning.agents.inference` kartı, şemayı, 5 s aralığı,
CPU cihazını, ödülü ve adaleti doğrular. Yükleyici, incelemesi tamamlanan
iki ZIP için kodda tutulan SHA-256 değerlerini ayrı bir güven kaynağı olarak
kullanır ve eşleşen baytları SB3’e geçirir. İsteklerin herhangi bir yerel
ZIP’i seçmesine izin verilmez.

`TRAFFICMIND_CONTROLLER_MODULES` özel geliştirici eklentileri için
korunur. İki yerleşik model için ortam değişkeni veya ek kayıt gerekmez.

```bash
.venv/bin/python -m simulation.run_simulation --scenario rush_hour \
  --controller standard_dqn --seed 610 --ambulance-priority
```

## Özel controller eklentisi için örnek kart

1. **Model dosyasını kaydet:** Örneğin `models/standard_dqn/run1/model.pt`.
2. **`ModelCard` yaz:** Aynı klasöre `model_card.json`:
   ```python
   from simulation.controllers.learned import ModelCard
   from simulation.environment import ACTION_SPACE_ID, STANDARD_V1

   ModelCard(
       controller_id="standard_dqn", algorithm="dqn", observation_profile="standard_v1",
       observation_schema_id=STANDARD_V1.schema_id, action_space_id=ACTION_SPACE_ID,
       model_file="model.pt", framework="pytorch", decision_interval_s=5.0,
       training={"training_seed": 1, "traffic_seeds": [0, 1, 2], "scenarios": ["rush_hour"], "episodes": 500},
   ).save("models/standard_dqn/run1")
   ```
3. **`ModelLoader` uygula:** `load(card, path) -> PolicyModel`. Dönen
   nesnenin `predict(normalized_observation) -> int` metodu greedy ve
   deterministik bir aksiyon (0–2) vermelidir.
4. **Controller'ı kaydet:** Yukarıdaki gibi; `LearnedPolicyController`'dan
   türetilir ve `expected_profile` sabitlenir.

**Eğitim ve inference ayrımı:**

- Eğitim yalnızca Sude'nin kodunda, `TrafficSignalEnv` üzerinden yapılır.
- `LearnedPolicyController` yalnızca inference yapar: her
  `decision_interval_s`'de gözlemi ortamla **aynı** fonksiyonla
  (`build_observation`) kurar, `predict` çağırır ve aksiyonu güvenlik
  katmanına talep olarak iletir.
- Deney sistemi, ortamla aynı talep, seed, süre, metrik formülleri, güvenlik
  kuralları ve ambulans öncelik ayarlarını kullanır. Aynı aksiyon dizisinin
  iki yolda da aynı metrikleri verdiği testle doğrulanmıştır.

### Hata davranışı

| Durum | Hata |
|---|---|
| Klasör veya `model_card.json` yok | `ModelNotFoundError` |
| Kart geçersiz JSON ya da zorunlu alan eksik | `ModelCompatibilityError` |
| Profil, `schema_id`, `action_space_id` veya karar aralığı uyuşmuyor | `ModelCompatibilityError` (farklar listelenir) |
| Model dosyası yok | `ModelNotFoundError` |
| Loader yok (varsayılan `UnavailableLoader`) | `ModelLoaderUnavailableError` |
| Model 0–2 dışında aksiyon döndürüyor | `InvalidActionError` |
| Kullanılamayan controller seçildi | `ControllerUnavailableError`; deneyde koşu `failed` kaydedilir ve istatistiklere girmez |

Web API bu hataları tek tip hata gövdesiyle döndürür:

| Hata | API cevabı |
|---|---|
| `ModelNotFoundError`, `ModelLoaderUnavailableError` | 409 `controller_unavailable` |
| `ModelCompatibilityError` ve diğer `ValueError`'lar | 422 `invalid_request` |
| `InvalidActionError` (koşu sırasında) | Koşu `error` durumuna geçer |

SB3 arşivleri serileştirilmiş Python içeriği taşıyabilir. Yerleşik yükleyici
yalnız sabitlenmiş nihai dizin ve ZIP özetlerini kabul eder. Yeni bir paket
için inceleme ve açık kod güncellemesi gerekir.

## Mevcut sınırlamalar

- **Bağımlılıklar:** RL bağımlılıkları isteğe bağlıdır. Eksik olduklarında klasik controller’lar çalışır.
- **numpy importu:** TraCI importu sırasında SUMO'nun isteğe bağlı numpy
  kullanımı kapatılır (`simulation/run_simulation._import_traci`). Bu
  önlem, proje eskiden iCloud ile eşitlenen bir klasördeyken yer tutucu
  dosyalar yüzünden oluşan takılmalar için eklenmişti. Kendi kodunuzda
  numpy normal kullanılabilir. Projeyi bulutla eşitlenen klasörlerin
  dışında tutun.
- **Kapsam:** Aksiyon alanı yalnızca bu iki faz gruplu kavşak içindir
  (`two_phase_v1`). Farklı bir kavşak yeni bir aksiyon alanı ve gözlem
  profili sürümü gerektirir.
- **Yolcu sayıları:** Gözlemdeki yolcu sayıları vType başına sabit
  varsayımlardır (otomobil 1, otobüs 40, ambulans 2).
- **Hız:** Ortam SUMO'yu TraCI ile adım adım sürdüğü için 300 s'lik bir bölüm
  yaklaşık 1–3 s sürer. Uzun eğitimlerde birden fazla ortamın paralel
  süreçlerde çalıştırılması gerekebilir.
