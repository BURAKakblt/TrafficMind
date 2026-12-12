# TrafficMind · Nihai teknik proje raporu

## 1. Özet

TrafficMind, tek bir sinyalize kavşakta iki klasik denetleyici ile iki DQN politikasını eşleşmiş SUMO taleplerinde değerlendirir. Nihai testte 120/120 koşu tamamlandı. Ana panelde Human-Centric DQN 14,52 s/kişi ile en düşük ortalama insan beklemesini ölçtü. Fixed-Time 19,83, Density-Based 14,88 ve Standard DQN 15,49 s/kişi ölçtü. Toplu taşımada kazanım güçlü, dengesiz trafikte klasik yoğunluk kontrolü daha başarılıydı. Araç beklemesi ve P95, Standard DQN ve Density-Based’e göre arttı.

## 2. Problem tanımı

Sinyal kontrolü araç sayılarını azaltırken yoğun yolculu araçlara uzun bekleme yükleyebilir. Bu ayrım, bir otobüs ve bir otomobil eşit süre durduğunda belirgindir. Araç kuyruğu, gecikmenin kaç kişiye yayıldığını tek başına göstermez.

## 3. Projenin amacı

Yolcu ağırlıklı gözlem ve maliyet kullanan bir denetleyiciyi aynı talep, güvenlik ve gözlem süresini paylaşan referanslarla karşılaştırmak. Başarı ölçütü insan beklemesi ile giriş gecikmesidir. Uç bekleme, geçiş, ambulans ve yön farkı ayrı raporlanır.

## 4. Literatür ve teknik arka plan

Pekiştirmeli öğrenmenin değer temelli yaklaşımı, DQN’in deneyim tekrar belleği ve hedef ağı, SB3 uygulaması ve SUMO'nun mikroskobik simülasyonu teknik altyapıyı oluşturur. Bu çalışma yolcu ağırlığının proje kavşağındaki pratik etkisini değerlendirir. [Kaynakça](#28-kaynakça)

## 5. Reinforcement Learning

Ajan, beş saniyelik karar pencerelerinde kavşağı gözler ve bir sinyal eylemi önerir. SUMO, eylem ve araç hareketlerinden sonraki durumu üretir. Ödül, bu pencerede biriken gecikmenin negatif maliyetidir. İşletim sırasında çıkarım deterministiktir. [RL ortamı](rl_environment.md)

## 6. DQN algoritması

SB3 MlpPolicy iki adet 64 birimli gizli katman ve üç Q-değeri üretir. Eğitimde epsilon-greedy keşif ile deneyim belleğindeki geçişler örneklenir. Hedef ağ, Bellman güncellemesi için daha yavaş değişen bir sonraki-durum hedefi sağlar. Yayımlanan modeller CPU üzerinde çalışır. [Eğitim](final_training.md)

## 7. SUMO trafik simülasyonu

SUMO 1.29.0 araç, şerit ve kavşak hareketlerini bir saniyelik adımlarla işler. Dört kollu tek ağın rota dosyası ve talep özeti saklanır. Varsayılan yolcu sayısı otomobil 1, otobüs 40 ve ambulans 2’dir. [Metrik sözleşmesi](metrics.md)

## 8. Sistem mimarisi

Senaryo tanımı ve trafik seed’i → rota üreticisi → SUMO/TraCI → güvenli sinyal kontrolü ve metrik toplayıcı → deney arşivi veya canlı FastAPI akışı → React. Eğitimde Gymnasium aynı simülasyon sözleşmesini kullanır. [Mimari](architecture.md)

## 9. Gözlem ve aksiyon uzayları

Standard `standard_v1` ile normalize 36 özellik, Human-Centric `human_centric_v1` ile 44 özellik kullanır. Faz, şerit ve ağ durumuna yaklaşım başına iki yolcu özelliği eklenir. `two_phase_v1` aksiyonları koru, kuzey–güney yeşili ve doğu–batı yeşilidir. Eylem bir faz isteğidir ve güvenlik katmanından geçer. [Ortam](rl_environment.md) · [Model kartları](final_model_cards.md)

## 10. Standart ödül fonksiyonu

`R = −(ΔWᵥ + ΔBᵥ) / 100`. Ağ içinde duran ve girişte bekleyen araçların karar aralığındaki maliyetini araç·s olarak toplar. [Ödül tasarımı](reward_design.md)

