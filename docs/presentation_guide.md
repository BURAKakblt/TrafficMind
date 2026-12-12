# TrafficMind · Sunum ve canlı demo rehberi

## 30 saniyelik özet

Bir otobüs ile bir otomobil aynı süre beklediğinde, araç sayısı bu gecikmenin kaç kişiye yayıldığını göstermez. TrafficMind, bir SUMO kavşağında altı denetleyiciyi aynı trafik taleplerinde karşılaştırır. Tarihsel V1 panelinde 120 koşu tamamlandı. Ana panelde Human-Centric V1, Standard DQN’e göre kişi beklemesini %6,26, toplu taşımada %36,72 azalttı. Genel araç P95’i %9,00 arttı. 720 koşuluk ayrı V2 panelinde Residual daha düşük kişi ortalaması ve P95 ölçtü. Araştırma doğrulama ölçütünü geçemediği için Human-Centric V1 önerilen denetleyici olarak kaldı.

## Sunum akışı

1. Proje Hakkında ekranında beş otomobil ve 40 kişilik otobüs örneğini gösterin. Otuz saniye için maliyetler 150 ve 30 araç·s, 150 ve 1.200 kişi·s. Otobüs yolcularını 20’ye düşürüp kişi maliyetinin 600’e indiğini gösterin.
2. Canlı Simülasyon ekranında altı denetleyiciyi gösterin. Dört V1 denetleyicisinin ardından yolcu duyarlı yaklaşım baskısını ve V1 politikasını kullanan Residual hibritini tanıtın.
3. Canlıda toplu taşıma senaryosu, Human-Centric V1 ve demo seed’i 625 seçin. Faz önerisi, sinyale iletilen istek ve güvenli geçişleri karar panelinde gösterin. Duraklatıp devam edin.
4. Ambulans senaryosunda öncelik seçeneğini gösterin. Her algoritmanın aynı öncelik katmanını kullanabildiğini açıklayın. Ambulans, planlanan 180. saniyede talebe eklenir.
5. Deney Sonuçları’nda önce `s10-final-v1` grubunu seçin. Toplu taşımayı ve Standard DQN referansını seçip kişi beklemesi ve P95’i sırayla açın. Dengesiz trafik filtresini de gösterin.
6. Ambulans açık–kapalı tablosunu ve ham CSV’yi açın. Öncelik açıldığında Human-Centric ambulans beklemesi 36 s’den sıfıra inerken diğer trafik dahil kişi bekleme ortalaması 13,76’dan 16,01 s/kişiye çıktı.
7. `v2-final-v1` grubuna geçin. Önerilen V1 ile araştırma adayı V2 kartlarını, 600 ana koşuyu ve 120 ek ambulans koşusunu gösterin. Kapanışta eşleşmiş talep, iki sabit model hash’i ve genelleme sınırlarını belirtin. [Canlı demo](demo_guide.md) · [Nihai teknik rapor](final_project_report.md)

## Teknik sorular

