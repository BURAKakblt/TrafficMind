# TrafficMind devir belgesi: kurulumdan DQN entegrasyonuna

Bu belge tarihsel geliştirme devrini kaydeder. Nihai dal, model paketleri ve
güncel çalıştırma komutları [kurulum rehberinde](installation.md) yer alır.

Bu belge Sude'nin RL ve DQN çalışması (S01–S11) içindir. Simülasyon,
klasik algoritmalar, metrikler, deney sistemi, backend ve frontend
tamamlanmıştır (B01–B12). Bu belge projenin nasıl kurulacağını, nelerin
hazır olduğunu, modellerin sisteme nasıl bağlanacağını ve sonuçların nasıl
karşılaştırılacağını anlatır.

Ayrıntı gerektiğinde şu belgelere bakın:
[simulation_interface.md](simulation_interface.md) (ortam, gözlem, aksiyon),
[ai_integration.md](ai_integration.md) (model sözleşmesi ve kayıt),
[metrics.md](metrics.md) (formüller), [architecture.md](architecture.md),
[backend.md](backend.md), [frontend.md](frontend.md), [testing.md](testing.md).

## 1. Hızlı başlangıç

### Gerekenler

| Yazılım | Sürüm | Not |
|---|---|---|
| Git | güncel | |
| Python | 3.12 | 3.13 ve sonrası denenmedi |
| Node.js / npm | 22 / 10 | Yalnızca web arayüzü için |
| SUMO | 1.29.0 | Ayrıca kurulmaz; `eclipse-sumo` pip paketiyle gelir |

Projeyi iCloud, OneDrive veya Dropbox ile eşitlenen bir klasöre koymayın.
Eşitlenen klasörlerde SUMO ve Python paket dosyaları yer tutucu olarak
kalabiliyor ve süreçler takılıyor.

### Klonlama ve Python ortamı

```bash
git clone https://github.com/BURAKakblt/TrafficMind.git
cd TrafficMind
git switch -c feature/reinforcement-learning
```

macOS / Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

PowerShell "running scripts is disabled" hatası verirse, aynı pencerede
önce şunu çalıştırın:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

Bu belgedeki bütün `python` komutları sanal ortam etkinken ve proje kök
dizininde çalıştırılır.

### Kurulum kontrolü (S01)

```bash
python --version                      # 3.12.x
python -m pip check                   # "No broken requirements found."
sumo --version                        # Eclipse SUMO sumo 1.29.0
python -c "import traci, sumolib; print('SUMO bağlantı kütüphaneleri hazır')"
python -m pytest -q                   # 92 passed, 1 skipped (yaklaşık 1 dakika)
```

Atlanan tek test macOS'ta XQuartz gerektiren isteğe bağlı GUI kontrolüdür;
kurmanıza gerek yok. Kısa bir simülasyon:

```bash
python -m simulation.run_simulation --scenario balanced_traffic --controller fixed_time --duration 300 --seed 42
python -m simulation.run_simulation --scenario balanced_traffic --controller density_based --duration 300 --seed 42
```

Her komut, ekrana metrik raporu içeren bir JSON yazdırır.

### Web uygulaması

Birinci terminal (proje kökü, sanal ortam etkin):

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

İkinci terminal:

```bash
cd frontend
npm ci
npm run dev        # http://127.0.0.1:5173
```

- **Adresler:** API belgesi http://127.0.0.1:8000/docs adresindedir. Fixed-Time
  ve Density-Based çalışır; iki DQN kartı modeller kaydedilene kadar kilitlidir.
- **Port 8000 veya 5173 dolu:** Eski süreci kapatın. Frontend portu bilerek
  sabittir, çünkü backend CORS ayarı 5173'e izin verir.
- **"Canlı akış: yeniden bağlanıyor" kalıyorsa:** `pip install -r requirements.txt`
  komutunu tekrar çalıştırın. Uvicorn'un WebSocket için `websockets` paketine
  ihtiyacı var.