## 11. İnsan merkezli ödül fonksiyonu

`R = −(ΔWₚ + ΔBₚ + λf × ΔA/90) / 500`. Ağ içi ve girişteki bekleme kişi·s cinsindendir. Eşik üstü integral `ΔA` için `λf = 1 kişi/araç` kullanılır. Nihai ödülde ek araç düzenlileştirme katsayısı sıfırdır. [Ödül tasarımı](reward_design.md)

## 12. Fairness mekanizması

Eğitimde 90 s üzerindeki bekleme integrali yumuşak ceza üretir. Deterministik müdahale, servis edilmeyen kırmızı bir yaklaşım ve güvenli geçiş uygun olduğunda DQN önerisini değiştirebilir. Kümülatif bekleme birden çok kırmızı döngüye yayılabilir. 90 s servis eşiği, araç başına 90 s bekleme üst sınırı vermez. [Fairness](fairness.md)

## 13. Ambulans önceliği

Dört denetleyici aynı öncelik katmanını kullanabilir. Ambulans yaklaşımına uygun faz istemi minimum yeşil, 4 s sarı, 2 s tüm-kırmızı ve çakışma denetimlerinden geçer. Ambulans geçişi ve beklemesi öncelik kapalıyken de kayda alınır. [Simülasyon arayüzü](simulation_interface.md)

## 14. Model eğitim süreci

Eğitim trafiği seed 1000–1999 aralığından geldi. Mac ARM64’de CPU ve iki işçi kullanıldı. Karar aralığı 5 s, bölüm ufku 300 s ve her 10.000 adımda doğrulama uygulandı. [Nihai eğitim](final_training.md)

## 15. Hiperparametre optimizasyonu

Araştırma çalışmasında 19 eğitim komutu 17 ayrı koşu ve iki devam işlemi üretti. Karar aralığı sözleşmesi, gözlem profilleri, keşif, ödül ve adalet seçenekleri geliştirme panellerinde değerlendirildi. Nihai 64–64 ağda öğrenme hızı 0,0003, gamma 0,97, batch 64, replay 50.000, ısınma 1.000, hedef ağ güncellemesi 2.000 adım ve epsilon 1,0’dan 50.000 adımda 0,10’a iniş kullanıldı. [Tarama](hyperparameter_optimization.md) · [Optimizasyon analizi](rl_optimization_analysis.md)

## 16. Multi-seed eğitim

Ajan seed’leri 7, 21 ve 42 ile her model ailesi sıfırdan 100.000 karar adımına kadar eğitildi. Bu altı eğitim çalışması, nihai testte kullanılan tek temsilci çiftten ayrıdır. [Eğitim günlüğü](final_training.md)

## 17. Model seçim kriterleri

510–524 geliştirme panelinde throughput, P95, ortalama maksimum bekleme, ambulans ve sinyal güvenliği toleransları uygulandı. Uygun adaylar ağ içi ve giriş dahil bekleme skoruyla sıralandı. Aile medyanına en yakın uygun temsilci yayımlandı. Her iki model 30.000 adımlık checkpoint’tir. Standard eğitim RNG seed’i 21, Human-Centric 42’dir. Daha geç bazı Human checkpoint’leri kişi bekleme skorunu düşürürken uç bekleme toleranslarını aştı. [Model seçimi](model_selection.md)

## 18. Deney metodolojisi

Trafik seed’leri 42–46, her koşu 300 simülasyon saniyesi. Devir planındaki olağan dört senaryo önceki öncelik kapalı ayarıyla yürütüldü ve bu senaryolarda ambulans yoktu. Ambulans senaryosunda öncelik açık ve kapalı ayrı ölçüldü. Ana panel 100, ek ablasyon 20 koşu. Model seçimi 510–524, ön deney 525–539 ve bağımsız doğrulama 580–594 trafik panellerinde yapıldı. Son test seed’leri bu model seçim ve optimizasyon panellerine katılmadı. Devir belgesindeki klasik referans ön bulgusu 42–44’ü, önceki ödül yazılımı denetimi seed 42’yi kullanmıştı. Böylece nihai DQN test paneli seçimden ayrıdır ve seed’lerin her tarihsel kullanımda kapalı tutulduğu iddia edilmez. [Sabit protokol](final_experiment_protocol.md) · [Makine manifesti](../experiments/published/s10-final-v1/configuration.json)

