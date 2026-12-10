# TrafficMind doğrulama ve model seçimi

Bu protokol aday eğitimlerinden önce sabitlendi. Her aday aynı beş senaryoyu, 300 s bölümü, 5 s karar aralığını, ambulans önceliğini ve sinyal güvenliğini kullanır. Geliştirme doğrulaması 510–524, seçilen adayları doğrulamak için ayrılan ikinci panel 560–574. Nihai trafik seed’leri 42–46 bu aşamada kullanılmaz.

Her panel, her senaryodan üç koşu içerir. İlk beş koşuda senaryo varsayılanları geçerlidir. İkinci blokta yoğunluk 1,20, üçüncü blokta 0,85 ile çarpılır. `public_transport_heavy` senaryosunda aynı iki blokta otobüs başına 60 ve 25 kişi varsayılır. Bunlar simülasyon varsayımlarıdır. Senaryoların sırası ve değişkenler bütün adaylar ile iki klasik controller için aynıdır. Her koşunun talep parmak izi kontrol edilir.

## Seçim kuralı

1. Eğitim ve doğrulaması tamamlanmış, sonlu metrik üreten ve güvenlik hatası bulunmayan checkpoint’ler adaydır.
2. Her metrik, paneldeki 15 koşunun eşit ağırlıklı ortalamasıdır. Ambulans beklemesi yalnızca ambulans görülen koşulardan hesaplanır. Yön farkı aynı koşuda araç girmiş yönlerin en yüksek ve en düşük ortalama araç beklemesinin farkıdır. Her koşunun P95 ve maksimum değeri ayrı hesaplanır, sonra koşu ortalaması alınır.
3. Density-Based doğrulama paneli, yan etkiler için ortak referanstır. Adayda geçen araç sayısı referansın en az %95’i, P95 araç beklemesi en fazla %125’i, maksimum araç beklemesi en fazla %135’i olmalıdır. Ambulans beklemesinin referansı 10 s’den fazla aşmaması gerekir. Bunlar seçim toleranslarıdır ve nihai hedef değildir.
4. Toleransı karşılayan adaylar önce gelir. İhlal durumunda önce ihlal sayısı, sonra referansa göre normalize edilmiş ihlal büyüklüğü kullanılır. Human-Centric ailede asıl skor, ağ içi kişi beklemesi ile giriş beklemesini içeren talep bazlı kişi gecikmesinin eşit ağırlıklı ortalamasıdır. Standard ailede aynı hesap araç biriminde yapılır. Eşitlikte önce P95, sonra daha az faz değişimi tercih edilir.
5. Stage A’da iki aileye aynı dört konfigürasyon uygulanır. En iyi ortak konfigürasyon için aile içi sıralamaların toplamı alınır. Eşitlikte iki aileden daha düşük dereceyi alan tarifin derecesi karşılaştırılır. İkinci eşitlikte alfabetik sıra kullanılır. Stage B’de iki aile bu ortak konfigürasyonla ve aynı bütçeyle devam eder. Ek insan merkezli ablation’lar bileşen analizi içindir ve bu sıralamaya dahil edilmez.
6. 560–574 paneli seçim bittikten sonra genelleme kontrolü olarak açılır. Bu panelle yeni eşik veya hiperparametre seçilmez. Nihai model seçimi ve nihai test sonraki onaya bağlıdır.

Ortalama ödül aileler arası seçim metriği değildir. İnsan beklemesi ile throughput, P95, maksimum, 90 s aşım oranı, giriş beklemesi ve ambulans göstergeleri birlikte raporlanır.

## Bağımsız doğrulama, 560–574

Seçim 510–524 paneliyle sabitlendi. Standard steady 30.000 adım, Human-Centric steady 20.000 adım ve 90 s hard eşikle değerlendirildi. Her iki araştırma adayının ZIP özeti checkpoint ve model kartıyla eşleşti. Birer ambulans vakasında model kartını kullanan yerel kontrolcü ile Gymnasium aynı metrikleri, yeşil değişimi ve adalet olay sayısını üretti. Dört kontrolcünün 15’er vakasında trafik talebi parmak izleri eşleşti.

