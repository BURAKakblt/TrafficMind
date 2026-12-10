# TrafficMind Gymnasium ortamı

`TrafficMindGymEnv`, Gymnasium’un `Env` arayüzünü TrafficMind’in `TrafficSignalEnv` sınıfına bağlar. SUMO sürecini, TraCI bağlantısını, gözlem oluşturmayı, güvenli faz geçişlerini ve B07 metriklerini simülasyon katmanı yönetir. Adaptör gözlemi NumPy dizisine dönüştürür, Gymnasium aksiyonlarını doğrular ve her adımın ödülünü kendisine verilen fonksiyondan alır. Gymnasium ve SB3, [RL bağımlılıkları](../requirements-rl.txt) üzerinden kurulur.

## Gözlem ve aksiyon uzayları

| Profil | Gymnasium uzayı | İçerik |
|---|---|---|
| `standard_v1` | `Box(0, 1, (36,), float32)` | Yönlere göre araç, kuyruk ve bekleme bilgisi, sinyal durumu ve ambulans bilgisi |
| `human_centric_v1` | `Box(0, 1, (44,), float32)` | Aynı sıradaki 36 özellik ve her yön için yolcu sayısı ile yolcu ağırlıklı beklemeye ait 8 özellik |

Eğitimde `TrafficSignalEnv` ve canlı çalıştırmada `LearnedPolicyController`, aynı `build_observation` fonksiyonunu ve sürümlü şemaları kullanır. Özellik sırası, normalizasyon ölçekleri ve şema kimlikleri [simülasyon arayüzünde](simulation_interface.md) tanımlıdır.

`two_phase_v1` aksiyon uzayı `Discrete(3)` olarak sunulur.

| Aksiyon | Etki |
|---|---|
| 0 | Mevcut yeşili korur. Minimum yeşil süresini bekleyen talebi iptal edebilir. Başlamış sarı veya tüm-kırmızı aşamada yeni faz talebi göndermez. |
| 1 | Kuzey–Güney yeşilini talep eder. |
| 2 | Doğu–Batı yeşilini talep eder. |

Python ve NumPy tamsayıları kabul edilir. Boolean değerler, kesirli değerler, `1.0` gibi kayan noktalı değerler ve 0–2 dışı tamsayılar `InvalidActionError` üretir. Girdi reddedildiğinde simülasyon ilerlemez. Bütün faz talepleri minimum yeşil, sarı ve tüm-kırmızı sürelerini uygulayan güvenlik katmanından geçer.

## Yapılandırma ve bölüm yaşam döngüsü

- `EnvConfig` ile senaryo, süre, karar aralığı, gözlem profili ve ambulans önceliği seçilir. Varsayılan karar aralığı 5 simülasyon saniyesidir. İsteğe bağlı senaryo parametreleri `scenario_overrides` üzerinden mevcut senaryo kaydına iletilir.
- `reset(seed=None, options=None)` önceki SUMO sürecini kapatıp yeni bölüm başlatır ve `(observation, info)` döndürür. `info` senaryo, trafik seed’i, talep parmak izi, planlanan araç sayısı, gözlem/aksiyon kimlikleri ve karar aralığını içerir.
- `step(action)` bir karar aralığını ilerletir ve `(observation, reward, terminated, truncated, info)` döndürür. Son aralık bölüm bitişine göre kısalabilir. `decision_time_s` kararın zamanını, `time_s` aralık sonunu gösterir. İstenen ve uygulanan aksiyon, faz talebi, güvenlik cevabı ve ambulans müdahalesi `info` içindedir. Uygulanan aksiyon güvenlik katmanına gönderilen talebi ifade eder. Işığın o anda hangi aşamada olduğunu `signal_before` ve `signal_after` gösterir.
- Planlanan bütün araçlar ağa girip ayrıldığında ve girişte bekleyen kalmadığında doğal sonlanma `terminated=True` verir. Doğal sonlanma gerçekleşmeden simülasyon süresi dolduğunda `truncated=True` döner. Yeni adım için tekrar `reset()` gerekir.
- `get_metrics()` açık bölümün güncel veya son B07 raporunu döndürür. Son adımın `info["metrics"]` alanında raporun sözlük biçimi de bulunur. Ara adımlarda tam rapor isteğe bağlı üretilir. `close()` tekrar çağrılabilir. Bağlam yöneticisi bölüm sonrasında SUMO’yu kapatır. Çalıştırma veya ödül hesaplama hatası ortamı kapatır ve hatayı çağırana iletir.

### Seed yönetimi

`reset(seed=n)` Gymnasium RNG’sini ayarlar. Trafik seed’i için açıkça verilen `options={"traffic_seed": t}` önceliklidir. Bu seçenek yoksa `seed=n` aynı zamanda trafik seed’i olarak kullanılır. İkisi de verilmezse `EnvConfig.traffic_seed` ve senaryo varsayılanları geçerlidir. `traffic_seed=None` açıkça verildiğinde trafik seçimi yapılandırmaya bırakılır. Tekrarlanabilir rastgele aksiyon örneklemesi için `env.action_space.seed(...)` ayrıca çağrılabilir.

