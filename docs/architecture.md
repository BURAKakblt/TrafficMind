# B01/B02 Mimari Sınırları

TrafficMind katmanları, simülasyon ayrıntılarının API ve ilerideki kullanıcı
arayüzünden bağımsız kalması için ayrılmıştır.

- `simulation.networks` ve `simulation.routes`: B02'nin ağ kaynaklarını ve
  dört yönlü kavşak rotalarını içerir.
- `simulation.scenarios`: SUMO yapılandırması ve trafik ışığı programını içerir.
- `simulation.run_simulation`: SUMO/TraCI sürecini başlatan, seed ve süreyi
  yöneten komut satırı adaptörüdür.
- `simulation.adapters`: SUMO ve TraCI erişimini ileride soyutlayacak sınırdır.
- `simulation.controllers`: RL dışındaki klasik sinyal kontrol yaklaşımlarına
  ayrılmıştır.
- `simulation.metrics`: araç metriklerinin yanında kişi sayısı ve insan bekleme
  süresi gibi insan-merkezli ölçümleri barındıracaktır.
- `reinforcement_learning`: Sude'nin ortam, ajan, ödül ve eğitim kodlarının
  sahibi olduğu alandır; B01'de yalnızca paket iskeleti bulunur.
- `backend`: uygulamanın HTTP sınırıdır. B02'de de yalnızca sağlık uç noktası
  vardır; simülasyon çalıştırma HTTP katmanına taşınmamıştır.

Üretilen simülasyon çıktıları ile eğitim ağırlıkları tekrar üretilebilir artefakt
olarak kabul edilir ve Git dışında tutulur. Ağ, rota ve senaryo tanımları ise
deneylerin izlenebilirliği için kaynak dosya olarak sürüm kontrolüne alınır.