| Kontrolcü | Kişi s | Talep kişi s | Araç s | P95 s | Maks. s | >90 s | Geçen araç | Geçen yolcu | Ambulans s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed-Time | 19,819 | 21,700 | 19,694 | 59,64 | 100,53 | %2,16 | 146,67 | 586,07 | 0,00 |
| Density-Based | 14,563 | 15,742 | 14,949 | 42,79 | 75,47 | %0,53 | 148,80 | 590,53 | 0,00 |
| Standard DQN | 15,228 | 16,417 | 15,256 | 43,94 | 75,40 | %0,45 | 148,27 | 587,67 | 2,00 |
| Human-Centric DQN | 13,364 | 14,589 | 15,612 | 48,32 | 86,00 | %0,71 | 149,87 | 601,27 | 0,67 |

Maksimum sütunu bölüm maksimumlarının ortalamasıdır. Panelde kaydedilen en yüksek araç beklemeleri sırasıyla 181, 150, 153 ve 143 s. Dört kontrolcü de ambulanslı üç koşunun üçünde ambulansı geçirdi. Tablonun ambulans sütunu bu üç koşudaki ortalama beklemedir.

| Kontrolcü | Son anda girişte bekleyen araç | Ortalama kuyruk, araç | Yön farkı, s | Yeşil değişimi/bölüm | Adalet müdahalesi/bölüm |
|---|---:|---:|---:|---:|---:|
| Fixed-Time | 5,07 | 12,06 | 14,03 | 8,00 | 0 |
| Density-Based | 5,60 | 9,75 | 12,14 | 13,20 | 0 |
| Standard DQN | 5,67 | 9,87 | 10,13 | 12,87 | 0 |
| Human-Centric DQN | 4,53 | 10,02 | 13,29 | 11,47 | 0,07 |

Human-Centric’in ağ içi kişi beklemesi Fixed-Time’a göre %32,57, Standard DQN’e göre %12,24 ve Density-Based’e göre %8,23 düşük. Giriş dahil kişi gecikmesi için oranlar %32,77, %11,13 ve %7,33. Human-Centric P95’te Fixed-Time’a göre %18,99 iyileşti, Standard ve Density-Based’e göre sırasıyla %9,95 ve %12,92 yükseldi. İki RL adayı da bağımsız panelde, Density-Based’e göre hesaplanan seçim toleranslarını karşıladı. Ortalama araç beklemesinde en düşük değer Density-Based’e aitti.

| Senaryo | Fixed-Time kişi s | Density-Based kişi s | Standard kişi s | Human-Centric kişi s | P95 sırası Fixed / Density / Standard / Human, s |
|---|---:|---:|---:|---:|---|
| Dengeli | 18,919 | 6,980 | 10,707 | 7,626 | 38,42 / 24,82 / 29,08 / 33,42 |
| Dengesiz | 24,897 | 10,161 | 9,461 | 8,351 | 57,85 / 41,35 / 39,80 / 51,37 |
| Toplu taşıma | 11,889 | 11,061 | 10,806 | 9,832 | 41,20 / 31,07 / 29,53 / 37,10 |
| Yoğun saat | 28,190 | 28,375 | 28,720 | 26,758 | 99,87 / 70,18 / 68,63 / 68,10 |
| Ambulans | 15,202 | 16,237 | 16,445 | 14,256 | 60,88 / 46,53 / 52,67 / 51,60 |

Toplu taşıma senaryosunda kişi beklemesi Fixed-Time’a göre %17,30, Density-Based’e göre %11,12 ve Standard’a göre %9,02 düşük. %20–35 hedefi karşılanmadı. Aynı üç vakada Human-Centric ortalama 884,67 yolcu geçirdi. Fixed-Time, Density-Based ve Standard sırasıyla 847,00, 852,33 ve 851,67 yolcu geçirdi.

Aksiyon sırası keep, kuzey–güney ve doğu–batıdır. 900 kararın önerilen dağılımı Standard için 125/531/244, Human-Centric için 246/413/241. Uygulanan dağılımlar 124/528/248 ve 245/409/246. Gerçek yeşil değişimi Human-Centric’te bölüm başına 11,47 ile Standard ve Density-Based’in altında, Fixed-Time’ın 8,00 değerinin üzerinde.