30 eşleşmiş senaryo–seed–öncelik grubunun her birinde dört denetleyicide talep parmak izi ve rota SHA eşleşti. Ambulans açık ve kapalı kayıtları beş seed’de aynı rota ve talebi kullandı. Koşu aralığı 20.24.39–20.29.07 Türkiye saati ile **4 dk 28 sn** sürdü. İşçi girişinden çıkışına toplam 267,18 s, toplayıcının bildirdiği simülasyon duvar sürelerinin toplamı 172,51 s. 120 başarılı, sıfır başarısız koşu. [Ham CSV](../experiments/published/s10-final-v1/results.csv) · [Ham JSON](../experiments/published/s10-final-v1/results.json)

## 19. Nihai deney sonuçları

Ana panelde her sayı 5 senaryo × 5 trafik seed’inin algoritma başına ortalamasıdır. Metriklere ve senaryolara göre tüm betimsel istatistikler ayrıca indirilebilir. [İstatistik CSV](../experiments/published/s10-final-v1/summary.csv) · [İyileşme CSV](../experiments/published/s10-final-v1/improvements.csv)

### Ana panel · tüm metrikler

| Metrik | Fixed-Time | Density-Based | Standard DQN | Human-Centric DQN |
| --- | --- | --- | --- | --- |
| İnsan beklemesi (s/kişi) | 19,83 | 14,88 | 15,49 | 14,52 |
| Araç beklemesi (s/araç) | 20,03 | 14,45 | 14,44 | 16,65 |
| Giriş dahil kişi gecikmesi (s/kişi) | 21,72 | 16,31 | 16,71 | 15,87 |
| Toplam insan beklemesi (kişi·s) | 14023,60 | 11652,16 | 11628,04 | 10871,16 |
| Toplam araç beklemesi (araç·s) | 3785,32 | 2944,12 | 2945,08 | 3281,76 |
| P95 araç beklemesi (s) | 61,53 | 41,06 | 42,32 | 46,12 |
| Maksimum araç beklemesi (s) | 106,04 | 73,36 | 76,80 | 78,40 |
| 90 s üzeri araç oranı (%) | 2,01 | 0,65 | 0,99 | 0,65 |
| Yönler arası bekleme farkı (s) | 14,92 | 9,61 | 8,71 | 12,89 |
| Geçen araçlar (araç) | 143,64 | 145,96 | 147,84 | 145,96 |
| Geçen yolcular (kişi) | 547,88 | 568,92 | 578,60 | 573,60 |
| Ortalama kuyruk (araç) | 11,70 | 9,26 | 9,19 | 10,29 |
| Maksimum kuyruk (araç) | 27,76 | 21,88 | 22,60 | 24,24 |
| Girişte bekleyen araçlar (araç) | 1,96 | 2,68 | 1,40 | 1,36 |
| Girişte bekleyen yolcular (kişi) | 8,20 | 8,92 | 9,20 | 6,04 |
| Tamamlanmamış araçlar (araç) | 41,36 | 38,44 | 36,68 | 38,84 |
| Tamamlanmamış yolcular (kişi) | 155,24 | 155,44 | 147,44 | 146,48 |
| Ambulans beklemesi (s) | — | — | — | — |
| Geçen ambulanslar (ambulans) | 0,20 | 0,20 | 0,20 | 0,20 |
| Fairness müdahaleleri (müdahale) | 0,00 | 0,00 | 0,00 | 0,00 |
| Yeşil faz değişimleri (değişim) | 8,00 | 13,16 | 12,36 | 12,28 |
| Sinyal güvenliği ihlalleri (ihlal) | 0,00 | 0,00 | 0,00 | 0,00 |
| SUMO acil frenleme uyarıları (uyarı) | 0,00 | 0,00 | 0,00 | 0,00 |
| Simülasyon süresi (s) | 1,43 | 1,40 | 1,43 | 1,45 |

Ambulans beklemesi ambulans bulunan senaryoda ölçülür ve aşağıda ayrıca verilir. Tüm senaryolara yayılan geçiş sayısı, ambulans bulunmayan dört senaryo dahil koşu başına 0,20’dir. Kişi ağırlıklı ağ içi bekleme, sırasıyla 20,62, 17,15, 17,13, 15,94 s/kişidir. Bu değerler, toplam kişi·s bölü ağa girmiş toplam kişi ile hesaplandı.

### Human-Centric · referanslara göre değişim