## 2. Hazır olanlar

| Bileşen | Nerede | Ne işe yarar |
|---|---|---|
| Kavşak ve senaryolar | `simulation/networks`, `simulation/scenarios` | Dört kollu kavşak, 5 senaryo, seed ile tekrarlanabilir talep |
| Güvenlik katmanı | `simulation/controllers/safety.py` | Minimum yeşil 10 s, sarı 4 s, all-red 2 s, çakışma kuralları |
| Klasik algoritmalar | `simulation/controllers/fixed_time.py`, `density_based.py` | Karşılaştırma referansları |
| Ambulans önceliği | `simulation/controllers/emergency.py` | Her algoritmanın üzerine eklenebilen öncelik katmanı |
| Metrikler | `simulation/metrics/collector.py` | Araç/insan beklemesi, adalet, kuyruk, geçiş, CO₂ ([metrics.md](metrics.md)) |
| RL ortamı | `simulation/environment/` | `TrafficSignalEnv`: `reset`, `step`, `get_observation`, `get_metrics`, `close` |
| Model sözleşmesi | `simulation/controllers/learned.py` | `ModelCard`, `PolicyModel`, `ModelLoader`, `LearnedPolicyController` |
| Controller kaydı | `simulation/controllers/registry.py` | `standard_dqn` ve `human_centric_dqn` kayıtlı ama pasif |
| Deney sistemi | `experiments/` | Çoklu seed koşuları, JSON/CSV kayıtları, eşleştirilmiş istatistik |
| Web uygulaması | `backend/`, `frontend/` | Canlı simülasyon ve deney karşılaştırma ekranları |

**Senaryolar:**

| Kimlik | İçerik |
|---|---|
| `balanced_traffic` | Dört yönde eşit, orta yoğunluk; %5 otobüs |
| `unbalanced_traffic` | Kuzeyde yüksek, güneyde orta, doğu/batıda düşük talep |
| `public_transport_heavy` | Doğu–batı az araçlı ama %40 otobüs; araç sayısı ile insan sayısı ayrışır |
| `rush_hour` | Dört yönde yüksek talep |
| `ambulance_emergency` | Orta-yoğun trafikte tek ambulans girişi |

Yolcu sayıları simülasyon varsayımıdır (otomobil 1, otobüs 40, ambulans 2)
ve gerçek şehir ölçümü değildir.

**Senin alanın:** `reinforcement_learning/` altındaki `environments/`,
`rewards/`, `agents/` ve `training/` paketleri ile `models/` klasörü.
Bunların dışındaki kodu değiştirmen gerekirse önce Burak'la konuşun.
Mevcut testler bu sınırları korur.

## 3. Ortam, gözlem ve aksiyon

```python
from simulation.environment import EnvConfig, TrafficSignalEnv

env = TrafficSignalEnv(EnvConfig(scenario_id="rush_hour", observation_profile="human_centric_v1", duration_s=300))
obs, info = env.reset(seed=1001)       # trafik seed'i
result = env.step(1)                   # 0 koru, 1 KG yeşili iste, 2 DB yeşili iste
result.observation.normalized          # modele verilecek vektör (0..1)
result.signals                         # ödül için RewardSignals
result.terminated, result.truncated    # bölüm sonu
env.close()
```

- **Gözlem profilleri:** `standard_v1` 36, `human_centric_v1` 44 özellik
  içerir. İlk 36 özellik ikisinde de aynıdır. Fark, yön başına yolcu sayısı
  ve yolcu ağırlıklı bekleme olmak üzere 8 insan özelliğidir. Tam tablo:
  [simulation_interface.md](simulation_interface.md).
- **Aksiyonlar (`two_phase_v1`):** Aksiyon ışığı doğrudan değiştirmez,
  güvenlik katmanına bir talep olarak gider. Minimum yeşil, sarı ve all-red
  hiçbir aksiyonla aşılamaz (testle doğrulanmıştır).