![Bağımsız doğrulama, senaryo sonuçları ve aksiyon dağılımları](assets/rl_optimization_validation.svg)

## Üç ajan seed’inde kararlılık

Her aile için ilk seçimde sabitlenen checkpoint adımı ek seed’lerde de kullanıldı. Sonuçlar aynı 560–574 trafik panelinden, üç eşleşen ajan seed’inden geliyor. Seed 21 ve 42 ile eğitilen modeller 30.000 adıma kadar çalıştı. Human-Centric değerlendirmesi önceden sabitlenen 20.000 adımda yapıldı.

| Aile | Ajan seed | Kişi s | Talep kişi s | Araç s | P95 s | Maks. s |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 7 | 15,228 | 16,417 | 15,256 | 43,94 | 75,40 |
| Standard | 21 | 16,589 | 17,741 | 15,829 | 49,77 | 90,80 |
| Standard | 42 | 14,066 | 15,324 | 15,113 | 40,55 | 70,27 |
| Human-Centric | 7 | 13,364 | 14,589 | 15,612 | 48,32 | 86,00 |
| Human-Centric | 21 | 13,456 | 14,504 | 15,741 | 46,67 | 85,53 |
| Human-Centric | 42 | 16,392 | 18,490 | 16,781 | 42,24 | 69,13 |

Üç seed’de kişi beklemesi Standard’da 15,294 ± 1,263, Human-Centric’te 14,404 ± 1,722 s/kişi. Değerler ortalama ± örneklem standart sapmasıdır. Human-Centric ortalaması Fixed-Time’a göre %27,32, Standard DQN’e göre %5,82 düşük. Ajan seed 42’de Human-Centric kişi beklemesi eşleşen Standard’ın üzerinde. Giriş dahil kişi gecikmesi üç seed’de 15,861 s/kişi ile Density-Based’in 15,742 s/kişi değerinin yaklaşık %0,76 üstünde. Ajan seed’i başına aynı trafik vakaları kullanıldığı için 45 çıktıyı bağımsız eğitim tekrarları olarak yorumlamak uygun değildir.

## Araştırma artefaktları

- Standard seçimi `models/standard_dqn/training_runs/opt-20261210-v1-steady/selected-validation/`. SHA-256 `81006224a6992025d55dab4663f7cb1a8b81f1ea81e29dc2384c1a3824310920`.
- Human-Centric seçimi `models/human_centric_dqn/training_runs/opt-20261210-v1-steady/selected-validation/`. SHA-256 `8f303cc5127332e3f727491d1ba7ee40d65b4b1a4d56194ef581072e90abc76d`.
- Çalışma tabloları `.local-tools/opt-20261210-v1/` altında `confirmation`, `confirmation-cases`, `confirmation-replicates` ve `selection` kayıtlarında. Her model kartı gözlem şemasını, ödülü, adaleti, SHA-256 özetini ve doğrulama sonuçlarını taşır.

## Nihai çalışma paneli

Bu belgede yer alan 560–574 sonuçları önceki araştırmaya aittir ve artık gözlenmiştir. Nihai çalışma, yenilenmiş seçimleri 510–524 ile sabitler ve ayrı 580–594 panelinde doğrular. Önceki aynı-seed araştırma checkpoint’leri, yeni checkpoint’lerle ortak toleranslar altında değerlendirilir. Üç seed içindeki medyan skora en yakın uygun politika yayımlanacak modeli belirler. 580–594 sonuçları bu seçimi değiştirmez. [Nihai protokol](final_training.md)

Nihai temsilciler yeni koşulardan Standard seed 21 ve Human seed 42, ikisi de 30.000 adım. Altı seed seçiminin üçünde önceki araştırma checkpoint’i, üçünde yeni checkpoint kazandı. Bağımsız panelde iki temsilci ortak toleransları karşıladı. Human kişi beklemesinde 13,575 s/kişi, Standard 15,434 s/kişi ölçtü. Human araç P95’i 52,28 s, Standard P95’i 43,19 s. Temsilci ve üç seed toplu sonuçları ayrı raporlandı. [Nihai ölçümler](final_training.md) · [Yayınlanan kartlar](final_model_cards.md)
