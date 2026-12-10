# TrafficMind nihai model paketi

Model kartı ve ZIP aynı dizinde dağıtılır. Kartın gözlem şeması, aksiyon şeması ve karar aralığı mevcut `ModelCard` doğrulamasından geçer. Paket CPU üzerinde deterministik SB3 DQN inference içindir. Ağırlıklar eğitim ortamının Gymnasium, Torch, SB3 ve NumPy sürümleriyle yüklenir. Kurulu sürümler kartta kayıtlıdır. Güvenilir kaynaktan alınan ZIP’i karttaki SHA-256 ile eşleştirin.

Yerel yüklemede karttaki adalet ayarını kontrolcüye geçirin.

```python
from pathlib import Path
from reinforcement_learning.training.final_study import CpuLoader
from simulation.controllers.learned import LearnedPolicyController, ModelCard
from simulation.environment.fairness import FairnessConfig

directory = Path("models/human_centric_dqn/final/final-20261210-v1")
card = ModelCard.load(directory)
controller = LearnedPolicyController.from_directory(
    directory,
    CpuLoader(),
    fairness=FairnessConfig(**card.training["fairness"]),
)
```

Yükleyici, CPU yüklemesinden önce SHA-256 doğrular. Kartın hard adalet ayarı inference’a geçirilir. Ödül eğitimde kullanılır ve model kartında köken bilgisi olarak korunur. Bu yerel kullanım örneği, [entegrasyon sözleşmesindeki](ai_integration.md) model dizini biçimini kullanır.

| Model | Ajan seed / checkpoint | Şema | ZIP boyutu | Adalet |
|---|---|---|---:|---|
| Standard | 21 / 30.000 | `standard_v1:0596199b0360` | 130.919 bayt | kapalı |
| Human-Centric | 42 / 30.000 | `human_centric_v1:afb8dc31d8f7` | 139.455 bayt | soft 1,0 ve hard 90 s |

- Standard ZIP SHA-256 `b81f61beb09ea2a2e6b5ae06bc3d65f483d4fd951a400b7e8166545ae684772d`. [Model kartı](../models/standard_dqn/final/final-20261210-v1/model_card.json)
- Human-Centric ZIP SHA-256 `9294569e8759ac4628d9da1d0c51991439c847b9619e854b9ba50fb5cf5af54d`. [Model kartı](../models/human_centric_dqn/final/final-20261210-v1/model_card.json)

İki kart da `two_phase_v1` aksiyon şemasını ve 5 s karar aralığını kullanır. SB3 2.9.2, Gymnasium 1.3.0, PyTorch 2.15.0, NumPy 2.5.5 ve SUMO/TraCI 1.29.0 ile kaydedildi. Üçer vaka için Gymnasium ve yerel inference eşleşti. Trafik seed 581 dengesiz, 582 toplu taşıma ve 584 ambulans vakasıydı. Karşılaştırma metrikleri, yeşil değişimini ve adalet olayı sayısını kapsadı.

ZIP’ler küçük ve dağıtıma uygun. Depo kuralı ağırlıkları Git dışında tutuyor. Sürümle birlikte iki kart, ilgili dokümanlar ve grafikler izlenebilir. İki ZIP ayrı sürüm artefaktı olarak, SHA-256 özetleriyle dağıtılabilir. Replay, ara checkpoint, ortam ve yerel günlükler dağıtım paketine dahil edilmez.