- **Karar aralığı:** Varsayılan 5 s'dir, yani 300 s'lik bölüm 60 adım sürer.
  Eğitimde ve `model_card.json`'da aynı değer kullanılmalıdır.
- **Hız:** 300 s'lik bir bölüm bu makinede yaklaşık 1,5–3 s sürer. Ortamlar
  bağımsızdır; paralel süreçlerde (örneğin SB3 `SubprocVecEnv`) çalışabilir.

## 4. S02 – RL bağımlılıkları

RL paketlerini web uygulamasının bağımlılıklarından ayrı tutun. Önerilen
yol, proje kökünde ayrı bir `requirements-rl.txt` dosyasıdır:

```text
-r requirements.txt
gymnasium==<kurduğun sürüm>
stable-baselines3==<kurduğun sürüm>
torch==<kurduğun sürüm>        # CPU sürümü yeterli
```

Kurduktan sonra sürümleri `python -m pip freeze` çıktısından sabitleyin ve
`python -m pip check` ile doğrulayın. Backend ve testler bu paketler
olmadan da çalışmalıdır. Model yükleyici `torch` veya `stable_baselines3`
importunu kendi fonksiyonunun içinde yapmalı; böylece bu paketler kurulu
olmayan bir ortamda yalnızca DQN controller'ı kullanılamaz, uygulamanın
geri kalanı çalışır.

## 5. S03 – Gymnasium adaptörü

[ai_integration.md](ai_integration.md) içindeki `TrafficMindGymEnv`
örneği başlangıç noktasıdır. Dosya önerisi:
`reinforcement_learning/environments/gym_env.py`. Dikkat edilecekler:

- **Gözlem uzayı:** `Box(0, 1, shape=(36 veya 44,), dtype=float32)`;
  gözlem olarak `np.asarray(obs.normalized, dtype=np.float32)` verin.
- **Aksiyon uzayı:** `Discrete(3)`.
- **Bölüm sonu:** `terminated` (doğal bitiş) ile `truncated` (süre doldu)
  ayrı döner; SB3 bu ayrımı kullanır.
