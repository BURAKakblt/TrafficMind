# TrafficMind

TrafficMind, araç yoğunluğuna ek olarak araçlardaki kişi sayısını ve insanların
toplam bekleme süresini dikkate alan, SUMO ve pekiştirmeli öğrenme (RL) tabanlı
bir akıllı trafik yönetimi projesidir.

Bu depo B01–B12 aşamalarını içerir: paket yapısı (B01), dört kollu SUMO
kavşağı ve çalıştırıcı (B02), TraCI adaptörü ile güvenli sinyal kontrol katmanı
(B03), yeniden üretilebilir trafik senaryoları (B04), klasik kontrol
algoritmaları (B05), ambulans öncelik mekanizması (B06), metrik/deney
kayıt sistemi (B07), yapay zekâ entegrasyon altyapısı (B08), FastAPI
backend'i (B09), React kontrol merkezi (B10), son testler (B11) ve teslim
belgeleri (B12). S08–S09 ile iki eğitilmiş DQN modeli CPU üzerinde canlı
simülasyonda ve deney çalıştırıcısında kullanılabilir.
[Canlı demo](docs/demo_guide.md) · [RL entegrasyonu](docs/rl_integration.md)

## Sorumluluklar

- **Burak:** SUMO simülasyonu, klasik kontrol algoritmaları, backend ve frontend
  altyapısı.
- **Sude:** RL ortamı, ödül tasarımı ve DQN algoritması.

## Teknolojiler

- Python 3.12
- Eclipse SUMO 1.29.0, TraCI ve sumolib
- FastAPI, Uvicorn ve websockets
- React, TypeScript, Vite ve Recharts (Node.js 22, npm)
- NumPy ve Pandas
- Pytest

## Dizin yapısı

```text
simulation/                 SUMO entegrasyonu ve simülasyon katmanı
  adapters/                 SUMO/TraCI sınırındaki adaptörler
  controllers/              Klasik kontrol stratejileri
  metrics/                  İnsan-merkezli metrikler
  networks/                 Sürüm kontrollü SUMO ağ kaynakları
  routes/                   Sürüm kontrollü rota kaynakları
  scenarios/                Senaryo yapılandırmaları
reinforcement_learning/     Sude'nin RL bileşenleri için ayrılmış paket
  environments/ agents/ rewards/ training/
backend/                    FastAPI backend'i (REST + WebSocket)
frontend/                   React + TypeScript kontrol merkezi (B10)
models/                     İki nihai model paketi ve Git dışındaki eğitim çıktıları
experiments/                Tekrarlanabilir deney tanımları
tests/                      Ortam ve altyapı doğrulama testleri
docs/                       Mimari ve süreç belgeleri
```

## Kurulum

Bu komutlar proje kök dizininde çalıştırılmalıdır. Projeyi iCloud, OneDrive
veya Dropbox ile eşitlenen bir klasöre koymayın. SUMO 1.29 ayrıca kurulmaz,
`eclipse-sumo` pip paketiyle gelir.

macOS / Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

Windows (PowerShell; README'deki `.venv/bin/python` yerine, ortam
etkinken `python` kullanın):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

Kurulumdan sonra temel altyapı ve B02 XML kontrollerini çalıştırın:

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_b02_simulation.py' -v
```

## B02 SUMO senaryosu

Senaryo dosyaları aşağıdaki konumlardadır:

```bash
simulation/networks/basic_intersection.net.xml   # sürüm kontrollü ağ
simulation/routes/basic_intersection.rou.xml     # araç tipleri, rotalar, akışlar
simulation/scenarios/basic_intersection.sumocfg  # çalışma yapılandırması
simulation/scenarios/basic_intersection.tll.xml  # güvenli TLS programı
```

Kavşakta kuzey, güney, doğu ve batı girişleri bulunur. Her giriş için düz, sağ
ve sol dönüş rotaları tanımlıdır. Trafik ışığı programı 30 saniye yeşil, 4 saniye
sarı ve 2 saniye all-red güvenlik aralıklarını doğu-batı ve kuzey-güney yönleri
için sırayla uygular. Otomobil, otobüs ve ambulans vType'ları renk, boyut, hız
ve varsayılan kişi sayılarıyla tanımlanmıştır (sırasıyla 1, 40, 2).

Headless çalıştırma (önerilen):

```bash
.venv/bin/python -m simulation.run_simulation --duration 300 --seed 42
```

Süre, seed ve kişi varsayımları değiştirilebilir:

```bash
.venv/bin/python -m simulation.run_simulation \
  --duration 600 --seed 7 \
  --car-passengers 1 --bus-passengers 40 --ambulance-passengers 2
