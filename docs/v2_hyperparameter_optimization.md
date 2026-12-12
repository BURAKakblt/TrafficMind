# V2 hiperparametre optimizasyonu

İlk aşamada boyutu küçük bir tarama kullanıldı. Araç guard eşikleri 60, 75 ve 90 s değerlendirildi. 12 s minimum hizmet, 15 s cooldown ve 12 s yön farkı aynı kaldı. Hibritler 4000–4003'te sabit kurallarla karşılaştırıldı. 4004–4007 taramasında yaklaşım baskısının yolcu ağırlığı, hareketli araç etkisi, histerezis ve minimum hizmet aralığı değiştirildi. Pressure-first hibrit kolları aynı baskı kollarını kullandı. Bu küçük tarama bir tam kombinasyon araması değildir.

DQN için steady ayarları referans, 32–32 katmanlı kol CPU alternatifi. Double, Dueling, birleşik Double + Dueling, PER ve PPO ayrı algoritma kollarıdır. 10.080 adım pilot bütçesinde veri verimliliği, her modelin tekrar boyu, CPU ve gerçek trafik performansı birlikte değerlendirilir. En güçlü öğrenen aile üç ajan seed’iyle tekrarlanır. Ajan üzerine kurulan final karar, yalnızca kısa pilot kişi ortalamasından çıkmaz.

[Ödül ve gözlem](v2_reward_design.md) · [Model seçimi](v2_model_selection.md) · [Eğitim ve yeniden çalıştırma](v2_training.md)