| Metrik | Fixed-Time | Density-Based | Standard DQN |
| --- | --- | --- | --- |
| İnsan beklemesi | +26,76% | +2,42% | +6,26% |
| Araç beklemesi | +16,90% | -15,18% | -15,29% |
| Giriş dahil kişi gecikmesi | +26,92% | +2,70% | +5,04% |
| Toplam insan beklemesi | +22,48% | +6,70% | +6,51% |
| P95 araç beklemesi | +25,04% | -12,33% | -9,00% |
| Maksimum araç beklemesi | +26,07% | -6,87% | -2,08% |
| Geçen araçlar | +1,62% | +0,00% | -1,27% |
| Geçen yolcular | +4,69% | +0,82% | -0,86% |
| 90 s üzeri araç oranı | +67,51% | +0,06% | +34,01% |

### Beş senaryo · kişi beklemesi

| Senaryo | Fixed-Time | Density-Based | Standard DQN | Human-Centric DQN | Human / Fixed-Time | Human / Density-Based | Human / Standard DQN |
| --- | --- | --- | --- | --- | --- | --- | --- |
| balanced_traffic | 14,45 | 8,47 | 10,00 | 9,45 | +34,58% | -11,66% | +5,46% |
| unbalanced_traffic | 25,11 | 7,57 | 11,64 | 12,39 | +50,63% | -63,82% | -6,47% |
| public_transport_heavy | 9,05 | 10,65 | 10,09 | 6,39 | +29,42% | +40,05% | +36,72% |
| rush_hour | 31,53 | 29,94 | 28,77 | 28,38 | +10,00% | +5,22% | +1,36% |
| ambulance_emergency | 19,02 | 17,79 | 16,97 | 16,01 | +15,81% | +10,03% | +5,67% |

### Beş senaryo · araç beklemesi, P95 ve geçen yolcu

| Senaryo | Fixed-Time | Density-Based | Standard DQN | Human-Centric DQN |
| --- | --- | --- | --- | --- |
| balanced_traffic | 14,27 / 40,42 / 372,20 | 9,60 / 26,58 / 382,40 | 9,83 / 28,03 / 392,00 | 11,71 / 35,03 / 374,40 |
| unbalanced_traffic | 24,06 / 67,14 / 311,40 | 8,22 / 30,57 / 396,00 | 9,56 / 32,70 / 386,80 | 11,31 / 35,45 / 385,20 |
| public_transport_heavy | 13,19 / 41,06 / 754,60 | 8,30 / 27,70 / 750,20 | 8,59 / 26,56 / 773,00 | 13,98 / 40,96 / 769,80 |
| rush_hour | 29,55 / 102,15 / 798,00 | 29,07 / 74,41 / 798,60 | 28,47 / 80,28 / 821,00 | 29,45 / 75,11 / 819,40 |
| ambulance_emergency | 19,09 / 56,87 / 503,20 | 17,08 / 46,05 / 517,40 | 15,75 / 44,01 / 520,20 | 16,79 / 44,07 / 519,20 |

Hücre sırası s/araç, P95 saniye ve yolcu sayısıdır. Dengesiz trafikte Density-Based 7,57 s/kişi, Human-Centric 12,40 s/kişi verdi. Toplu taşımada Human-Centric 6,39 s/kişi ile Standard’ı %36,72 geçti ve araç P95’i 26,56 s’den 40,96 s’ye yükseldi. Yoğun saatte Standard’a göre kişi farkı yalnız %1,36’ydı. P95 aynı senaryoda 80,28 s’den 75,11 s’ye indi. Bu desenler model kararlarının nedenini tek başına belirlemez.

### Ambulans önceliği · kapalıdan açığa

| Algoritma | Ambulans (s) kapalı → açık | Ambulans değişimi | İnsan (s/kişi) kapalı → açık |
| --- | --- | --- | --- |
| Fixed-Time | 0,00 → 0,00 | Tanımsız · Δ 0 s | 19,02 → 19,02 |
| Density-Based | 13,00 → 0,60 | +95,38% | 17,26 → 17,79 |
| Standard DQN | 12,00 → 0,00 | +100,00% | 17,29 → 16,97 |
| Human-Centric DQN | 36,00 → 0,00 | +100,00% | 13,76 → 16,01 |

