# TrafficMind

TrafficMind, araç yoğunluğuna ek olarak araçlardaki kişi sayısını ve insanların
toplam bekleme süresini dikkate alan, SUMO ve pekiştirmeli öğrenme (RL) tabanlı
bir akıllı trafik yönetimi projesidir.

Bu depo şu anda **B01 – Proje Altyapısı** aşamasındadır. Bu aşama proje yapısını,
tekrarlanabilir Python ortamını ve temel doğrulamaları sağlar; trafik senaryosu,
simülasyon mantığı veya RL/DQN algoritması içermez.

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

Kurulumdan sonra temel ortam kontrollerini çalıştırın:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## SUMO doğrulaması

`eclipse-sumo` paketi SUMO çalıştırılabilirlerini sanal ortama yerleştirir:

```bash
.venv/bin/sumo --version
.venv/bin/sumo-gui
.venv/bin/netedit
```

macOS'ta `sumo-gui` ve `netedit`, X11 desteği için **XQuartz** gerektirir.
XQuartz'ı resmi dağıtımından veya aşağıdaki Homebrew komutuyla kurun; yükleyici
macOS yönetici parolasını isteyebilir:

```bash
brew install --cask xquartz
```

Kurulumdan sonra XQuartz'ı açın ve gerekirse oturumu kapatıp yeniden açın. Grafik
araçları bir pencere açtığı için testler, yalnızca XQuartz bulunduğunda onların
`--version` çağrısını çalıştırır. Headless `sumo` doğrulaması her ortamda çalışır.

## Mimari ilkeleri

- SUMO entegrasyonu `simulation` altında, HTTP sınırı `backend` altında tutulur.
- RL/DQN geliştirmesi yalnızca `reinforcement_learning` altında yapılacaktır.
- İnsan sayısı ve insan bekleme süresi, ileriki aşamalarda `simulation.metrics`
  tarafından tanımlanacak temel değerlendirme ölçütleridir.
- Kaynak ağ ve rota dosyaları sürüm kontrolüne alınır; üretilen SUMO çıktıları,
  deney sonuçları ve büyük model ağırlıkları alınmaz.

## Geliştirme sınırı

B01, altyapı aşamasıdır. B02 başlamadan ağ, rota veya trafik senaryosu; Sude'nin
alanı olan RL ajanı, ödül fonksiyonu veya DQN eğitimi eklenmemelidir.
