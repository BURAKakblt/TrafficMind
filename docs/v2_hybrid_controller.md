# TrafficMind V2 yaklaşım baskısı ve hibrit kontrol

Yaklaşım baskısı skoru bir faz grubunun duran araç sayısı, hareketli yaklaşan araç sayısı, yolcu ağırlığı ve yaş maliyetinden oluşur. Formül `S = Q + m × (N−Q) + β × max(P−N,0)/15 + γ × Σ min(w,180)/90` şeklindedir. `Q` duran araç, `N` yaklaşan tüm araç, `P` yolcu ve `w` duran aracın kümülatif beklemesidir. Ölçekler yaklaşık eşdeğer araç skorları üretir. Puan farkı histerezis sınırını geçmedikçe yeşil sürer. Bir yeşil en az hizmet aralığı kadar korunur. Faz isteği mevcut sinyal güvenliği ve ortak ambulans kontrolünden geçer.

| Kol | Ağırlıklar veya kural |
|---|---|
| Vehicle Pressure | β=0, γ=0 |
| Passenger-Aware Pressure | β=0,70, γ=0 |
| Age-Weighted Pressure | β=0, γ=0,75 |
| Fairness-Aware Passenger Pressure | β=0,70, γ=0,75 |
| Vehicle shield | V1 DQN önerisini yalnız araç riski ve cooldown uygunsa değiştirir |
| Selector | Kuyruk dengesizliği yüksekse baskı, düşükse DQN. 15 s bekleme ve iki yönlü eşik kullanır |
| Arbitration | Kararlı yeşilde baskı farkı yüksekse baskı isteğine öncelik verir |
| Residual | Aktif yaklaşımın yakın araçları tükenirse veya baskı farkı yüksekse baskı isteği, diğer durumda DQN |
| Pressure-RL | Baskı güçlü bir karar veriyorsa baskı isteği. Karar sınırına yakın durumlarda V1 DQN |

Bütün yöntemler mevcut gözlemleri okur. Senaryo adı veya gelecek rota bilgisi seçiciye verilmez. Strateji ve geçiş nedeni ayrı ölçülür. Araştırma grubunda politika hatası koşuyu başarısız yapar.

İlk 300 koşuda Residual V1’e göre kişi skorunu çok az, P95’i 4,48 s düşürdü. Selector iki ayrı dengesizlik eşiğine rağmen dengesiz senaryoda 14,70 s/kişi ölçtü ve aynı panelde V1’in 11,08 s değerinin gerisinde kaldı. Baskı referansları öğrenmeyen denetleyicilerdir. [Kök neden analizi](v2_root_cause_analysis.md)

Residual kolunun RL bileşeni V1 DQN’dir. Strateji seçici kurallıdır. Ayrı öğrenen bir meta-controller bu araştırma turunda eğitilmedi. `two_phase_v1` ve 5 s karar aralığı korundu. Aksiyon maskeleme veya replay eylemini sonradan değiştirme uygulanmadı. Mevcut yeşili istemek ve koru bazı durumlarda aynı sonucu verir, ancak geçiş sırasında ayrı güvenlik davranışları olduğundan bu iki eylem birleştirilmedi.
