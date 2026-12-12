# TrafficMind V2 reward ve gözlem

Temel maliyet `R = −[(Wₚ+Bₚ) + wᵥ(Wᵥ+Bᵥ) + w_f A/T]/500` şeklindedir. `W` ağ içi bekleme, `B` çıkıştan önce girişte kalma beklemesi ve `A` eşik üstü araç bekleme integralidir. Kişi maliyeti kişi·s, araç bileşenleri araç·s, eşik üstü integral araç·s² birimindedir. `wᵥ` ve `w_f`, araç·s başına kişi eşdeğeri olarak kullanılır. Ağa giremeyen talep ardışık zaman adımlarında sayılır. Böylece girişte tutmak bekleme maliyetini gizlemez.

| Eğitim kolu | Araç ağırlığı | Tail ağırlığı |
|---|---:|---:|
| Saf kişi bileşeni ve V1 soft ceza | 0 | 1 |
| Sabit karma | 2 | 1 |
| Dinamik | 1 + 2 × yönler arası kuyruk oranı farkı | 2 |
| Tail-risk | 2 | 5 |
| Yüksek fairness bütçesi | 3 | 8 |

Dinamik ağırlık güncel duruş kuyruklarından hesaplanır. Yüksek fairness bütçesi yüksek katsayılı bir vekil kısıttır. Matematiksel bir güvenlik garantisi vermez. Araç/kişi throughput, maksimum bekleme ve kapanışta kalan talep bağımsız kabul ölçütleriyle kontrol edilir. Faz değişimi veya throughput bonusu bu ilk taramada reward'a eklenmedi. Her eğitim bölümü ham reward bileşenlerini ayrı sütunlarda saklar.

`trafficmind_v3`, 47 özellikli önceki araştırma şemasına on özet özellik ekler. İki faz grubunun duruş ve yolcu payı, 60 s üzeri kuyruk oranı, araç P95 ve yaklaşımın 70 m noktasını geçen araç sayısı kullanılır. Eğitim ve canlı inference aynı üreticiyi çağırır. Standard ve Human-Centric V1 hash’leri aynıdır. V3 için şema hash’i model kartında yazılıdır. Bütün özellikler mevcut gözlemlerden üretilir.