- **Seed:** `reset(seed=...)` trafik seed'idir. Ajanın kendi rastgeleliği
  (eğitim seed'i) ayrı tutulur.
- **Kontrol:** SB3'ün `check_env` fonksiyonuyla ortamı doğrulayın ve kısa
  bir rastgele politika bölümü çalıştırın.

## 6. S04–S06 – Ödül tasarımı ve eğitim

**Ödül verisi (`RewardSignals`):** Ödül formülü ve ağırlıkları tasarımın
senin. Her `step()` son karar aralığına ait değerleri verir: araç/insan
beklemesi artışları, kuyruklar, geçen araç/yolcu, giriş gecikmesi, ağdaki en
uzun bekleme, faz değişimi ve ambulans önceliği. Alan listesi ve birimler:
[ai_integration.md](ai_integration.md#ödül-için-sağlanan-veriler-rewardsignals).
Ödül fonksiyonlarını `reinforcement_learning/rewards/` altında, girdisi
`RewardSignals` olan saf fonksiyonlar olarak yazmanız test edilmelerini
kolaylaştırır.

**İki modeli birbirinden ayıran kurallar:**

- **Standard DQN:** Araç odaklıdır; `standard_v1` gözlemini kullanır.
  Ödülde `person_*` ve `*_passengers_*` alanları kullanılmamalıdır.
- **Human-Centric DQN:** `human_centric_v1` gözlemini kullanır; insan
  beklemesini (`person_waiting_delta_s`) hesaba katar.
- **Adalet (S06):** Human-Centric DQN, otobüs yönlerini kayırıp diğer
  yönleri aşırı bekletmemelidir. Değerlendirmede bunun ölçüleri
  `fairness.p95_vehicle_waiting_s`, `fairness.max_vehicle_waiting_s` ve
  `fairness.share_over_threshold` (90 s eşiği) metrikleridir. Ödüle
  eklenebilecek veriler: `max_active_vehicle_waiting_s` ve yönlere göre
  kuyruk. Hangisini ve hangi ağırlıkla kullanacağınızı deneylerle seçin ve
  gerekçesini raporda belirtin.
- **Ambulans:** Öncelik açıkken ambulans katmanı ajanın aksiyonunu geçersiz
  kılabilir (`emergency_override`). Böyle adımlarda ajanı ödüllendirmek
  veya cezalandırmak tasarım kararıdır.

**Seed ayrımı (zorunlu):** Nihai değerlendirme trafik seed'leri
**42, 43, 44, 45, 46**'dır (README ve deney komutlarında kullanılanlar). Bu
seed'leri eğitimde ve hiperparametre seçiminde kullanmayın. Eğitim için
örneğin 1000–1999, doğrulama için 500–599 aralığını kullanın. Kullandığınız
eğitim seed'lerini `model_card.json` içindeki `training` alanına yazın.

**Eşit koşullar:** İki model için aynı eğitim bütçesini (toplam adım),
aynı senaryo karışımını, aynı karar aralığını, aynı ağ boyutunu ve aynı
hiperparametre arama bütçesini kullanın. Aradaki tek fark gözlem profili
ve ödül olmalıdır.

**Bütçe tahmini:** 5 s aralıkla 300 s'lik bölüm 60 adımdır. 100 000 adımlık
bir eğitim yaklaşık 1 700 bölüm eder; tek süreçte kabaca 45–90 dakika
sürer (makineye göre değişir). Önce 2–5 bin adımlık kısa koşularla ödülün
ve öğrenme eğrisinin mantıklı olduğunu doğrulayın, sonra bütçeyi büyütün.

## 7. S07 – Modelleri kaydetme

Önerilen klasör düzeni: `models/<controller_id>/<koşu_adı>/`. Klasörde
model dosyası ve `model_card.json` bulunur.

```text
models/standard_dqn/final/model.zip
models/standard_dqn/final/model_card.json
models/human_centric_dqn/final/model.zip
models/human_centric_dqn/final/model_card.json
```

`model_card.json`, [ai_integration.md](ai_integration.md#özel-controller-eklentisi-için-örnek-kart)
içindeki `ModelCard` örneğiyle yazılır. Gözlem şeması, aksiyon uzayı veya
karar aralığı koddakiyle uyuşmazsa model yüklenmez ve hata farkları
listeler.

**Git kuralları:**

- `.gitignore`, `models/**` altındaki `.zip`, `.pt`, `.pth`, `.ckpt` ve
  `.onnx` dosyalarını dışarıda tutar.
- `model_card.json` sürüm kontrolüne girebilir.
- Model ağırlıklarını ayrı paylaşın (örneğin bulut klasöründe arşiv olarak)
  ve paylaşım yerini model kartına veya rapora yazın.

## 8. S08 – Controller kaydına entegrasyon

Kayıt modülü: `reinforcement_learning/agents/registration.py`.
[ai_integration.md](ai_integration.md#yerleşik-dqn-kaydı)
içindeki örneği kullanın ve ona şu üç noktayı ekleyin:

1. **Varsayılan model klasörü:** Config sınıfında bir varsayılan
   `model_dir` tanımlayın. Böylece arayüzdeki "Başlat" ek parametre
   gerektirmez; klasör "Gelişmiş ayarlar"da önceden dolu gelir. Varsayılan
   boş kalırsa kart aktif görünür, ama başlatma 422 hatası verir.
2. **Yol çözümü:** Göreli yolları proje köküne göre çözün ve `models/`
   dışını reddedin. `model_dir` bir HTTP isteğinden gelir; reddetmek için
   `ValueError` fırlatın, backend bunu 422 hatasına çevirir.
3. **Güvenli yükleme:** Yükleyici yalnızca güvendiğiniz dosyaları
   yüklemelidir. PyTorch için `torch.load(..., weights_only=True)` kullanın.
   SB3 `.zip` dosyaları pickle içerir; yalnızca kendi eğittiğiniz modelleri
   yükleyin.

```python
# reinforcement_learning/agents/registration.py
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from simulation.controllers.learned import (
    MODELS_ROOT, PROJECT_ROOT, LearnedControllerConfig, LearnedPolicyController,
)
from simulation.controllers.registry import ControllerSpec, register_controller


class SB3DQNLoader:
    """ModelLoader: model.zip -> PolicyModel (greedy, deterministic)."""

    def load(self, card, model_path):
        from stable_baselines3 import DQN   # yalnızca DQN seçilince import edilir

        model = DQN.load(model_path, device="cpu")

        class Policy:
            def predict(self, observation):
                action, _ = model.predict(np.asarray(observation, dtype=np.float32), deterministic=True)
                return int(action)

        return Policy()


def _model_dir(text: str) -> Path:
    path = Path(text)
    path = (path if path.is_absolute() else PROJECT_ROOT / path).resolve()
    if MODELS_ROOT.resolve() not in path.parents:
        raise ValueError(f"model_dir must be inside {MODELS_ROOT}")
    return path


class StandardDQNController(LearnedPolicyController):
    controller_id = "standard_dqn"
    expected_profile = "standard_v1"


class HumanCentricDQNController(LearnedPolicyController):
    controller_id = "human_centric_dqn"
    expected_profile = "human_centric_v1"


@dataclass(frozen=True)
class StandardDQNConfig(LearnedControllerConfig):
    model_dir: str = "models/standard_dqn/final"


@dataclass(frozen=True)
class HumanCentricDQNConfig(LearnedControllerConfig):
    model_dir: str = "models/human_centric_dqn/final"


register_controller(ControllerSpec(
    "standard_dqn", "Standard DQN", "Araç odaklı DQN (gözlem profili standard_v1).", StandardDQNConfig,
    lambda c: StandardDQNController.from_directory(_model_dir(c.model_dir), SB3DQNLoader(), c.decision_interval_s),
), replace=True)
register_controller(ControllerSpec(
    "human_centric_dqn", "Human-Centric DQN", "İnsan odaklı DQN (gözlem profili human_centric_v1).", HumanCentricDQNConfig,
    lambda c: HumanCentricDQNController.from_directory(_model_dir(c.model_dir), SB3DQNLoader(), c.decision_interval_s),
), replace=True)
```

Model kartında `framework="stable-baselines3"` ve `model_file="model.zip"`
kullanın. PyTorch ile kendi ağınızı yazarsanız yükleyici
`torch.load(..., weights_only=True)` ile ağırlıkları okur ve `predict`
içinde `argmax` döndürür.

**Hata davranışı (backend):**

| Durum | Cevap |
|---|---|
| Kart veya model dosyası yok, ya da yükleyici yok | 409 `controller_unavailable` ("cannot load its model: …") |
| Kart uyumsuz (profil, şema, aksiyon uzayı, karar aralığı) veya `model_dir` geçersiz | 422 `invalid_request` |
| Model 0–2 dışında aksiyon üretir | Koşu `error` durumuna geçer; mesaj arayüzde görünür |

Hiçbir durumda gizlice klasik bir algoritmaya geçilmez.

**Kayıt modülünü sisteme tanıtma:**

macOS / Linux:

```bash
TRAFFICMIND_CONTROLLER_MODULES=reinforcement_learning.agents.registration \
  python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Windows (PowerShell):

```powershell
$env:TRAFFICMIND_CONTROLLER_MODULES = "reinforcement_learning.agents.registration"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Komut satırı ve deneyler için:

```bash
python -m simulation.run_simulation --scenario rush_hour --controller standard_dqn \
  --controller-param model_dir=models/standard_dqn/final      # ortam değişkeni de verilmeli

python -m experiments.run_experiments --controller-module reinforcement_learning.agents.registration ...
```

**Modelden önce provayı yapın:** `tests/b11_stub_controller.py`, gerçek
kaydın biçiminde ama sabit aksiyon dizisi döndüren betikli bir politika
kaydeder. Bu bir model değildir. Backend'i
`TRAFFICMIND_CONTROLLER_MODULES=tests.b11_stub_controller` ile başlatıp
sayfayı yenilerseniz Standard DQN kartının aktifleştiğini ve
çalıştırılabildiğini görürsünüz. `tests/test_b11_delivery.py` bu yolu
backend, deney sistemi ve alt süreçler için otomatik olarak doğrular.

## 9. S09 – Web üzerinden doğrulama

1. Backend'i kayıt modülüyle başlatın (yukarıdaki komut) ve sayfayı
   yenileyin. `GET /api/controllers` cevabında iki DQN `available: true`
   olmalıdır.
2. Canlı Simülasyon'da DQN kartını seçin. "Gelişmiş ayarlar"da
   `model_dir` varsayılan klasörle dolu gelir. Başlatın, duraklatın, devam
   ettirin, durdurun ve sıfırlayın.
3. Trafik ışığı kartında sarı ve tüm-kırmızı geçişlerin sürdüğünü, ambulans
   senaryosunda önceliğin çalıştığını kontrol edin.
4. Frontend kodunda değişiklik gerekmez. Kartlar yalnızca backend'in
   `available` alanına bakar.

## 10. S10 – Dört algoritmanın karşılaştırılması

```bash
python -m experiments.run_experiments \
  --controller-module reinforcement_learning.agents.registration \
  --scenarios balanced_traffic unbalanced_traffic public_transport_heavy rush_hour \
  --controllers fixed_time density_based standard_dqn human_centric_dqn \
  --seeds 42 43 44 45 46 --duration 300 --group final_comparison --training-seed <eğitim_seed'i>

# Ambulans önceliği: öncelik açık ve kapalı
python -m experiments.run_experiments \
  --controller-module reinforcement_learning.agents.registration \
  --scenarios ambulance_emergency --ambulance-priority both \
  --controllers fixed_time density_based standard_dqn human_centric_dqn \
  --seeds 42 43 44 45 46 --duration 300 --group final_ambulance
```

**Sonuçlar:**

- **Konum:** `experiments/results/<grup>/` altındaki `runs.jsonl` (her koşu),
  `results.csv`, `summary.json`, `summary.csv` ve `experiment_notes.md`.
  Hepsi Git dışıdır; nihai sonuçları ayrıca arşivleyin.
- **Web arayüzü:** "Deney Sonuçları" sayfası aynı grupları gösterir:
  ortalama ± standart sapma, referansa göre eşleştirilmiş yüzde değişim,
  başarısız koşular.
- **Talep eşitliği:** Aynı senaryo ve seed'de bütün algoritmalar aynı rota
  dosyasını kullanır (parmak izi ve SHA-256 ile denetlenir).

**Yorumlama kuralları:**

- `improvement_pct` her zaman "pozitif = referanstan daha iyi" anlamına
  gelir (düşük-iyi metriklerde işaret çevrilir).
- Ortalamanın yanında seed bazında iyi / kötü / eşit sayılarına bakın.
  5 seed genel başarı kanıtı değildir.
- Başarısız koşular istatistiğe girmez, ayrıca listelenir. Bir DQN
  koşusu başarısızsa raporda belirtin.

**Bilinen ön bulgu:** `public_transport_heavy` senaryosunda, 300 s süre ve
seed 42–44 ile Density-Based, Fixed-Time'a göre:

- Ortalama araç beklemesini **%34** iyileştirdi (3 seed'in 3'ünde daha iyi).
- Ortalama insan beklemesini ortalamada **%43** kötüleştirdi. Seed 42'de
  −%89, seed 44'te −%45, seed 43'te ise +%4 (iyileşme).

Bu, araç odaklı iyileşmenin insan beklemesini artırabildiğini gösterir ve
Human-Centric DQN'in araştırma sorusunu destekler. DQN modellerinin daha
iyi olduğu henüz gösterilmemiştir; bu, nihai deneylerle değerlendirilecek.

## 11. S11 – Akademik sonuçlar

- **Ana tablo:** `summary.csv` uzun formatta senaryo × algoritma × metrik
  satırlarından oluşur; ortalama, standart sapma, n ve referansa göre
  eşleştirilmiş iyileşmeyi içerir.
- **Grafikler:** Arayüzdeki deney grafikleri sunum için kullanılabilir.
  Makale için `results.csv` üzerinden matplotlib ile yeniden üretmeniz
  daha esnektir. Araç verisi mavi, insan verisi turkuaz kuralı arayüzle
  tutarlılık sağlar.
- **Raporlanacak varsayımlar:** Yolcu sayıları, 90 s adalet eşiği,
  0,1 m/s bekleme eşiği, CO₂'nin kalibre edilmemiş tahmin olması, tek
  kavşak, 300 s bölüm ve sağdan sansürlü bekleme
  ([metrics.md](metrics.md)).
- **Eğitim bilgileri:** Eğitim eğrileri, eğitim/değerlendirme seed ayrımı
  ve hiperparametre arama bütçesi.

## 12. Sorun giderme

| Belirti | Çözüm |
|---|---|
| `SUMO binary not found` | Sanal ortamı etkinleştirip `pip install -r requirements.txt` komutunu tekrar çalıştırın. Windows'ta `sumo.exe` de aranır. |
| Testler veya simülasyon takılıyor | Proje bulutla eşitlenen bir klasörde olabilir; yerel bir klasöre taşıyın. |
| Arayüzde "API: ulaşılamıyor" | Backend çalışmıyor ya da 8000 dışında bir portta. Farklı adres için `frontend/.env`'de `VITE_API_BASE_URL` tanımlayın. |
| "Canlı akış: yeniden bağlanıyor" | `websockets` paketi eksik; `requirements.txt`'i tekrar kurun. |
| DQN kartı kilitli | Backend `TRAFFICMIND_CONTROLLER_MODULES` ile başlatılmamış ya da kayıt modülü import hatası veriyor (backend günlüğüne bakın). Sayfayı yenileyin. |
| 409 "cannot load its model" | `model_dir` içinde `model_card.json` veya model dosyası yok. |
| 422 "incompatible model" | Model kartının gözlem profili, şema kimliği veya karar aralığı koddakiyle uyuşmuyor. Gözlem tablosu değiştiyse modeli yeniden eğitin. |
| Bir testte `netconvert`/SUMO zaman aşımı | Bazen ilk açılış yavaştır; testi tekrar çalıştırın. Kalıcıysa Burak'a yazın. |

## 13. Teslim kontrol listesi

- [ ] S01 kurulum kontrolleri ve `python -m pytest -q` geçiyor.
- [ ] `requirements-rl.txt` sürümleri sabit; `pip check` temiz.
- [ ] Gym adaptörü `check_env`'den geçiyor; 36 ve 44 boyutlu gözlem uzayları doğru.
- [ ] Ödül fonksiyonları saf fonksiyonlar halinde ve testli; Standard DQN ödülünde insan alanı yok.
- [ ] Eğitim ve değerlendirme seed'leri ayrık; eğitim bütçeleri eşit.
- [ ] `model_card.json` kartları ve ağırlıklar `models/<controller_id>/<koşu>/` altında; ağırlıklar Git dışında.
- [ ] Kayıt modülü varsayılan `model_dir` tanımlıyor; arayüzde iki DQN de başlatılabiliyor.
- [ ] Dört algoritmalı nihai deney grupları tamamlandı; başarısız koşu yok veya açıklandı.
- [ ] Sonuç tabloları ve grafikler, varsayımlar ve sınırlamalarla birlikte hazır.