```

Grafik arayüz yalnızca yerel bir display zaten mevcutsa isteğe bağlıdır; bu proje
XQuartz kurulumu gerektirmez:

```bash
.venv/bin/python -m simulation.run_simulation --duration 300 --seed 42 --gui
```

`simulation/networks/basic_intersection.nod.xml`, `.edg.xml`, `.con.xml` ve
`.netccfg` dosyaları kavşağın kaynaklarıdır; `basic_intersection.net.xml` bu
kaynaklardan `netconvert` ile üretilir ve depoya alınır. Kuzey +y, doğu +x
yönündedir. Doğu ve batı girişleri 3 şeritli (sağ, düz, sol), kuzey ve güney
girişleri 2 şeritlidir (sağ+düz, sol). Her kolda sınıra uzanan kısa bir besleme
(`*_feeder_*`) kenarı bulunur. Kaynaklar değişirse ağı yeniden üretin:

```bash
.venv/bin/python -m simulation.build_network          # net.xml'i yeniden üretir
.venv/bin/python -m simulation.build_network --check  # güncel mi kontrol eder
```

`run_simulation` her adımda araç bekleme süresini vType kişi sayısıyla çarpar ve
`total_waiting_person_seconds` değerini JSON olarak yazdırır. `--seed` aynı
tohumla aynı araç akışlarının yeniden üretilmesini sağlar.

## B03 TraCI ve simülasyon kontrolü

`simulation.adapters.SumoSimulation` SUMO yaşam döngüsünü (başlatma, adım,
durum, sıfırlama, kapatma) yönetir ve JSON'a çevrilebilir `SimulationSnapshot`
döndürür. Trafik ışığı değişiklikleri yalnızca
`simulation.controllers.signal_controller.SafeSignalController` üzerinden talep
edilir; minimum yeşil, sarı ve all-red geçişleri ile ağdaki `foes` matrisine
dayalı çakışma kontrolü bu katmanda zorunludur.

```python
from simulation.adapters import SimulationSettings, SumoSimulation

with SumoSimulation(SimulationSettings(seed=42)) as sim:
    sim.start()
    sim.step(15)
    sim.request_phase("east-west-green")
    print(sim.step(10).to_json(indent=2))
