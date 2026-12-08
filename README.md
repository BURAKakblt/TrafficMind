# TrafficMind

TrafficMind, araç yoğunluğuna ek olarak araçlardaki kişi sayısını ve insanların
toplam bekleme süresini dikkate alan, SUMO ve pekiştirmeli öğrenme (RL) tabanlı
bir akıllı trafik yönetimi projesidir.

Bu depo **B02 – SUMO Trafik Simülasyonu** aşamasının temel senaryosunu içerir.
B01'de kurulan paket yapısı korunmuş; B02'de dört kollu kavşak, dönüş rotaları,
trafik ışığı fazları ve yeniden üretilebilir bir SUMO çalıştırıcısı eklenmiştir.
RL/DQN algoritmaları ve adaptif kontrol B03 ve sonraki aşamalara bırakılmıştır.

## Sorumluluklar

- **Burak:** SUMO simülasyonu, klasik kontrol algoritmaları, backend ve frontend
  altyapısı.
- **Sude:** RL ortamı, ödül tasarımı ve DQN algoritması.

## Teknolojiler

- Python 3.12
- Eclipse SUMO 1.29.0, TraCI ve sumolib
- FastAPI ve Uvicorn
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
backend/                    FastAPI uygulama sınırı
frontend/                   İlerideki istemci uygulaması için ayrılmış alan
models/                     Yerel model çıktıları (ağır dosyalar Git dışıdır)
experiments/                Tekrarlanabilir deney tanımları
tests/                      Ortam ve altyapı doğrulama testleri
docs/                       Mimari ve süreç belgeleri
```

## Kurulum

Bu komutlar proje kök dizininde çalıştırılmalıdır.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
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

`simulation/networks/basic_intersection.nod.xml`, `.edg.xml` ve `.con.xml`
dosyaları kavşağın kaynak tasarım girdileridir; `basic_intersection.net.xml`
çalıştırmayı tekrarlanabilir kılmak için depoya alınmış SUMO ağıdır.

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
- İnsan sayısı ve insan bekleme süresi, ileriki aşamalarda `simulation.metrics`
  tarafından tanımlanacak temel değerlendirme ölçütleridir.
- Kaynak ağ ve rota dosyaları sürüm kontrolüne alınır; üretilen SUMO çıktıları,
  deney sonuçları ve büyük model ağırlıkları alınmaz.

## Geliştirme sınırı

B02 yalnızca temel SUMO trafik senaryosunu ve çalıştırıcıyı kapsar. Sude'nin
sorumluluğundaki RL ortamı, ödül fonksiyonu ve DQN eğitimi bu aşamada
uygulanmamıştır.