## Ödül arayüzü ve kullanım

Kurucuya `reward_fn=...` ile `RewardSignals` alan bir fonksiyon verilir. Fonksiyon her başarılı adımda bir kez çağrılır ve sonlu bir sayı veya `RewardBreakdown` döndürür. İkinci durumda Gymnasium ödülü sayı olarak, bileşenleri `info["reward_components"]` altında verir. Ham sinyaller `info["reward_signals"]` sözlüğünde bulunur. [Ödül tasarımı](reward_design.md)

Aşağıdaki sıfır ödül yalnızca ortamı çalıştırmak için kullanılan bir örnektir.

```python
from reinforcement_learning.environments.gym_env import TrafficMindGymEnv
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.environment import EnvConfig, RewardSignals


def smoke_reward(signals: RewardSignals) -> float:
    return 0.0


config = EnvConfig(
    scenario_id="ambulance_emergency",
    observation_profile="human_centric_v1",
    duration_s=220,
    decision_interval_s=5,
    ambulance_priority=EmergencyPriorityConfig(enabled=True),
)

with TrafficMindGymEnv(config, reward_fn=smoke_reward) as env:
    observation, reset_info = env.reset(seed=17, options={"traffic_seed": 1001})
    env.action_space.seed(17)
    while True:
        observation, reward, terminated, truncated, info = env.step(env.action_space.sample())
        if terminated or truncated:
            print(info["metrics"]["waiting"])
            break
```

## Ambulans önceliği ve canlı çalışma eşdeğerliği

Ambulans önceliği `EnvConfig.ambulance_priority` aracılığıyla etkinleştirilir. `None` veya `EmergencyPriorityConfig(enabled=False)` kullanıldığında ambulans trafiği ve metrikleri izlenmeye devam eder. Öncelik aktifken ambulansın faz isteği, normal aksiyonun yerine güvenlik katmanına iletilir.

Eğitim ve canlı çalıştırma aynı karar takvimini kullanır. Ambulans bir karar anında kontrolü almışsa o karar atlanır. Gymnasium adımında ajanın gönderdiği aksiyon metadata’da kalır. Canlı controller bu anda politika tahmini çağırmaz. Ambulans önceliği iki karar anı arasında biterse canlı controller sıradaki planlı karar anında tahmin üretir. Düzeltme öncesinde, seed 42 ile yapılan regresyon koşusunda canlı controller 66. saniyede, Gymnasium 70. saniyede karar veriyordu.

Regresyon senaryosunda aynı seed, talep ve zamana göre aksiyon üreten betikli politika kullanıldı. Testler iki gözlem profilinde, öncelik açık ve kapalıyken politika çağrı zamanlarını, karar gözlemlerini, istenen/uygulanan aksiyonları, her SUMO adımındaki sinyal durumunu ve çalışma süresi dışındaki B07 metriklerini karşılaştırır.

## Test ve sınırlamalar

10 Aralık 2026’da macOS ARM64 ve SUMO 1.29.0 ile **17 S03 testi** başarılı oldu. İki profil de Gymnasium ve Stable-Baselines3 denetimlerinden geçti. Dört eşdeğerlik koşusunun tümünde karşılaştırılan kararlar, sinyal durumları ve metrikler eşleşti. Öncelik açıkken canlı politika, düzeltme sonrasında Gymnasium ile birlikte 70. saniyede karar vermeye devam etti.

Tam Python regresyon paketi **109 başarılı, 1 atlanan ve 95 başarılı alt test** ile 108,06 saniyede tamamlandı. Mevcut XQuartz GUI kontrolü atlandı. Starlette’in mevcut `httpx` kullanımına ilişkin uyarısı devam ediyor. Testlerden sonra proje sanal ortamından başlatılmış açık SUMO süreci bulunmadı.

```bash
.venv/bin/python -m pytest -q tests/test_s03_gym_environment.py
.venv/bin/python -m pytest -q
```

- Adaptör headless çalışır. `render_mode=None` kullanılır ve `render()` kare üretmez. Kavşağın görsel sunumu mevcut React uygulamasındadır.
- Sinyal ve trafik zamanı SUMO’nun 1 saniyelik adımlarında ilerler. Kesirli karar aralıkları sonraki SUMO adımında karşılanır.
- Doğal sonlanma Gymnasium bölümünü erken bitirebilir. Canlı oturumun ve deney çalıştırıcısının süre yönetimi mevcut sabit süreli davranışını kullanır. Eşdeğerlik karşılaştırması aynı simülasyon zamanına kadar yapılır.
- İki profil ve üç aksiyon bu deponun kavşak ve faz şemasına bağlıdır. Senaryo ve seed değerlerini farklı bölümlere dağıtmak eğitim kodunun sorumluluğundadır.