```

```bash
.venv/bin/python -m simulation.run_traci_demo --duration 60 --seed 42
.venv/bin/python -m unittest tests.test_b02_simulation tests.test_b03_traci -v
```

## Mimari ilkeleri

- SUMO entegrasyonu `simulation` altında, HTTP sınırı `backend` altında tutulur.
- RL/DQN geliştirmesi yalnızca `reinforcement_learning` altında yapılacaktır.
- İnsan sayısı ve insan bekleme süresi `simulation.metrics` tarafından tek
  kaynaktan hesaplanan temel değerlendirme ölçütleridir (bkz. docs/metrics.md).
- Kaynak ağ ve rota dosyaları sürüm kontrolüne alınır; üretilen SUMO çıktıları,
  deney sonuçları ve büyük model ağırlıkları alınmaz.

## B04 trafik senaryoları

Senaryolar `simulation/scenarios` paketinde tanımlanır ve merkezi kayıttan
(`DEFAULT_REGISTRY`) benzersiz kimlikle seçilir.

> **Not:** Geliş oranları, otobüs oranları, dönüş oranları ve yolcu sayıları
> farklı trafik koşulları oluşturmak için seçilmiş **simülasyon
> varsayımlarıdır**; gerçek şehir ölçümleri değildir.

| Kimlik | Açıklama | Varsayılan talep (araç/saat) | Otobüs | Süre |
|---|---|---|---|---|
| `balanced_traffic` | Dört yönde dengeli, orta yoğunluk | K/G/D/B: 450 | %5 | 600 s |
| `unbalanced_traffic` | Bir yönde yüksek, diğerlerinde düşük/orta | K 950, G 400, D 200, B 200 | %5 | 600 s |
| `public_transport_heavy` | Doğu-batı aksı az araçlı ama otobüs ağırlıklı | K/G 500 (%4 otobüs), D/B 240 (%40 otobüs) | karışık | 600 s |
| `rush_hour` | Dört yönde yüksek talep, uzun kuyruklar | K/G/D/B: 850 | %8 | 900 s |
| `ambulance_emergency` | Orta-yoğun trafikte belirli anda ambulans | K/G/D/B: 600, ambulans batıdan t=180 s, düz | %5 | 600 s |

Varsayılan dönüş oranları sağ/düz/sol = 0,2/0,6/0,2, yolcu sayıları
otomobil 1, otobüs 40, ambulans 2, seed 42 ve yoğunluk çarpanı 1,0'dır.
Ambulans önceliği uygulanmaz; bu B06 aşamasının konusudur.

Araçlar her yön için ayrı, seed'li bir rastgele akıştan (Poisson gelişleri)
tek tek üretilir ve `simulation/scenarios/generated/` altına yazılır (Git
dışı). Aynı senaryo, parametreler ve seed her zaman bayt bayt aynı rota
dosyasını üretir; dosya adı parametrelerin özetini (fingerprint) içerir. Bu
sayede farklı kontrol algoritmaları aynı trafik talebiyle karşılaştırılabilir.

```bash
.venv/bin/python -m simulation.run_simulation --list-scenarios
.venv/bin/python -m simulation.run_simulation --scenario balanced_traffic --duration 300 --seed 42
.venv/bin/python -m simulation.run_simulation --scenario unbalanced_traffic --duration 300 --seed 42
.venv/bin/python -m simulation.run_simulation --scenario public_transport_heavy --duration 300 --seed 42
.venv/bin/python -m simulation.run_simulation --scenario rush_hour --duration 900 --seed 42
.venv/bin/python -m simulation.run_simulation --scenario ambulance_emergency --duration 300 --seed 42 \
  --ambulance-approach north --ambulance-time 90 --ambulance-turn left
```

Diğer parametreler: `--density 1.3`, `--bus-share 0.2`,
`--turn-ratios 0.25,0.5,0.25`, `--arrival-rate north=900` (tekrarlanabilir),
`--car-passengers`, `--bus-passengers`, `--ambulance-passengers`. Geçersiz
değerler (ör. toplamı 1 olmayan dönüş oranları, [0,1] dışındaki otobüs oranı,
süre dışındaki ambulans zamanı) hata mesajıyla reddedilir.

Python'dan `SumoSimulation` ile:

```python
from simulation.adapters import SumoSimulation
from simulation.scenarios import build_settings, get_scenario

scenario = get_scenario("rush_hour").with_overrides(seed=7, density=1.2)
with SumoSimulation(build_settings(scenario)) as sim:
    sim.start()
    snapshot = sim.step(120)
