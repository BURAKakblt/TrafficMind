# TrafficMind DQN ödül tasarımı

S04–S05 ödülleri, her Gymnasium adımının `RewardSignals` girdisinden hesaplanır. Araç ve yolcu beklemeleri, `MetricsCollector` tarafından simülasyon adımı başına biriktirilir. Ödüller B07 metriklerindeki bekleme tanımını kullanır. Hızı 0,1 m/s’nin altında olan araç, `dt` süresince durmuş sayılır. Otomobil, otobüs ve ambulans için varsayılan yolcu sayıları sırasıyla 1, 40 ve 2’dir. Bu değerler senaryo varsayımlarıdır. [Simülasyon metrikleri](metrics.md)

## Formüller ve birimler

Her `Δ` işareti, bir karar aralığında eklenen miktarı gösterir. Bir araç her simülasyon adımında ağda duruyor veya girişte bekliyorsa ilgili maliyet toplamına girer.

| Değişken | Sinyal | Birim |
|---|---|---|
| ΔWᵥ | `vehicle_waiting_delta_s`, ağ içinde duran araçlar × `dt` | araç·s |
| ΔBᵥ | `blocked_vehicle_seconds_delta`, giriş bekleyen araçlar × `dt` | araç·s |
| ΔWₚ | `person_waiting_delta_s`, ağ içinde duran araçların yolcuları × `dt` | kişi·s |
| ΔBₚ | `blocked_person_seconds_delta`, giriş bekleyen araçların planlanan yolcuları × `dt` | kişi·s |
| ΔA | `excess_waiting_integral_delta_s2`, duran araçların eşik üstü bekleme integrali | araç·s² |

```text
R_standard = −(ΔWᵥ + ΔBᵥ) / Sᵥ
F          = ΔA / T
R_human    = −(ΔWₚ + ΔBₚ + λf × F) / Sₚ
```

`Sᵥ` ve `Sₚ`, ödülü boyutsuz yapan pozitif ölçeklerdir. Standard ödülünde kişi sayısı, geçiş sayısı veya geçmiş aralıklarda birikmiş bekleme maliyeti kullanılmaz. İnsan merkezli ödülde `T` bekleme eşiği, `F` araç·s cinsinden adalet maliyeti ve `λf` bu maliyeti kişi·s birimine çeviren ağırlıktır. [Adalet tasarımı](fairness.md)

Girişteki kuyruk SUMO’nun bekleyen araç kimlikleriyle ölçülür. İnsan merkezli maliyet, kimlikleri üretilen trafik talebindeki yolcu sayılarıyla eşleştirir. Bu maliyet, bir politikanın trafiğin bir kısmını ağa alamayarak daha düşük ağ içi bekleme göstermesini zorlaştırır. SUMO’nun araç ağa girdiğinde bildirdiği `getDepartDelay` değeri ödüle ayrıca eklenmez. Böylece girişte zaten ücretlendirilen bekleme tekrar sayılmaz. Bekleyen araç varsa ve yolcu sayısı bilinemiyorsa insan merkezli hesap açık bir hata verir.

## Parametreler ve kayıt

| Parametre | Başlangıç değeri | Gerekçe |
|---|---:|---|
| `StandardReward(scale=...)` | 100 araç·s | Beş saniyelik pencerede 20 duran veya girişte bekleyen aracın maliyetini yaklaşık bir ödül birimine indirger. |
| `HumanCentricReward(scale=...)` | 500 kişi·s | Beş saniyelik pencerede yaklaşık 100 kişinin beklemesini bir ödül birimine indirger. Örneğin 40 yolculu bir otobüsün tam pencere boyunca durması −0,4 eder. |
| `HumanCentricReward(fairness_weight=...)` | 1 kişi/araç | Eşik üstü beklemeyi yolcu beklemesinden bağımsız biçimde ağırlıklandırır. 0, yumuşak cezayı kapatır. |
| `EnvConfig.waiting_threshold_s` | 90 s | Yumuşak cezanın eşiği ve B07’deki eşik aşımı ölçütü. |