| Soru | Kısa cevap |
|---|---|
| Neden basit bir Deep Learning projesi değil? | Etiketli bir tahmin veri kümesi yok. Kararlar trafik durumunu değiştiriyor ve ajan gelecekte birikecek maliyete göre öğreniyor. |
| RL nerede kullanıldı? | İki DQN politikasının CPU eğitiminde. Klasik modlar zaman veya yoğunluk kuralı kullanıyor. |
| Ajan, ortam, state, action ve reward ne? | Ajan faz öneren DQN, ortam Gymnasium üzerinden SUMO, state normalize kavşak gözlemi, action koru veya iki yeşilden birini iste, reward gecikme maliyetinin negatifi. |
| DQN nasıl öğreniyor? | Epsilon-greedy keşif ile geçiş topluyor, replay’den örnekliyor ve Q-değerlerini Bellman hedefine yaklaştırıyor. |
| İki DQN arasındaki fark ne? | İkisi de 64–64 gizli katmanlı ve üç eylem değerli. Standard araç beklemesini ölçer. Human-Centric kişi beklemesini ve aşırı araç bekleme cezasını kullanır. Müdahale Human-Centric’te açıktır. |
| Neden 36 ve 44 özellik? | Standard faz, trafik ve ağ özelliklerini görüyor. Human-Centric dört yaklaşımda ikişer yolcu özelliği ekliyor. |
| Experience Replay neye yarar? | Ardışık gözlemlerin korelasyonunu azaltır ve geçmiş geçişlerin yeniden örneklenmesini sağlar. |
| Target Network neden var? | Sonraki durumun Q-hedefini daha yavaş değişen bir ağdan alarak güncelleme hedefini dengeler. |
| Fairness nasıl çalışıyor? | Eşik üstüne eğitimde yumuşak ceza uygulanır. Çalıştırmada servis edilmeyen uygun yaklaşım için deterministik müdahale öneriyi değiştirebilir. 90 s garanti değildir. |
| Neden 100.000 adım eğitip 30.000 checkpoint seçtiniz? | Altı koşu 100.000 adıma ulaştı. Her 10.000 adımda ayrı geliştirme paneli kullanıldı. Daha düşük kişi maliyeti veren bazı geç checkpoint’ler P95 veya maksimum sınırını aştı. Tolerans ve temsilci kuralı 30.000’i seçti. |
| CPU neden kullanıldı? | Küçük ağ ve mikrosimülasyon yerel CPU’da çalışıyor. Eğitim ve çıkarım harici GPU veya ücretli servis gerektirmedi. |
| Başarı oranını nasıl hesapladınız? | Eşleşen seed ve rotalarda düşük bekleme için 100 × (referans − aday) / referans kullandık. Yüksek olması istenen geçiş metriklerinde işaret ters. |
| Model niçin her metrikte daha iyi değil? | Kişi maliyeti bazı yeşilleri dolu araçlara yöneltebilir. Bu kazanç başka yönde araç beklemesi ve daha düşük araç geçişiyle birlikte görülebilir. |
| Gerçek şehir için ne gerekir? | Yerel trafik ve yolcu ölçümü, ağ kalibrasyonu, çok kavşağa ve farklı kontrolörlere uyarlama, arıza senaryoları, güvenli sabit plana geri dönüş ve kontrollü saha pilotu. |

[Gerçek dashboard ekranı](assets/s10-dashboard.png) · [İnsan ve araç bekleme grafikleri](assets/s10-scenarios.svg) · [Nihai deney protokolü](final_experiment_protocol.md)

## V2 araştırması için ek sunum

1. S10’daki 120 koşuyu tarihsel sonuç olarak tanıtın. V2 için yeni 6000–6019 trafiğinin neden ayrıldığını açıklayın.
2. Residual kolunun güçlü kuyruk baskısı veya aktif yaklaşımda hazır araç kalmaması halinde baskı isteğini önceliklendirebildiğini gösterin. Diğer kararlarda dondurulmuş V1 politikası kullanılır. Ayrı eğitim kollarındaki yeni ağırlıkların üç ajan seed’indeki düşük kişi maliyetine karşı yüksek P95’ini anlatın.
3. V2 bağımsız deney kartını açın. İlk olarak insan beklemesini, sonra P95 ve throughput’u seçin. Araştırma politikası ile nihai öneri kartını ayrı gösterin.
4. V1’in neden önerilen model kaldığını açıklayın. Residual 5000–5007 araştırma doğrulamasında araç P95’ini düşürdü ve kişi skorunu kötüleştirdi. Önceden tanımlanan yayınlama eşiği bu sonucu kapsıyordu.