```

Testler:

```bash
.venv/bin/python -m unittest tests.test_b02_simulation tests.test_b03_traci tests.test_b04_scenarios -v
```

## B05 klasik trafik kontrol algoritmaları

Tüm algoritmalar `simulation.controllers.base.TrafficController` arayüzünü
uygular: gözlemi (`IntersectionState`) alır, `ControlDecision` (istenen yeşil
faz veya "koru") döndürür. Algoritmalar TraCI'ye hiç erişmez; çalıştırıcı
kararları `SafeSignalController.request_phase` üzerinden iletir. Böylece
minimum yeşil, sarı (4 s), all-red (2 s) ve çakışma kuralları her algoritma
için (ileride DQN dahil) zorunlu kalır.

| Kimlik | Karar mekanizması | Parametreler (varsayılan) |
|---|---|---|
| `fixed_time` | KG ve DB sırayla yeşil alır; trafik ve yolcu sayısını dikkate almaz. Varsayılanlarla B02 SUMO programıyla birebir aynı sinyal dizisini ve sonuçları üretir (72 s döngü). | `green_s=30` (tek değer ya da grup başına `30,25`) |
| `density_based` | Araç odaklı referans algoritma; yolcu sayısını kullanmaz. | `min_green_s=10`, `max_green_s=60`, `decision_interval_s=5`, `queue_weight=1.0`, `moving_weight=0.5`, `switch_margin=2.0`, `max_red_s=90` |

`density_based` karar formülü, her faz grubu `g` için:

```text
skor(g) = Σ (a ∈ g)  queue_weight × kuyruktaki_araç(a) + moving_weight × (araç(a) − kuyruktaki_araç(a))
```

Kuyruktaki araç, giriş yolunda 0,1 m/s altındaki araçtır. Karar yalnızca her
`decision_interval_s` saniyede ve yeşil oturmuşken verilir. Kurallar sırasıyla:

1. Yeşil süresi `min_green_s` altındaysa korunur.
2. **Adalet:** Araç bekleyen ve en az `max_red_s` süredir yeşil almamış grup
   yeşil alır.
3. Yeşil süresi `max_green_s` değerine ulaştıysa ve başka grupta araç varsa
   geçiş yapılır (iki gruplu programda kırmızı süre en fazla 60 + 6 s olur).
4. Aktif grupta hiç araç yoksa ve başka grupta varsa geçiş yapılır.
5. `skor(diğer) > skor(aktif) + switch_margin` ise geçiş yapılır (histerezis).
6. Aksi hâlde korunur. Eşit skor aktif grubu değiştirmez; diğer gruplar
   arasındaki eşitlikte program sırası belirleyicidir (deterministik).

```bash
.venv/bin/python -m simulation.run_simulation --list-controllers
.venv/bin/python -m simulation.run_simulation --scenario balanced_traffic --controller fixed_time --duration 300 --seed 42
.venv/bin/python -m simulation.run_simulation --scenario balanced_traffic --controller density_based --duration 300 --seed 42
.venv/bin/python -m simulation.run_simulation --scenario rush_hour --controller density_based \
  --controller-param max_green_s=50 --controller-param switch_margin=3