Her algoritmanın beş ambulansı iki modda da geçti. Human-Centric’te 36 s ambulans bekleme farkına karşılık genel kişi beklemesi 2,25 s/kişi arttı (%16,32). [Ablasyon verisi](../experiments/published/s10-final-v1/ambulance_comparison.csv)

## 20. İstatistiksel değerlendirme

Ana panelde her seed için beş senaryo eşit ağırlıkla ortalandı. Aralıklar beş bağımsız trafik seed’inin Student t dağılımı yaklaşımına dayanır. Metrik veya talep eşleşmesi eksikse ilgili karşılaştırma kullanılmaz. Pozitif yüzde iyileşme, negatif yüzde kötüleşmedir. Referans sıfırsa mutlak fark raporlanır. Hipotez testi yapılmadı. Çok sayıda metrik ve senaryonun aralıkları keşifsel okunmalıdır.

| Seed | Fixed-Time | Density-Based | Standard DQN | Human-Centric DQN |
| --- | --- | --- | --- | --- |
| 42 | 20,27 | 12,59 | 13,32 | 13,36 |
| 43 | 22,06 | 16,06 | 16,72 | 16,22 |
| 44 | 18,89 | 16,27 | 18,31 | 17,19 |
| 45 | 18,17 | 14,53 | 13,43 | 11,55 |
| 46 | 19,77 | 14,97 | 15,70 | 14,30 |

| Algoritma | Ortalama | Medyan | Örneklem SS | Min | Maks | %95 GA |
| --- | --- | --- | --- | --- | --- | --- |
| Fixed-Time | 19,83 | 19,77 | 1,48 | 18,17 | 22,06 | 17,99 – 21,67 |
| Density-Based | 14,88 | 14,97 | 1,47 | 12,59 | 16,27 | 13,06 – 16,71 |
| Standard DQN | 15,49 | 15,70 | 2,15 | 13,32 | 18,31 | 12,83 – 18,16 |
| Human-Centric DQN | 14,52 | 14,30 | 2,25 | 11,55 | 17,19 | 11,73 – 17,32 |

| Referans | Human − referans (s/kişi) | %95 eşleşmiş fark aralığı | Daha düşük bekleme |
| --- | --- | --- | --- |
| Fixed-Time | -5,31 | -7,91 ile -2,70 | 5/5 |
| Density-Based | -0,36 | -2,34 ile 1,62 | 2/5 |
| Standard DQN | -0,97 | -1,91 ile -0,04 | 4/5 |

Density-Based’e karşı eşleşmiş farkın aralığı sıfırı içerir. Standard DQN farkının üst sınırı sıfıra yakındır. Beş seed ile bu sonuç tek kavşak ve test edilen talep örnekleriyle sınırlıdır. Aynı koşudaki araçlar bağımsız tekrar sayılmadı.

## 21. Ablation çalışmaları

S07 araştırmasında gözlem, kişi ödülü, soft katsayı, hard müdahale ve karma ödül ayrı kollarla ölçüldü. Kısa 10.000 adımlık çalışmada yolcu gözlemi tek başına kişi beklemesini 0,66 s düşürdü, araç ödülünden kişi ödülüne geçiş aynı gözlemde 0,53 s artış verdi. Ayrı üç seed probunda 60 s eşiği uç beklemeyi biraz azalttı ancak önceden tanımlı birleşik skor kuralı 90 s’yi korudu. Karma ödül seed 7’de %2 toleransı aşınca saf kişi ödülü seçildi. S10 ablasyonu sabit ağırlıklarla yalnız ambulans önceliğini karşılaştırdı. [Ablation](ablation_study.md) · [Nihai eğitim](final_training.md)

## 22. Performans ödünleşimleri

| Panel | Fixed-Time referansı | Density-Based referansı | Standard DQN referansı | Toplu taşıma / Standard |
|---|---:|---:|---:|---:|
| S07 bağımsız doğrulama 580–594 | +%24,94 | +%13,75 | +%12,04 | +%30,81 |
| S10 nihai test 42–46 | +%26,76 | +%2,42 | +%6,26 | +%36,72 |