Ölçekler sabittir. Veri aralığına göre yeniden uyarlanmaz ve ödüller kırpılmaz. İlk modellerden önce yalnızca eğitim/doğrulama pilotlarından tipik ödül büyüklükleri ve kuyruk uç değerleri incelenebilir. Algoritmalar arası başarı için araç, kişi bekleme süresi, geçiş ve adalet gibi ortak B07 metrikleri kullanılmalıdır. Ham maliyetler farklı birimlerdedir ve normalize edilmiş ödüller farklı hedefleri temsil eder.

Gymnasium, ödülü `float` olarak döndürür. `info["reward_components"]`, maliyet birimini, ağ içi beklemeyi, giriş beklemesini, eşik üstü integrali, ağırlıklı adalet cezasını, ham toplam maliyeti, ölçeği ve normalize ödülü ayrı alanlarda taşır. `info["reward_signals"]` ham simülasyon girdilerine erişim sağlar. Parametreler ve kullanılan sinyaller sonlu olmalıdır. Geçersiz değer veya hesap taşması açık bir hata üretir.

```python
from reinforcement_learning.environments.gym_env import TrafficMindGymEnv
from reinforcement_learning.rewards import HumanCentricReward, StandardReward
from simulation.environment import EnvConfig, FairnessConfig

standard = TrafficMindGymEnv(
    EnvConfig(observation_profile="standard_v1"),
    reward_fn=StandardReward(),
)
human = TrafficMindGymEnv(
    EnvConfig(observation_profile="human_centric_v1", fairness=FairnessConfig(enabled=True)),
    reward_fn=HumanCentricReward(),
)

with standard as env:
    env.reset(options={"traffic_seed": 1001})
    _, reward, _, _, info = env.step(0)
    print(reward, info["reward_components"])
```

### Örnek hesap

Bir otomobil ve 40 yolculu bir otobüs beşer saniye duruyor. Bir otomobil daha üç saniye giriş bekliyor. Standart maliyet `5 + 5 + 3 = 13 araç·s` ve ödül **−0,13**. İnsan merkezli bekleme `5 + 40 × 5 + 3 = 208 kişi·s`. Duran araçların eşik üstü integrali bu aralıkta 180 araç·s² ise `F = 180 / 90 = 2 araç·s`. Varsayılan `λf` ile insan merkezli ham maliyet 210 kişi·s ve ödül **−0,42**.

## Gerçek SUMO doğrulaması

Aşağıdaki koşular seed 42, 240 saniye ve sabit `0` aksiyonuyla yürütüldü. İki gözlem ve ödül profili, aynı talep parmak iziyle aynı ham sinyalleri üretti. Bu koşularda deterministik adalet müdahalesi kapalıydı. Değerler algoritma performansı yerine maliyet hesabını doğrular.

| Senaryo | ΔWᵥ toplamı | ΔWₚ toplamı | ΔBᵥ toplamı | ΔBₚ toplamı | ΔA toplamı |
|---|---:|---:|---:|---:|---:|
| `public_transport_heavy`, yoğunluk 1 | 2.802 | 43.830 | 7 | 7 | 39.539 |
| `unbalanced_traffic`, yoğunluk 3 | 10.868 | 29.900 | 7.430 | 12.422 | 142.474 |

Her aralıkta formüller bağımsız olarak denetlendi. Ağ içi araç ve kişi beklemesi ile giriş bekleme araç·s toplamları B07 raporuyla eşleşti. Sentetik testler boş trafik, otomobil/otobüs, birden çok araç, yeniden hesaba katılmayan bekleme, bilinmeyen yolcu talebi, eşik anları ve NaN/sonsuz değerleri kapsar. Eşik üstü integral yalnızca ağdaki duran araçlar için hesaplanır. Girişte bekleyenler, ilgili giriş maliyetine dahildir. Girişteki sayaçlar SUMO’nun bir saniyelik örnekleme çözünürlüğüne bağlıdır.

