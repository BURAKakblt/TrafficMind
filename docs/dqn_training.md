# TrafficMind S07 DQN pilot eğitimi

Her model 10 Aralık 2026’da macOS ARM64 üzerinde Python 3.12.1, SUMO 1.29.0, Gymnasium 1.3.0, Stable-Baselines3 2.9.2 ve PyTorch 2.15.0 kullanılarak **5.000 gerçek ortam adımı** eğitildi. Eğitim ve doğrulama headless SUMO ile yürütüldü. SB3 yükleme, eğitim ve tahminde `device="cpu"` kullanıldı. Pilot kartları `purpose="pilot"` olarak işaretlendi.

## Mimari ve öğrenme

| Model | Gözlem | Q ağı | Ödül ve müdahale |
|---|---|---|---|
| Standard DQN | `standard_v1`, 36 özellik | 36 → 64 → 64 → 3, 6.723 parametre | Araç beklemesi, adalet müdahalesi kapalı |
| Human-Centric DQN | `human_centric_v1`, 44 özellik | 44 → 64 → 64 → 3, 7.235 parametre | Kişi beklemesi, eşik cezası ve deterministik adalet açık |

İki model de `MlpPolicy` ve ReLU gizli katmanları kullanır. Ağın üç çıkışı `two_phase_v1` aksiyonlarına ait Q değerleridir. Replay buffer gözlem, önerilen aksiyon, ödül, sonraki gözlem ve bölüm bitiş bilgisini saklar. DQN, bu geçişlerden 64 örneklik rastgele gruplar alır ve çevrimiçi ağın tahminini Huber kaybıyla hedef ağından türetilen Bellman hedeflerine yaklaştırır. Hedef ağ ayrı tutulur ve 1.000 adımda bir kopyalanır. Epsilon-greedy seçim, epsilon olasılığıyla rastgele aksiyon ve kalan durumda en yüksek Q değerli aksiyon üretir. Doğrulama en yüksek Q değerli aksiyonla deterministik yapılır. [Stable-Baselines3 DQN 2.9.2](https://stable-baselines3.readthedocs.io/_/downloads/en/v2.9.2/pdf/#page=147) · [Mnih ve diğerleri, 2015](https://www.nature.com/articles/nature14236)

Replay buffer, öğrenilen politikanın **önerdiği** aksiyonu saklar. Güvenlik, adalet ve ambulans katmanları geçiş dinamiğinin bir parçasıdır. Uygulanan aksiyon ve müdahale bilgisi `steps.csv` ve `steps.json` dosyalarında ayrıca yer alır. Aksiyon etiketini müdahalenin kararıyla değiştirmek, politikanın hiç önermediği bir aksiyona sonuç bağlayabilir. Çok sayıda müdahale, farklı önerilerin aynı fiili harekete dönüşmesine ve Q değerlerinin öğrenilmesinin zorlaşmasına yol açabilir. Ajan eğitim ve doğrulamada aynı sinyal güvenliği ve adalet kurallarıyla çalışır. [Ödül sözleşmesi](reward_design.md) · [Adalet sözleşmesi](fairness.md)

## Pilot hiperparametreleri

| Parametre | İki pilotta kullanılan değer |
|---|---|
| Adım bütçesi, karar aralığı, bölüm süresi | 5.000, 5 s, 300 s |
| Gizli katmanlar, optimizer, learning rate | `[64, 64]`, Adam, 0,0003 |
| Replay kapasitesi, batch size, gamma | 50.000, 64, 0,99 |
| Learning starts, train frequency, gradient steps | 1.000, 4, 1 |
| Target update interval, checkpoint aralığı | 1.000, 1.000 |
| Epsilon başlangıç, bitiş, azalma oranı | 1,0 → 0,05, toplam bütçenin %30’u |
| CPU thread, ajan seed’i | 1, 7 |
| Standard ve Human ödül ölçeği | 100 araç·s ve 500 kişi·s |
| Human yumuşak ceza katsayısı, bekleme ve müdahale eşikleri | 1 kişi/araç, 90 s ve 90 s |

Önerilen SB3 hiperparametreleri pilotta korundu. Parçalı eğitimde epsilon takvimi toplam bütçeye sabitlendi. İlk 1.000 adımda SB3 tamamen rastgele örnek toplar. Bu sırada takvim ilerler, dolayısıyla ilk epsilon-greedy seçiminde etkin epsilon yaklaşık 0,367 olur. 1.500. adım sonunda 0,05’e iner. Aynı oran 100.000 adımlık ayrı bir koşuda azalmayı 30.000. adıma yayar. İlk checkpoint’in sıfır optimizer güncellemesi vardır. Tanılama için ölçülür ve en iyi eğitilmiş model seçiminden çıkarılır. [Pilot yapılandırması](../reinforcement_learning/training/pilot.json)

## Trafik senaryoları ve seed ayrımı

Eğitim sırası `balanced_traffic`, `unbalanced_traffic`, `public_transport_heavy`, `rush_hour`, `ambulance_emergency` olarak döngülenir. İki pilotta senaryo başına adım dağılımı sırasıyla **1.020, 1.020, 1.020, 980 ve 960** oldu. İkisi de 83 tam bölüm ve son `rush_hour` bölümünde 20 adım kaydetti. Eğitim seed havuzu 1000–1999, pilotta kullanılan aralık 1000–1083. Ajan seed’i 7 ayrı tutulur.

Her checkpoint’te aynı beş doğrulama senaryosu, aynı sırayla 500, 501, 502, 503 ve 504 trafik seed’leriyle çalıştırıldı. 42–46 nihai deneylere ayrıldı. Ambulans önceliği her iki modelde eğitim ve doğrulama boyunca açıktı. Varsayılan ambulans olayı yalnızca `ambulance_emergency` senaryosunda 180. saniyede gerçekleşir.

En iyi eğitilmiş checkpoint, senaryo başına ölçülen gecikmelerin eşit ağırlıklı ortalamasıyla seçilir. Standard için talep bazlı araç gecikmesi, Human-Centric için talep bazlı kişi gecikmesi kullanılır. Her ikisi de giriş gecikmesini içerir. Modellerin eğitim ödülleri farklı maliyet ve ölçeklere sahip olduğundan, performans karşılaştırmasında ortak araç ve kişi bekleme metrikleri kullanılır.

## Çalıştırma ve checkpoint

```bash
for model in standard_dqn human_centric_dqn; do
  .venv/bin/python -m reinforcement_learning.training.train \
    --model "$model" --config reinforcement_learning/training/pilot.json \
    --run-name s07-cpu --stop-after 2000
  .venv/bin/python -m reinforcement_learning.training.train \
    --model "$model" --config reinforcement_learning/training/pilot.json \
    --run-name s07-cpu --resume
done
```

Yukarıdaki ad ilk çalıştırmada kullanılabilir. Tamamlanmış pilotu baştan üretmek için yeni bir `--run-name` seçilir. `--steps`, `--training-seed` ve `--cpu-threads` komut satırından değiştirilebilir. Devam sırasında model, yazılım sürümleri ve yapılandırma kaydedilen çalışmayla eşleşmelidir. `--stop-after` ve checkpoint aralığı, SB3’ün rollout sınırları için `train_freq` katı olmalıdır.

Checkpoint, rollout ve optimizer güncellemesi tamamlandıktan sonra atomik olarak yayımlanır. Model, replay buffer, rastgele sayı üreteci durumları, bölümün aksiyon dizisi ve dosya özetleri saklanır. Devamda dosya özetleri ve sayaçlar doğrulanır. Aktif SUMO bölümü kaydedilmiş senaryo, trafik seed’i ve önerilen aksiyonlarla yeniden yürütülür. Eğitim, yeniden oluşturulan gözlem checkpoint’tekiyle eşleşince devam eder. Beklenmedik kesintiden sonra son tamamlanmış checkpoint’ten sonraki işlemler yeniden yapılır. SB3 ZIP ve replay dosyaları pickle verisi içerebilir. Yalnızca projenin kendi güvenilir artefaktları yüklenmelidir.

Pilotta her modelin 2.000. adım checkpoint’i yeni Python sürecine yüklendi. Her iki model de 5.000 adıma ulaştı. Küçük regresyon koşusunda kesintili ve kesintisiz çalışmanın ağırlık özeti, öğrenme kayıtları, aksiyonları ve doğrulama raporları birebir eşleşti.

## Eğitim sonuçları

| Ölçüm | Standard DQN | Human-Centric DQN |
|---|---:|---:|
| Gerçek eğitim adımı | 5.000 | 5.000 |
| Tam bölüm + son kısmi bölüm | 83 + 20 adım | 83 + 20 adım |
| CPU eğitim süresi | 123,16 s | 126,43 s |
| Ek doğrulama süresi | 36,27 s | 36,81 s |
| Eğitim hızı | 40,60 adım/s | 39,55 adım/s |
| Eğitim sürecinin RSS zirvesi | 327,2 MiB | 318,2 MiB |
| Replay geçişi / optimizer güncellemesi | 5.000 / 1.000 | 5.000 / 1.000 |
| Ortalama bölüm ödülü | −64,976 | −57,659 |
| Başlangıç → son Huber kaybı | 0,4061 → 0,7662 | 0,3296 → 0,6061 |
| En küçük–en büyük Huber kaybı | 0,0401–1,1126 | 0,0465–0,7886 |
| Deterministik adalet müdahalesi | 0 | 134 |
| Ambulansın devraldığı karar anı | 66 | 48 |

Eğitim süresi SUMO bölüm açılışları ve optimizer adımlarını içerir. Checkpoint yazımı, yeniden yükleme ve doğrulama bu süreye dahil değildir. RSS eğitim Python sürecinin tepe değeridir ve SUMO alt sürecinin belleği dahil değildir. İki pilot eşzamanlı çalıştırıldı. İlk ve son çevrimiçi ağ ağırlık özetleri farklıydı. Kayıp ve ödül kayıtları sonluydu. Replay’de önerilen ve uygulanan aksiyonlar farklılaştığında önerilen aksiyon korundu.

![İki pilotun bölüm ödülü, Huber kaybı, etkin epsilon ve talep gecikmesi eğrileri](assets/dqn_pilot_curves.svg)

Grafikte noktalı dikey çizgi rastgele veri toplamanın bitişini gösterir. Bölüm ödülü, son 10 tam bölüm hareketli ortalamasıyla birlikte gösterilir. Doğrulama satırında iki sütun farklı seçim ölçütlerine sahiptir.

| Checkpoint adımı | Standard talep gecikmesi (s/araç) | Human-Centric talep gecikmesi (s/kişi) |
|---:|---:|---:|
| 1.000, optimizer öncesi | 54,472 | 35,051 |
| 2.000 | 59,769 | 52,462 |
| 3.000 | 36,856 | 60,286 |
| 4.000 | 22,499 | 56,626 |
| 5.000 | **18,838** | **23,251** |

İki modelin de en iyi eğitilmiş checkpoint’i 5.000. adım oldu. Doğrulama gecikmesi özellikle Human-Centric modelde dalgalandı. Huber kaybında her 1.000 adımda hedef ağ güncellemelerine denk gelen sıçramalar görüldü. Bu sıçramalar tek başına bir politikanın doğrulama performansını açıklamaz.

### Ortak doğrulama metrikleri

Aşağıdaki değerler beş ayrılmış senaryo-seed çifti üzerindeki bölüm metriklerinin aritmetik ortalamasıdır. Klasik controller’lar aynı trafik seed’leri, süre ve ambulans ayarıyla pilotun bağlamını ölçmek için çalıştırıldı.

| Controller | Araç beklemesi (s/araç) | Kişi beklemesi (s/kişi) | Araç P95 (s) | Talep bazlı kişi gecikmesi (s/kişi) |
|---|---:|---:|---:|---:|
| Standard DQN | 17,364 | 18,072 | 47,11 | 19,645 |
| Human-Centric DQN | 23,902 | 21,625 | 71,11 | 23,251 |
| Fixed-Time | 21,941 | 22,688 | 72,68 | 23,527 |
| Density-Based | 16,562 | 18,254 | 52,76 | 19,628 |

Son Human-Centric politika `public_transport_heavy` koşusunda Standard modele göre kişi beklemesini 15,350 s’den 13,611 s’ye indirdi ve 897 yerine 974 yolcunun geçmesini sağladı. Beş senaryo ortalamasında ise Standard DQN daha düşük kişi beklemesine ulaştı. En büyük ters fark ambulanslı senaryoda görüldü. İki pilotun ambulans beklemesi bu doğrulama koşusunda 0 s ölçüldü. Human-Centric model 300 doğrulama kararının tamamında iki yön arasından yeşil talep etti, `keep` aksiyonunu seçmedi. Standard model `keep` aksiyonunu 51 kez önerdi. Aksiyon dağılımı ve senaryo farkları, sonraki eğitimde incelenecek davranışları gösterir. Beş doğrulama vakası ve bir eğitim seed’i kararlı yakınsama veya nihai performans değerlendirmesi için yetersizdir.

İki modelin ZIP özeti model kartıyla eşleşti ve kaydedilmiş ağırlıklar standart SB3 yükleyicisiyle CPU’da tekrar yüklendi. Yeniden çalıştırılan beş doğrulama vakası checkpoint metrikleriyle birebir eşleşti. `public_transport_heavy` ve `ambulance_emergency` için Gymnasium ve yerel `LearnedPolicyController` oturumlarında sinyal durumları, adalet olayları ve çalışma süresi dışındaki metrikler eşleşti. Replay dosyasında 5.000 önerilen aksiyon ile SB3’ün sakladığı 5.000 ödül denetlendi. Her replay’de 83 zaman sınırı işareti vardı.

## Artefaktlar, eğriler ve süre tahmini

- Pilot dizinleri `models/standard_dqn/pilot/s07-cpu/` ve `models/human_centric_dqn/pilot/s07-cpu/`. Her dizinde `best/` ve `last/` içinde `model.zip` ile `model_card.json` bulunur. Ham kayıtlar `steps`, `episodes`, `learning`, `validation` ve `run_metrics` dosyalarının CSV ve JSON sürümlerinde, çalıştırma özeti `summary.json` ve `experiment_notes.md` içinde bulunur. Ağırlıklar ve replay buffer Git dışında kalır. Uzun araştırma koşuları için `training_runs/` ayrı dizindir.
- Öğrenme eğrisi [grafik betiği](../reinforcement_learning/training/plot.py) ile kaydedilmiş JSON’dan üretilir. Matplotlib 3.11.2 yalnızca rapor için proje içi `.local-tools/s07-plot` dizininde kullanıldı. Eğitim bağımlılık listesi değişmedi. [Matplotlib 3.11.2](https://pypi.org/project/matplotlib/3.11.2/)

```bash
PYTHONPATH="$PWD/.local-tools/s07-plot" MPLCONFIGDIR="$PWD/.local-tools/s07-matplotlib-cache" \
  XDG_CACHE_HOME="$PWD/.local-tools/s07-plot-cache" \
  .venv/bin/python -m reinforcement_learning.training.plot \
  models/standard_dqn/pilot/s07-cpu models/human_centric_dqn/pilot/s07-cpu docs/assets/dqn_pilot_curves.svg
```

Nihai eğitim için başlangıç önerisi model başına **100.000 adım**. Pilot hızı doğrusal ölçeklenirse sadece eğitim yaklaşık **41 dakika Standard** ve **42 dakika Human-Centric** sürer. Nihai çalışmada checkpoint ve doğrulama aralığı 5.000 adım seçilirse, her modelde 20 doğrulama yaklaşık 2,5 dakika ekler. Checkpoint yazımı, büyüyen replay buffer ve CPU yükü toplam süreyi etkiler. Pilot, 50.000 kapasitedeki replay buffer’ın sadece ilk 5.000 geçişini doldurdu. Nihai koşu için bu ölçekleme bir tahmindir.

## Testler

S07’de 15 yeni test geçti. Tam Python regresyonu **154 başarılı, 1 atlanan ve 95 başarılı alt test** ile bitti. Atlanan test mevcut XQuartz GUI kontrolüdür. Starlette’in `httpx` kullanımdan kaldırma uyarısı devam ediyor.

## S07 sonrası aday optimizasyonu

Pilot artefaktları kendi dizinlerinde saklanır. Yeni çalışma, v1 ve v2 gözlemlerini, aynı aşamalı eğitim bütçesinde farklı vanilla DQN tariflerini ve 15 vakalı doğrulama panelini destekler. Checkpoint’ten devam ederken optimizer, replay buffer, rastgelelik durumu ve aktif bölüm yeniden yüklenir. [Optimizasyon komutları ve aday sonuçları](hyperparameter_optimization.md) · [Model seçimi](model_selection.md)

Steady tarifinin 10.000→30.000 adım devamında iki ailede de checkpoint bir kez yüklendi ve 500 bölüm tamamlandı. Regresyon, kısa kesintisiz ve kesintili CPU koşularında ağırlıkları ve replay aksiyonlarını karşılaştırır. Sürümler, CPU ortamı ve SUMO girdileri yeniden üretim koşullarının parçasıdır. Farklı donanım veya kütüphane sürümlerinde bit düzeyinde aynı ağırlıklar garanti edilmez. 1.000 eğitim bölümü aşıldığında trafik seed’leri 1000–1999 aralığında döner ve sonraki çevrimde seed ile senaryo eşleşmesi kaydırılır.

Optimizasyon sonrası tam Python regresyonu **161 başarılı, 1 atlanan, 95 başarılı alt test** verdi. İsteğe bağlı XQuartz GUI testi atlandı. Mevcut Starlette uyarısı ve beş eğitim günlüğünde birer SUMO acil frenleme uyarısı kaydedildi. Çalışma, güvenlik doğrulayıcısında sinyal ihlali hatası üretmedi. İki seçili artefaktın şeması, SHA-256 özeti ve yerel ambulans vakasında Gymnasium eşdeğerliği ayrıca doğrulandı. `pip check` uyumsuz paket bulmadı. İşletim sistemi süreç listesinde TrafficMind SUMO süreci kalmadı.

## Nihai eğitimden önce

Standard steady, araç ödülü ve v1 gözlemiyle 100.000 adımlık referans taramasına aday. Human-Centric için v1, kişi ödülü, soft katsayı 1,0 ve 90 s hard eşik seçilmiş referans. Sonucu belirleyen açık soru, kişi avantajının üç seed’de korunurken araç P95’in düşürülüp düşürülemediği. Bu nedenle 60 s eşiğinin aynı ağırlıklar üzerinde eşleşen bir ek doğrulaması, yeni bir ödül veya algoritma eklemeye göre daha doğrudan bir deney. Mixed ödülün tek seed avantajı önce çok seed’li ölçüm gerektiriyor.

İki ailede karşılaştırılabilir 100.000 adımlık bütçe, 10.000 adımda bir checkpoint ve sabit geliştirme toleransları önerilir. Erken checkpoint’ler seçimde kalır. Önceden ayrılan nihai trafik seed’leri 42–46, modeller ve çalışma anı ayarları sabitlenince açılır. Yeni uzun koşular için doğrulanmış hızdan türetilen iki işçili süre tahmini bir seed çifti için 20–25 dk, üç seed çifti için 60–75 dk. S07 pilot hızından yapılan eski tahmin yukarıda tarihsel karşılaştırma için tutulmaktadır. [Süre ölçümleri](hyperparameter_optimization.md)

## Nihai çalışma komutları

`final_study` runner, aynı çalışma kimliğinde tamamlanan eşik ve ödül kararlarını yeniden kullanır. Eğitim aralarında atomik checkpoint’ler ve kesinti durumunda devam bilgisi saklanır. Yeni bir yeniden üretim için ayrı çalışma kimliği gerekir. Süre bütçesi dolarsa tamamlanan checkpoint’ler korunur.

```bash
.venv/bin/python -m reinforcement_learning.training.final_study all \
  --study final-20261210-v1 --workers 2 --budget-minutes 135
```

DQN’in 100.000 adımlık eğitiminde yeni ağırlık ve yeni epsilon takvimi vardır. Epsilon 50.000 adımda 0,10 tabanına ulaşır. Replay büyümesi, optimizer güncelleme sayısı ve her checkpoint’te etkin takvim doğrulanır. Eğitimdeki `best/` yardımcı çıktısı talep gecikmesiyle sıralanır. Yayın kararını birleşik skor ve toleranslardan gelen ayrı seçim kaydı belirler. [Nihai seçim protokolü](final_training.md)

Nihai çalışma koduyla Python regresyonu 165 başarılı test ve 95 başarılı alt testle tamamlandı. İsteğe bağlı XQuartz testi atlandı. Starlette’in mevcut `httpx` uyarısı kaldı. Eski regresyon fixture’ları sabit seed içerebilir. Bu fixture’lar araştırma panellerine ve S10 sonuçlarına dahil edilmez.