Panellerin trafik örnekleri ve toplulaştırma koşulları farklıdır. Yüzde farkı modelin zaman içinde iyileştiğini göstermez. S10 ana panelinde Standard, 147,84 araç ve 578,60 kişi ile en yüksek throughput’u ölçtü. Human-Centric 145,96 araç ve 573,60 kişi geçirdi. Araç P95’i Human-Centric’te 46,12 s, Standard’da 42,32 s ve Density-Based’de 41,06 s. Human-Centric’in bölüm maksimumlarının ortalaması 78,40 s ve bütün 30 Human-Centric koşusundaki tek araç maksimumu 180 s idi. Bütün 30 Human-Centric koşusunda 49 araç 90 s’yi aştı ve deterministik müdahale kaydedilmedi. Ölçülen kümülatif bekleme ile müdahalenin servis edilmeme koşulu farklıdır.

![Nihai kişi ve araç metrikleri](assets/s10-overview.svg)

[Senaryo grafikleri](assets/s10-scenarios.svg) · [Yüzde değişim](assets/s10-improvements.svg) · [Geçiş ve fairness](assets/s10-flow-and-fairness.svg) · [Isı haritası ve seed dağılımı](assets/s10-heatmap-and-seeds.svg) · [Ambulans ve P95 ödünleşimi](assets/s10-ambulance-and-tradeoffs.svg)

## 23. Yazılım mimarisi

Tek canlı simülasyon işçisi korunur. Nihai deney çalıştırıcısı her koşu için ayrı CPU alt süreci açar ve TraCI kaynaklarını kapatır. Çalıştırma bir proje kilidiyle korunur. Aynı deney kimliğinin son kaydı istatistiğe girer. Başarılı koşular devam ederken atlanır, başarısız koşular açıkça dışlanır ve yeniden denemeler aynı kimliğe yeni giriş olarak yazılır. Süre aşımında süreç grubu kapatılır. Ham stderr günlükleri yerel `.local-tools/s10-final-v1/logs/` altında tutulur. Arşivlenmiş sonuçlar varsayılan backend sonuç kataloğunda görünür, özel sonuç dizini ayarı kendi kapsamını korur. [Backend](backend.md) · [Frontend](frontend.md)

