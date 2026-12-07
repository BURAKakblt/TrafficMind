# B01 Mimari Sınırları

TrafficMind katmanları, simülasyon ayrıntılarının API ve ilerideki kullanıcı
arayüzünden bağımsız kalması için ayrılmıştır.

- `simulation.adapters`: SUMO ve TraCI erişimini soyutlayacak sınırdır.
- `simulation.controllers`: RL dışındaki klasik sinyal kontrol yaklaşımlarına
  ayrılmıştır.
- `simulation.metrics`: araç metriklerinin yanında kişi sayısı ve insan bekleme
  süresi gibi insan-merkezli ölçümleri barındıracaktır.
- `reinforcement_learning`: Sude'nin ortam, ajan, ödül ve eğitim kodlarının
  sahibi olduğu alandır; B01'de yalnızca paket iskeleti bulunur.
- `backend`: uygulamanın HTTP sınırıdır. B01'de yalnızca sağlık uç noktası
  vardır ve hiçbir simülasyon başlatmaz.

Üretilen simülasyon çıktıları ile eğitim ağırlıkları tekrar üretilebilir artefakt
olarak kabul edilir ve Git dışında tutulur. Ağ, rota ve senaryo tanımları ise
deneylerin izlenebilirliği için kaynak dosya olarak sürüm kontrolüne alınır.