```

`--controller` verilmezse B02 davranışı (SUMO'nun sabit programı) sürer.

### Ön karşılaştırma

```bash
.venv/bin/python -m simulation.compare_controllers --duration 300 --seed 42
.venv/bin/python -m simulation.compare_controllers --scenarios public_transport_heavy --controllers sumo_program fixed_time density_based
```

Aynı senaryo, seed, süre ve rota dosyasıyla (aynı trafik talebi) çalışır.
`not_departed` planlanıp ağa giremeyen araçlardır: `blocked` giriş yolu dolu
olduğu için bekleyenler, `not_due` kalkış zamanı son (simüle edilmeyen) adıma
denk gelenlerdir. **Bu tek seed'li bir ön değerlendirmedir;** nihai deney ve
metrik altyapısı B07'de geliştirilecektir.

Testler:

```bash
.venv/bin/python -m unittest tests.test_b02_simulation tests.test_b03_traci tests.test_b04_scenarios tests.test_b05_controllers tests.test_b06_emergency -v
```

## B06 ambulans öncelik mekanizması

`simulation.controllers.emergency` algoritmalardan bağımsız bir katmandır.
`PriorityAwareController` herhangi bir controller'ı (fixed_time,
density_based, ileride DQN) sarar: normalde seçili algoritma karar verir;
öncelik aktifken ambulansın fazını katman ister ve algoritma yalnızca
zamanlayıcılarını günceller (`observe`). Her iki durumda da tüm talepler
`SafeSignalController` üzerinden gider; minimum yeşil, sarı ve all-red asla
atlanmaz. Bu nedenle kırmızı yöndeki ambulans, mevcut yeşil minimum süresini
doldurup 4 s sarı + 2 s all-red geçtikten sonra yeşil alır.

Bir ambulansın yaşam döngüsü:

1. **Algılama:** Giriş yolunda, durma çizgisine `detection_distance_m` kadar
   yaklaşınca algılanır. Rotasından çıkış yönü bulunur; hareketin (giriş →
   çıkış) tüm sinyal bağlantılarını yeşil yapan faz seçilir. Böyle bir faz
   yoksa (ör. U dönüşü) öncelik verilmez (`unsupported`).
2. **Öncelik:** Fazı her adımda talep edilir. Faz yeşilse korunur ve
   algoritmanın kuyruğa aldığı başka bir geçiş iptal olur; kırmızıysa güvenli
   geçiş başlatılır veya süren geçiş yönlendirilir.
3. **Bırakma:** Ambulans çıkış yolunda `clearance_distance_m` ilerleyince
   (`cleared`), simülasyondan kaybolunca (`lost`) ya da `max_priority_s`
   dolunca (`timed_out`) öncelik biter ve normal algoritma devam eder. Geçmiş
   ambulans yeniden öncelik oluşturmaz.
4. **Birden fazla ambulans:** Öncelik, alan ambulans geçene kadar ondadır
   (yapışkan). Sonraki ambulans politika ile seçilir: `nearest` (durma
   çizgisine en yakın, eşitlikte araç kimliği) ya da `first_detected` (ilk
   algılanan, eşitlikte mesafe ve kimlik).

| Parametre | Varsayılan | CLI |
|---|---|---|
| `enabled` | kapalı (CLI) / açık (sınıf) | `--ambulance-priority` |
| `detection_distance_m` | 150 m | `--priority-detection-distance` |
| `max_priority_s` | 120 s | `--priority-max-time` |
| `policy` | `nearest` | `--priority-policy` |
| `clearance_distance_m` | 10 m (5,5 m'lik ambulansın arkası kavşaktan çıkar) | `--priority-clearance-distance` |

Varsayımlar: Ambulans vClass `emergency` olan araçtır. Bu programdaki tüm
yeşiller izinli (`g`) olduğundan dönüş yapan ambulans SUMO'nun geçiş hakkı
kurallarına göre çakışan akışa yol verir (`protected_movement: false`).
Ambulansa özel SUMO ayrıcalıkları (bluelight cihazı) kullanılmaz.

```bash
.venv/bin/python -m simulation.run_simulation --scenario ambulance_emergency --controller fixed_time --duration 300 --seed 42 --ambulance-priority
.venv/bin/python -m simulation.run_simulation --scenario ambulance_emergency --controller density_based --duration 300 --seed 42 --ambulance-priority
# Öncelik kapalı karşılaştırma için aynı komut --ambulance-priority olmadan:
.venv/bin/python -m simulation.run_simulation --scenario ambulance_emergency --controller fixed_time --duration 300 --seed 42
# Dört deney (iki algoritma × öncelik kapalı/açık), aynı trafik talebiyle:
.venv/bin/python -m simulation.compare_ambulance_priority --duration 300 --seed 42
.venv/bin/python -m simulation.compare_ambulance_priority --duration 300 --seed 42 --ambulance-approach north --ambulance-time 40
```

Çıktıdaki `metrics.emergency` her ambulans için algılanma, öncelik talebi,
yeşil, kavşağa giriş ve geçiş zamanlarını; öncelik süresini; toplam bekleme
süresini ve sonucu içerir. `non_emergency_waiting_person_seconds` ambulans
dışındaki herkesin beklemesini gösterir. Ambulanslar öncelik kapalıyken de
izlenir. Bunlar tek seed'li ön sonuçlardır; nihai değerlendirme B07'dedir.

## B07 metrik ve deney kayıt sistemi

Tüm koşu metrikleri tek kaynaktan, `simulation.metrics.MetricsCollector`
ile hesaplanır. Hesaplanan gruplar: bekleme (araç/insan; toplam/ortalama),
adalet (maksimum, P95, eşik aşımı), yönlere göre bekleme ve kuyruk, geçen
ve rotasını tamamlayan araç/yolcu, giriş gecikmesi ve talep bazlı gecikme,
ambulans ve CO₂. Formüller, birimler ve sınırlamalar
[docs/metrics.md](docs/metrics.md) dosyasındadır. Önceki `RunMetrics`
alanları bu rapordan türetilir; B05/B06 sonuçları değişmemiştir.

Deneyler `experiments` paketiyle çalıştırılır. Her koşu ayrı bir süreçte ve
zaman aşımıyla yürür; başarısız koşu kaydedilir, diğerleri devam eder.
Aynı senaryo ve seed için tüm controller'lar aynı rota dosyasını kullanır
(fingerprint ve SHA-256 ile doğrulanır).

```bash
.venv/bin/python -m experiments.run_experiments \
  --scenarios balanced_traffic unbalanced_traffic public_transport_heavy \
  --controllers fixed_time density_based --seeds 42 43 44 45 46 --duration 300