Yayımlanan arşive dokunmadan tekrarlamak ve ikinci sonuç setini çözümlemek için aşağıdaki komutlar kullanılabilir. Kesilen çalışma aynı komutla devam eder. `--retry-failed` yalnızca daha önce başarısız olan veya henüz başlamayan koşulara izin verir.

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m experiments.final_evaluation --output-root experiments/results
.venv/bin/python -m experiments.final_analysis --directory experiments/results/s10-final-v1
```

Yayımlanan arşivden grafikleri yeniden üretmek için proje ortamına Matplotlib 3.11.2 eklenip `.venv/bin/python -m experiments.final_figures` çalıştırılabilir.

## 24. Test ve güvenilirlik

Başarılı 120 koşuda denetleyici sinyal güvenlik katmanından geçti. Geçersiz sinyal durumu koşuyu hata ile keser. Sinyal ihlali 0 ve ayrı sayılan SUMO acil frenleme uyarısı 0 idi. Bu sayaçlar gerçek trafikte güvenlik kanıtı değildir. SHA-256 dosyası deney öncesi ve sonrası onaylı iki özeti eşit gösterdi. [Model özeti](../experiments/published/s10-final-v1/model_hashes.json)

Chrome’da 1440, 1280, 1024 ve 768 px’de Canlı, Deney Sonuçları ve Proje Hakkında ekranları yatay taşma açısından kontrol edildi. Dört mod ayrı demo seed’inde REST ile başlatıldı ve WebSocket üzerinden tamamlandı. Filtreler, tablo ve grafik verisi, sonuç bulunmaması, bağlantı hatası, CSV/JSON ve etkileşimli maliyet örneği doğrulandı. İlk tarayıcı denemesinde ardışık başlatma 409 aldı. Denetim, tamamlanma olayının doğru seed’le geldiğini doğrulayacak ve işçinin kapanışını bekleyecek biçimde düzeltildi. Python regresyonunda ilk denemede yeni güven aralığı testinin elle yazılmış beklenen değeri hatalıydı. Beklenti bağımsız hesapla düzeltildi. Son regresyonda 179 Python testi ve 95 alt test geçti. Bir isteğe bağlı XQuartz GUI testi atlandı. 26 frontend testi, TypeScript kontrolü, üretim derlemesi, pip check ve git diff --check başarılı. Starlette test istemcisi kullanımdan kaldırma ve Vite parça boyutu uyarıları görüldü. [Canlı](assets/s10-live.png) · [Dashboard](assets/s10-dashboard.png) · [Filtreli sonuç](assets/s10-filtered.png) · [Proje Hakkında](assets/s10-about.png)

## 25. Sonuç

İnsan merkezli model, ana panelde üç referanstan daha düşük kişi beklemesi ölçtü. En büyük uygulama farkı toplu taşıma senaryosunda görüldü. Density-Based karşısındaki genel kişi avantajı küçük ve belirsizdi. Dengesiz trafikte Density-Based öndeydi. Kişi hedefi ve giriş gecikmesi iyileşirken Standard’a göre araç beklemesi, P95 ve throughput geriledi.

## 26. Sınırlamalar

Tek sentetik kavşak, sabit yolcu varsayımları, beş trafik seed’i ve birer yayımlanan DQN temsilcisi genellemeyi sınırlar. 300 s kesimi sonrasında artacak bekleme ölçülmez. Ortalama ağ içi beklemenin paydasında ağa giren kişiler, talep gecikmesinin paydasında giriş bekleyenler dahil zamanı gelmiş kişiler vardır. P95 ve maksimum birikimli araç beklemesinden, yön farkı geçerli yaklaşım ortalamalarının en büyüğü ile en küçüğünden hesaplanır. Kuyruk araç sayısı zamana göre ortalanır. Throughput kavşağı geçen araç ve kişileri sayar. Bölüm sonu tamamlanmamış talep ağda aktif olanlarla girişi engellenenleri toplar. Henüz zamanı gelmemiş talepler ayrıdır. Giriş gecikmesi, gözlemlenen kalkış gecikmesi ve hâlâ giriş bekleyenlerin kesim anına kadar gecikmesinden oluşur. Ambulans geçişini gözlem sayısı ve geçen ambulans sayısı birlikte açıklar. Çalışma süreleri donanım ve sistem yüküne bağlıdır. [Metrik sözleşmesi](metrics.md)

## 27. Gelecek çalışmalar

Daha uzun ve çok kavşaklı bölümler, ek bağımsız trafik seed’leri, araç doluluk dağılımları ve gerçek saha talepleri modelin genellenebilirliğini sınayabilir. Araç P95 ve dengesiz trafik için yeni eğitim hedefleri ayrı geliştirme setiyle tasarlanmalı ve yeni bir test panelinde değerlendirilmelidir. Sahaya geçiş sinyal standartları, belirsiz veya kesilen sensör verileri, geri dönüş denetleyicisi ve kontrollü pilot gerektirir.

## 28. Kaynakça

- Sutton, R. S. ve Barto, A. G. (2018). Reinforcement Learning: An Introduction, ikinci baskı. MIT Press. [Yayınevi](https://mitpress.mit.edu/9780262039246/reinforcement-learning/)
- Mnih, V. ve diğerleri (2015). Human-level control through deep reinforcement learning. Nature 518, 529–533. [DOI](https://doi.org/10.1038/nature14236)
- Alvarez Lopez, P. ve diğerleri (2018). Microscopic Traffic Simulation using SUMO. IEEE ITSC. [DOI](https://doi.org/10.1109/ITSC.2018.8569938)
- Raffin, A. ve diğerleri (2021). Stable-Baselines3: Reliable Reinforcement Learning Implementations. JMLR 22(268), 1–8. [Makale](https://www.jmlr.org/papers/v22/20-1364.html)

## Ek A · V2 araştırması

Yolcu ağırlıklı V1’in araç P95’i, aşırı bekleme vakaları ve dengesiz trafik performansı, araç düzeyinde adalet ve adaptif denetleyici araştırmasını motive etti. V2’de ayrı trafik seed’leri kullanıldı. Kök neden incelemesi, kontrollü ablasyon ve CPU pilotları, V1’in raporlanmış S10 deneylerinden bağımsızdır. Üç ajan seed’inin 50.400 adımındaki yeni DQN modelleri geliştirme panelinde daha düşük kişi skoru verdi ve araç P95 sınırını aştı. Seçilen Residual kolu geliştirme toleranslarını karşıladı. Ayrı araştırma doğrulamasında birleşik kişi toleransını sağlayamadı. Önerilen model V1 kaldı. Yeni nihai panel sabit V1 ve V2 kollarını aynı taleplerde karşılaştırır.

[V2 kök neden analizi](v2_root_cause_analysis.md) · [V2 ablation](v2_ablation_study.md) · [V2 nihai raporu](v2_final_results.md)
