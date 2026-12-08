# Yapay zekâ entegrasyonu (B08)

Bu belge, Standard DQN ve Human-Centric DQN'in mevcut sistem yeniden
yazılmadan geliştirilip bağlanması içindir. Simülasyon tarafı hazırdır.
DQN, ödül fonksiyonu, eğitim ve model yükleyici Sude'nin sorumluluğundadır;
bu depoda bunlar için bilerek **hiçbir uygulama yoktur**. Arayüzün ayrıntıları
[simulation_interface.md](simulation_interface.md), metrik formülleri
[metrics.md](metrics.md) dosyasındadır.

## Klasörler

| Klasör | Sahibi | Amaç |
|---|---|---|
| `reinforcement_learning/environments/` | Sude | `TrafficSignalEnv` için Gymnasium sarmalayıcısı |
| `reinforcement_learning/rewards/` | Sude | `RewardSignals`'tan ödül hesaplayan fonksiyonlar |
| `reinforcement_learning/agents/` | Sude | DQN ağları, `PolicyModel`/`ModelLoader` uygulamaları, controller kaydı |
| `reinforcement_learning/training/` | Sude | Eğitim döngüleri ve betikleri |
| `models/<controller_id>/<koşu_adı>/` | Sude | Eğitilmiş model dosyası + `model_card.json` (ağırlık dosyaları Git dışıdır) |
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

Gymnasium bu projede kurulu değildir; Sude kendi ortamında kurar. Aşağıdaki
sarmalayıcı açıklama amaçlıdır: ödülü kendisi tanımlamaz, ödül fonksiyonunu
dışarıdan alır.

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
Ağırlık veya ödül formülü **tanımlanmamıştır**.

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

## Controller'ı kayıt sistemine ekleme

`standard_dqn` ve `human_centric_dqn` kayıtlıdır ama `available=False`
durumundadır. Seçildiklerinde `ControllerUnavailableError` verirler; asla
gizlice klasik bir controller çalıştırılmaz. Eğitimden sonra Sude kendi
kaydını yapar:

```python
# reinforcement_learning/agents/registration.py  (örnek, Sude'nin alanı)
from simulation.controllers.learned import LearnedControllerConfig, LearnedPolicyController
from simulation.controllers.registry import ControllerSpec, register_controller

from reinforcement_learning.agents.loader import TorchDQNLoader   # Sude'nin ModelLoader'ı


class StandardDQNController(LearnedPolicyController):
    controller_id = "standard_dqn"
    expected_profile = "standard_v1"


def _factory(config: LearnedControllerConfig) -> StandardDQNController:
    if not config.model_dir:
        raise ValueError("standard_dqn needs model_dir")
    return StandardDQNController.from_directory(config.model_dir, TorchDQNLoader(), config.decision_interval_s)


register_controller(ControllerSpec(
    "standard_dqn", "Standard DQN", "Araç odaklı DQN (standard_v1).",
    LearnedControllerConfig, _factory,
), replace=True)
```

> **Önemli:** Bu kısa örnekte `model_dir` varsayılanı boştur. Böyle
> kaydedilen bir DQN arayüzde aktif görünür ama "Başlat" 422 hatası verir.
> Varsayılan bir model klasörü tanımlayan config sınıfı, göreli yolların
> proje köküne göre çözülmesi ve `models/` dışının reddedilmesi için
> [handoff.md](handoff.md#8-s08--controller-kaydına-entegrasyon)
> içindeki tam örneği kullanın. Bu örnek çalıştırılarak doğrulanmıştır.

Bu modül `TRAFFICMIND_CONTROLLER_MODULES` ortam değişkenine (virgülle
ayrılmış) ya da deney CLI'ındaki `--controller-module` seçeneğine
verilmelidir. Windows PowerShell'de:
`$env:TRAFFICMIND_CONTROLLER_MODULES = "reinforcement_learning.agents.registration"`. Bu sayede kayıt, deneylerin çalıştığı alt süreçlerde de
geçerli olur:

```bash
TRAFFICMIND_CONTROLLER_MODULES=reinforcement_learning.agents.registration \
  .venv/bin/python -m simulation.run_simulation --scenario rush_hour \
  --controller standard_dqn --controller-param model_dir=models/standard_dqn/run1

.venv/bin/python -m experiments.run_experiments \
  --controller-module reinforcement_learning.agents.registration \
  --scenarios balanced_traffic public_transport_heavy rush_hour \
  --controllers fixed_time density_based standard_dqn human_centric_dqn \
  --controller-param standard_dqn:model_dir=models/standard_dqn/run1 \
  --controller-param human_centric_dqn:model_dir=models/human_centric_dqn/run1 \
  --seeds 42 43 44 45 46 --duration 300 --training-seed 1
```

## Modeli eğitimden sonra bağlama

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

**Güvenlik:** `model_dir` HTTP isteğinden gelebilir. Yükleyici yalnızca
`models/` altındaki, kendi eğittiğiniz dosyaları yüklemelidir. PyTorch
için `torch.load(..., weights_only=True)` kullanın; SB3 `.zip` dosyaları
pickle içerir.

## Mevcut sınırlamalar

- **Bağımlılıklar:** PyTorch, Gymnasium ve Stable-Baselines3 kurulu değildir;
  gerçek bir model yükleyici yoktur.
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