# Var olan bir gruba ekleme (başarılı koşular atlanır) ve ambulans önceliği:
.venv/bin/python -m experiments.run_experiments --group b07-preliminary \
  --scenarios rush_hour --seeds 42 43 44 --duration 300
.venv/bin/python -m experiments.run_experiments --scenarios ambulance_emergency \
  --seeds 42 43 --ambulance-priority both --group amb-check
# Yalnızca özet dosyalarını yeniden üret:
.venv/bin/python -m experiments.run_experiments --group b07-preliminary --summarize-only
```

Diğer seçenekler: `--waiting-threshold 90`, `--timeout 120`,
`--reference fixed_time`, `--no-resume`.

Çıktılar `experiments/results/<grup>/` altına yazılır (Git dışıdır):

| Dosya | İçerik |
|---|---|
| `runs.jsonl` | Her deneme için tam JSON kaydı: kimlikler, zamanlar, durum/hata, senaryo/controller/öncelik parametreleri, yolcu varsayımları, talep fingerprint'i ve rota hash'i, Python/SUMO sürümleri, git commit'i ve çalışma ağacının temizliği, metrikler |
| `results.csv` | Deney başına bir satır (en son deneme); metrikler `metrics.waiting.mean_person_waiting_s` gibi düzleştirilmiş sütunlardır, ölçülemeyen değer boş hücredir |
| `summary.json` / `summary.csv` | Senaryo × controller için ortalama, standart sapma, min, maks, başarılı koşu sayısı ve `fixed_time`'a göre aynı seed'le eşleştirilmiş, yöne duyarlı iyileşme yüzdesi |
| `experiment_notes.md` | Komutlar, parametreler, ortam, talep tutarlılığı, sonuç tabloları, araç/insan bekleme farkı ve sınırlamalar |
| `group.json` | Grubun oluşturulma zamanı ve çağrı geçmişi |

Testler:

```bash
.venv/bin/python -m unittest tests.test_b02_simulation tests.test_b03_traci tests.test_b04_scenarios tests.test_b05_controllers tests.test_b06_emergency tests.test_b07_metrics -v
```

## B08 yapay zekâ entegrasyon altyapısı

`simulation.environment.TrafficSignalEnv`, algoritmadan bağımsız ve RL uyumlu
bir arayüz sunar: `reset(seed)`, `step(action)`, `get_observation()`,
`get_metrics()`, `close()`. Mevcut simülasyon, güvenlik katmanı, ambulans
önceliği ve B07 metrikleri aynen kullanılır.

- **Gözlem:** Sabit sıralı ve sürümlü iki profil vardır. `standard_v1` (36
  özellik, araç odaklı) ve `human_centric_v1` (aynı 36 + 8 yolcu özelliği).
- **Aksiyon:** `two_phase_v1`: 0 koru, 1 kuzey-güney yeşili, 2 doğu-batı
  yeşili. Aksiyonlar yalnızca güvenlik katmanına talep olarak gider;
  varsayılan karar aralığı 5 s'dir.
- **Ödül verileri:** Her adım `RewardSignals` (bekleme, kuyruk, geçiş, giriş
  gecikmesi, faz ve ambulans farkları) verir. Ödüller [ayrı belgelenir](docs/reward_design.md).
- **Controller kaydı:** `fixed_time`, `density_based`, `standard_dqn`,
  `human_centric_dqn`. DQN modlarının kullanılabilirliği nihai paketin ve
  RL bağımlılıklarının doğrulanmasıyla belirlenir.

Ayrıntılar: [docs/simulation_interface.md](docs/simulation_interface.md),
[docs/ai_integration.md](docs/ai_integration.md).

```bash
.venv/bin/python -m simulation.run_simulation --list-controllers
.venv/bin/python -m unittest tests.test_b02_simulation tests.test_b03_traci tests.test_b04_scenarios tests.test_b05_controllers tests.test_b06_emergency tests.test_b07_metrics tests.test_b08_environment -v
```

## B09 backend (FastAPI)

`backend.main:create_app()` simülasyonu, controller'ları, canlı verileri ve
deney sonuçlarını HTTP ve WebSocket üzerinden sunar. Yalnızca yerel kullanım
içindir; kimlik doğrulama, veritabanı veya Docker yoktur.

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
# Swagger UI: http://127.0.0.1:8000/docs   OpenAPI: /openapi.json
```