10 Aralık 2026’da macOS ARM64 ve SUMO 1.29.0 ile ödül paketindeki 15 test başarılı oldu. Tam Python regresyonu 139 başarılı test, 1 atlanan isteğe bağlı XQuartz GUI testi ve 95 başarılı alt testle tamamlandı. Mevcut Starlette `httpx` kullanımdan kaldırma uyarısı devam ediyor.

```bash
.venv/bin/python -m pytest -q -s tests/test_s04_s05_rewards.py
```

## Optimizasyon adayları

Araç ödülü Standard DQN için referans olarak kullanılır. Yolcu bilgisinin tek başına katkısını ölçen ablation kolunda aynı araç ödülü human_centric_v2 gözlemiyle bağlanır. Diğer insan merkezli kollar kişi ödülünü kullanır.

Mixed kolunda kişi maliyetine `1,25 kişi/araç × (ΔWᵥ + ΔBᵥ)` eklenir. Sonuç kişi·s cinsinden kalır ve kişi ölçeğine bölünür. Örneğin 10 araç·s ek araç beklemesi, ham maliyete 12,5 kişi·s ekler. Bu terim araştırma koluna özgüdür. Ayrı `vehicle_regularization` alanında saklanır. Giriş maliyeti her iki bekleme teriminde de ölçülür. Ayrı deneylerde araç throughput bonusu, faz değişimi cezası ve ek kuyruk cezası kullanılmadı. [Karşılaştırılan kollar](ablation_study.md)

## Ödülün yan etkilerini izleme

Girişte araç tutma, ağ içi beklemeyi yapay olarak düşürebilir. Giriş bekleme integrali bu davranışa maliyet verir. Bağımsız panelde Human-Centric hem ağ içi hem giriş dahil kişi beklemesinde ilk sırada. Bölüm sonunda girişte 4,53 araç kalırken bu sayı Fixed-Time için 5,07, Density-Based için 5,60 ve Standard için 5,67. Girişte oluşan araç beklemesi Human-Centric için ortalama 361,53 araç·s, Fixed-Time için 356,40, Density-Based için 434,80 ve Standard için 403,07. Kişi beklemesi avantajı bütün giriş metriklerinin iyileştiği anlamına gelmez.

Ağda bölüm sonunda hâlâ aktif olan talep ayrı raporlandı. Aktif yolcu sayısı Human-Centric’te 154,67, Standard’da 149,40. Gecikme yalnızca gözlem ufkuna kadar birikir. Bölüm sonrası bekleme ve kuyruk boşalma süreleri ölçüme dahil edilmez. Yolcu ağırlıklandırmasının düşük yolculu yönleri ihmal etme riski, yön başına bekleme farkı, araç P95 ve maksimum ile izlenir. Sık geçiş riski için yeşil değişimi ve throughput yan yana raporlanır. Bağımsız panelde Human-Centric’in Standard’a göre daha az yeşil değişimi ve daha yüksek throughput’u, daha yüksek araç P95 ve yön farkıyla birlikte gözlendi. [Bağımsız panel metrikleri](model_selection.md)

## v1 ile eşleşmiş üç seed ödül deneyi

20.000 adımlık saf ve karma kollar aynı Human v1 gözlemine, ilk ağırlık özetine, steady tarifine, trafik düzenine ve 90 s hard eşiğe sahipti. Her seed için başlangıç ağırlık özetleri eşleşti. 525–539 panelinde karma ödül kişi beklemesini ortalamada 16,553’ten 15,468 s/kişiye, talep kişi gecikmesini 18,883’ten 18,073 s/kişiye, P95’i 45,22’den 43,85 s’ye indirdi. Ortalama maksimum 78,80’den 78,16 s’ye indi, 90 s aşım oranı yaklaşık %0,48’den %0,61’e yükseldi.

Seed 7’de birleşik kişi skoru 16,522’den 17,233’e yükseldi. Bu %4,30 artış önceden sabitlenen %2 seed toleransını aştı. Saf kişi ödülü uzun koşularda korundu. [Ajan seed’i sonuçları](ablation_study.md) · [Nihai protokol](final_training.md)