[V2 demo komutu](demo_guide.md#v2-araştırma-kollarıyla-demo) · [V2 nihai raporu](v2_final_results.md) · [V2 model seçimi](v2_model_selection.md)

## Mimari, teknoloji ve ödül

| Sunum konusu | Gösterilecek malzeme |
| --- | --- |
| Sistem mimarisi | React/TypeScript → FastAPI REST ve WebSocket → denetleyici kaydı ve oturum → TraCI/SUMO. Metrik akışı ve deney arşivi ayrı dallarda gösterilir. [Mermaid diyagramı](../README.md#system-architecture) |
| DQN mimarisi | Standard 36, Human-Centric V1 44 girdi. İki 64 birimli gizli katman ve üç Q değeri. Aksiyonlar koru, kuzey–güney iste, doğu–batı iste. Eğitimde replay ve hedef ağ, canlı kullanımda deterministik CPU çıkarımı. [DQN diyagramı](../README.md#reinforcement-learning-architecture) |
| Teknolojiler | Python 3.12, SUMO/TraCI, Gymnasium, PyTorch, Stable-Baselines3, FastAPI/Uvicorn, React/TypeScript, Vite, Recharts ve pytest. [Teknoloji tablosu](../README.md#technology-stack) |

Her karar aralığında `ΔW` ağ içi bekleme, `ΔB` girişte bekleme, `ΔA` ağdaki araçların eşik üstü bekleme integralidir. Alt indis `v` araç, `p` kişi ağırlığını belirtir. `T = 90 s`, `S_v = 100 araç·s`, `S_p = 500 kişi·s` ve `λ_f = 1 kişi/araç` değerlerini kullanın. [Ödül formülleri ve birimler](reward_design.md)

```text
R_standard = −(ΔW_v + ΔB_v) / S_v
F          = ΔA / T
R_human    = −(ΔW_p + ΔB_p + λ_f × F) / S_p
```

## Sonuç slaytları

### Tarihsel V1/S10 ana paneli

| Denetleyici | Kişi (s/kişi) | Araç (s/araç) | Giriş dahil (s/kişi) | Araç P95 (s) |
| --- | ---: | ---: | ---: | ---: |
| Fixed-Time | 19,83 | 20,03 | 21,72 | 61,53 |
| Density-Based | 14,88 | 14,45 | 16,31 | 41,06 |
| Standard DQN | 15,49 | 14,44 | 16,71 | 42,32 |
| Human-Centric V1 | **14,52** | 16,65 | **15,87** | 46,12 |

Araç tarafındaki ödünleşimi aynı slaytta gösterin. Toplu taşıma senaryosunda V1, Standard’a göre kişi beklemesini %36,72 azalttı. Araç P95’i 26,56’dan 40,96 saniyeye yükseldi. Dengesiz trafikte kişi beklemesinde Density-Based öndeydi. [Senaryo tablosu](final_project_report.md) · [Senaryo grafiği](assets/s10-scenarios.svg)

### V2 bağımsız ana paneli

| Denetleyici | Kişi (s/kişi) | Araç (s/araç) | Giriş dahil (s/kişi) | P95 (s) | Geçen araç / yolcu |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed-Time | 19,40 | 20,00 | 20,66 | 60,90 | 143,39 / 602,67 |
| Density-Based | 14,23 | 14,28 | 15,54 | 41,21 | 146,29 / 608,70 |
| Standard DQN | 14,65 | 14,17 | 15,77 | 41,17 | 148,03 / 614,45 |
| Human-Centric V1 · önerilen | 13,06 | 16,32 | 14,19 | 46,86 | 145,79 / 619,63 |
| Yolcu duyarlı yaklaşım baskısı | 12,87 | 13,79 | 14,14 | **38,62** | 147,37 / 610,95 |
| Residual RL V2 · araştırma | **12,84** | 15,70 | **14,10** | 43,79 | 145,45 / 616,27 |

- **Toplu taşıma.** Standard 11,42, V1 6,96, yaklaşım baskısı 7,43 ve Residual 6,43 s/kişi ölçtü. [Senaryo ve seed grafiği](assets/v2-senaryo-seed-ambulans.svg)
- **Adalet ve P95.** 120’şer koşuda 90 s üstü bekleyen araç sayısı V1’de 192, Residual’da 165. Ana panelde V1 ve Residual’da ikişer faz adaleti müdahalesi görüldü. P95 farkı −3,07 s ve eşleşmiş %95 bootstrap aralığı [−4,38, −1,81] s. [Uç bekleme dağılımı](assets/v2-dagilim-ablasyon-dayaniklilik.svg) · [Adalet tasarımı](v2_fairness.md)
- **Belirsizlik ve seçim.** Kişi beklemesi farkı −0,22 s/kişi ve %95 aralığı [−0,65, +0,16]. Geliştirme sonrası doğrulamada birleşik kişi skoru 13,96’dan 14,58’e yükselerek kriteri kaçırdı. [Güven aralıkları](assets/v2-genel-ve-guven-araliklari.svg) · [Seçim protokolü](v2_model_selection.md)
- **Ambulans.** V1’de açık öncelik, V2 panelindeki eşleşmiş ambulans koşularında 18,10 s beklemeyi 0,55 s’ye düşürdü. Aynı senaryonun genel kişi beklemesi 14,18’den 14,87 s/kişiye yükseldi. [Ambulans tablosu](v2_final_results.md#ambulans-fairness-ve-tamamlanmamış-talep)

### Eğitim ve değerlendirme

- **V1 eğitim.** İki DQN ailesinde 7, 21, 42 ajan seed’leri ve 100.000’ere kadar karar. Her 10.000 kararda doğrulama. Yayımlanan Standard seed 21 ve Human-Centric seed 42 checkpoint’leri 30.000’inci karardan. [Eğitim eğrileri](assets/rl_final_learning.svg) · [Eğitim tablosu](final_training.md)
- **V2 araştırma.** 2.325 araştırma koşusu, 15 kısa eğitim kolu ve üç ajan seed’inde 50.400’er kararlık aşamalı eğitim. Kayıtlı eğitim işçi süreleri toplamı 53,30 dakika. Yeni adaylar araç P95 toleransını aşabildi. [Eğitim ve Pareto](assets/v2-egitim-pareto-ve-kararlar.svg) · [Eğitim raporu](v2_training.md)
- **Güçlü yönler.** Eşlenmiş rotalar ve talepler, açık veri arşivi, tekrar eğitim gerektirmeyen CPU çıkarımı ve gözlemlenebilir kararlar.
- **Sınırlamalar.** Tek sentetik kavşak, sabit doluluk varsayımları, ölçüm bitiminde sağdan sansür, sınırlı ajan seed’leri ve yarışan kişi/araç hedefleri.

## Kullanılacak gerçek görseller

| Slayt | Dosya |
| --- | --- |
| Açılış ve altı denetleyici | [assets/release-dashboard.png](assets/release-dashboard.png) |
| Büyük kavşak ve ayrı araç türleri | [assets/light-fullscreen.png](assets/light-fullscreen.png) · [assets/release-transit.png](assets/release-transit.png) |
| Ambulans önceliği | [assets/light-ambulance.png](assets/light-ambulance.png) |
| DQN aksiyonu ve Residual strateji geçmişi | [assets/release-decision.png](assets/release-decision.png) · [assets/release-residual.png](assets/release-residual.png) |
| İnsan merkezli etkileşimli örnek | [assets/v2-about.png](assets/v2-about.png) |
| Tarihsel ve bağımsız bilimsel dashboard | [assets/s10-dashboard.png](assets/s10-dashboard.png) · [assets/v2-dashboard.png](assets/v2-dashboard.png) · [assets/v2-filtered.png](assets/v2-filtered.png) |

## Kaynakça

- Sutton, R. S. ve Barto, A. G. (2018). *Reinforcement Learning: An Introduction*, 2. baskı. MIT Press. [Yayınevi](https://mitpress.mit.edu/9780262039246/reinforcement-learning/)
- Mnih, V. ve diğerleri (2015). *Human-level control through deep reinforcement learning*. Nature, 518, 529–533. [Makale](https://www.nature.com/articles/nature14236)
- Alvarez Lopez, P. ve diğerleri (2018). *Microscopic Traffic Simulation using SUMO*. IEEE ITSC, 2575–2582. [DOI](https://doi.org/10.1109/ITSC.2018.8569938)
- Raffin, A. ve diğerleri (2021). *Stable-Baselines3: Reliable Reinforcement Learning Implementations*. JMLR, 22(268), 1–8. [Makale](https://www.jmlr.org/papers/v22/20-1364.html)