- **Simülasyon yönetimi:** Tek aktif simülasyon, tek bir worker thread'inde
  çalışır; TraCI'ye yalnızca bu thread erişir ve event loop bloke olmaz.
  Durumlar: `idle`, `running`, `paused`, `stopped`, `completed`, `error`.
  `start`, `pause`, `resume`, `stop`, `reset` ve `speed` komutları vardır.
  `speed` yalnızca oynatma hızını değiştirir; adım süresi ve metrikler aynı
  kalır.
- **Kontrol döngüsü:** `run_controlled`'ın döngüsü
  `simulation.controllers.runner.ControlledSession` sınıfına çıkarıldı.
  Backend ve deneyler aynı döngüyü kullanır; `run_controlled` sonuçları
  değişmemiştir.
- **REST:** `/api/health`, `/api/scenarios`, `/api/controllers`,
  `/api/simulation/*` (kontrol, `status`, `state`, `metrics`),
  `/api/experiments` (B07 sonuçlarını salt okunur verir, çoklu seed özeti
  sunar) ve `/api/network` (kavşak geometrisi). B01'in `/health` uç noktası
  uyumluluk için korunmuştur.
- **WebSocket:** `/ws/simulation`, sürümlü zarfla `hello`, `status`,
  `frame` (en fazla 10/s), `completed`, `error` ve `pong` mesajları gönderir.
  Yavaş istemcilerin kuyruğu sınırlıdır.
- **Hatalar:** Tek tip `{"error": {code, message, details}}` gövdesi
  kullanılır. Duruma uymayan komutlar ve kullanılamayan DQN controller'ları
  `409`, geçersiz istekler `422` döner.
- **Yapılandırma:** `TRAFFICMIND_CORS_ORIGINS`, `TRAFFICMIND_RESULTS_ROOT`.

