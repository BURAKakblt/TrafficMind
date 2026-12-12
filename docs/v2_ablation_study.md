# V2 ablation ve genelleme

| Karşılaştırma | Değişen bileşen |
|---|---|
| V1 / V1 + araç guard | Aynı ağırlıklarla çalışma anı müdahalesi |
| Vehicle / Passenger / Age / Passenger-Age Pressure | Yolcu ve kuyruk yaşı ağırlıklarının eklenmesi |
| V1 / Residual / Selector / Arbitration | Aynı V1 ağırlıklarıyla farklı eylem arbitrajı |
| Person V1 / Mixed V1 | Aynı şemada araç maliyetinin eklenmesi |
| Mixed V1 / Mixed V3 | Sabit reward ve DQN altında gözlem değişimi |
| DQN / Double / Dueling / Double + Dueling / PER | Aynı karma reward ve V3 altında algoritmik değişiklik |
| Düz rastgele / curriculum | Rastgeleleştirme sabitken senaryo sırası |
| Düz karışık / düz rastgele | Trafik ve yolcu varsayımlarının rastgeleleştirilmesi |
| Tam aday / hard guard kapalı | Sabit modelle çalışma anı müdahalesi |

İlk kollar 4000–4007, pilot eğitim kolları 4010–4012 ve son ablation 5030–5033 trafik seed’leri kullanır. 600 ve 900 saniye dayanıklılık çalışmaları 5020–5023 ile ve aynı denetleyicilerle yürütülür. Bunlar 300 saniyelik sonuçlarla doğrudan havuzlanmaz. Kalan talep ayrıca ölçülür. Doğal kapatma sonrası drain-out bu ilk protokole dahil değildir. Warm-start ve kompakt DQN birden çok bileşeni birlikte değiştirir. Bu kolların sonuçlarından tek bir parametreye nedensellik atfedilmez.

## Sabit ağırlıklı ablasyon

| Kol | Ağ içi kişi (s/kişi) | Giriş dahil (s/kişi) | Araç P95 (s) |
|---|---:|---:|---:|
| Human-Centric V1 | 13,48 | 14,77 | 50,08 |
| V1 ve 75 s araç guard’ı | 13,45 | 14,67 | 48,09 |
| Residual | 14,21 | 15,45 | 45,08 |
| Residual, V1 hard guard kapalı | 14,21 | 15,45 | 45,08 |
| 50.400 adım müfredatlı DQN, ajan seed 42 | 12,81 | 13,83 | 66,48 |

Residual ile hard guard kapalı kolunun sonuçları bu eşleşmiş araştırma panelinde aynıydı. Müfredatlı DQN kişi süresini düşürürken P95’i yükseltti. Araç guard’ının tek başına etkisi bu panelde daha ölçülü olmakla birlikte ilk 4000–4003 panelindeki kişi kötüleşmesiyle birlikte yorumlanmalıdır.

## Dayanıklılık

| Süre | Algoritma | Kişi (s/kişi) | Giriş dahil (s/kişi) | Araç P95 (s) | Geçen araç |
|---|---|---:|---:|---:|---:|
| 600 s | V1 | 17,62 | 21,47 | 60,57 | 304,30 |
| 600 s | Residual | 17,14 | 21,48 | 53,55 | 304,50 |
| 600 s | Yaklaşım baskısı | 17,29 | 22,21 | 48,33 | 304,50 |
| 900 s | V1 | 19,10 | 25,95 | 73,24 | 470,20 |
| 900 s | Residual | 18,92 | 26,84 | 64,76 | 467,30 |
| 900 s | Yaklaşım baskısı | 18,91 | 28,10 | 58,89 | 467,00 |

900 saniyede ağ içi kişi beklemesi iyileşirken giriş dahil kişi gecikmesi arttı. Ağ dışı talep ölçülmediğinde bu fark kaybolurdu.