Ayrıntılar, örnek istekler ve frontend entegrasyon notları:
[docs/backend.md](docs/backend.md). API testleri FastAPI `TestClient`
kullanır (`httpx`, `requirements.txt`'e eklendi).

```bash
.venv/bin/python -m pytest tests/test_b09_backend.py -v
.venv/bin/python -m pytest -q   # B01–B09 tüm testler
```

## B10 React frontend

`frontend/` altındaki React + TypeScript + Vite uygulaması, B09 API'si ve
`/ws/simulation` üzerinden çalışan Türkçe, açık temalı bir kontrol merkezidir:

- **Canlı Simülasyon:** Gerçek SUMO geometrisinden çizilen SVG kavşak,
  gerçek araç konumları ve yönleri, canlı trafik ışıkları ve ambulans
  durumu. Kontrol paneli (senaryo, algoritma, seed, süre, yoğunluk, hız,
  yolcu sayıları, ambulans önceliği; başlat, duraklat, devam, durdur,
  sıfırla), anlık ve birikimli metrikler ile canlı Recharts grafikleri.
- **Deney Sonuçları:** B07 deney grupları, çoklu seed ortalama ± standart
  sapma, referansa göre eşleştirilmiş yüzde değişimler, ambulans önceliği
  açık/kapalı karşılaştırması ve ayrı listelenen başarısız koşular. Sonuç
  yoksa deney çalıştırma komutu gösterilir.
- **Proje Hakkında:** Amaç, insan merkezli yaklaşım, teknolojiler, dört
  algoritma, varsayımlar ve sınırlamalar.

Algoritmaların kullanılabilirliği backend'den okunur. DQN paketlerini klondan
yeniden eğitim olmadan kullanmak için `requirements-rl.txt` dosyasını kurun.
Yayımlanan iki paket `models/<controller_id>/final/final-20261210-v1/`
altında yer alır. Canlı panel model sürümünü, öneriyi, müdahaleleri ve gerçek
sinyal fazını gösterir.

Kurulum ve çalıştırma (iki terminal):

```bash
# 1) Backend (proje kökü)
.venv/bin/python -m pip install -r requirements.txt -r requirements-rl.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 2) Frontend
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Üretim derlemesi ve önizleme:

```bash
cd frontend
npm run build      # TypeScript kontrolü + frontend/dist/
npm run preview    # http://127.0.0.1:5173
```

API adresi `frontend/.env` içinde `VITE_API_BASE_URL` (varsayılan
`http://127.0.0.1:8000`) ve isteğe bağlı `VITE_WS_URL` ile değiştirilebilir;
örnek: `frontend/.env.example`. `node_modules/` ve `dist/` Git dışıdır,
`package-lock.json` sürüm kontrolündedir. Ayrıntılar:
[docs/frontend.md](docs/frontend.md).

## B11 son testler

```bash
.venv/bin/python -m pytest -q        # 92 passed, 1 skipped (XQuartz gerektiren GUI testi)
cd frontend && npm test              # 23 frontend birim testi
cd frontend && npm run build         # TypeScript kontrolü + derleme
```

B11'de eklenen testler şunları doğrular:

- gerçek Uvicorn sunucusunda WebSocket bağlantısı,
- Windows'ta SUMO dosya adlarının bulunması,
- web formundan gelen algoritma parametrelerinin backend'de doğrulanması,
- betikli bir sahte DQN kaydıyla model entegrasyon yolunun tamamı
  (API → canlı koşu → deney alt süreçleri).

Bu sırada düzeltilen hatalar:

- Model dosyası yokken dönen düz 500 cevabı artık tek tip 409 hata
  gövdesi.
- Windows'ta SUMO ve `netconvert` bulunamıyordu.
- Deney ekranında yanlış "karşılaştırılan algoritma" sayısı ve aynı
  görünen grafik etiketleri.
- Tam ekran ve kopyalama hata yönetimi; grafik penceresinde klavye odağı.

Ayrıntılar: [docs/testing.md](docs/testing.md).

## B12 teslim belgeleri

| Belge | İçerik |
|---|---|
| [docs/handoff.md](docs/handoff.md) | Sude için kurulumdan DQN entegrasyonuna ve nihai karşılaştırmaya kadar adım adım rehber (S01–S11) |
| [docs/architecture.md](docs/architecture.md) | Katmanlar, veri akışı, ilkeler, sahiplik |
| [docs/simulation_interface.md](docs/simulation_interface.md) | RL ortamı, gözlem profilleri, aksiyonlar |
| [docs/ai_integration.md](docs/ai_integration.md) | Model kartı, yükleyici, controller kaydı, hata davranışı |
| [docs/metrics.md](docs/metrics.md) | Metrik formülleri ve istatistik |
| [docs/backend.md](docs/backend.md), [docs/frontend.md](docs/frontend.md) | Web uygulaması |
| [docs/testing.md](docs/testing.md) | Test kapsamı ve doğrulanan akışlar |
| [docs/rl_integration.md](docs/rl_integration.md) · [docs/demo_guide.md](docs/demo_guide.md) | S08–S09 modeli, canlı demo ve sorun giderme |

## Geliştirme sınırı

B01–B12 altyapısı ile S01–S09 RL geliştirmeleri tamamlandı. Nihai karşılaştırma
ve akademik değerlendirme S10 aşamasına ayrıldı.
