# İnsan merkezli adalet mekanizması

TrafficMind’de adalet iki ayrı kararla yapılandırılır. Yumuşak ceza insan merkezli ödülde bireysel aşırı beklemeyi ölçer. Deterministik müdahale ise sürekli bekleyen bir faz grubuna güvenli yeşil talebi üretir. Birinin kapatılması diğerini değiştirmez.

## Yumuşak ceza

Bir araç `t` adımında duruyorsa, o adım sonundaki bölüm boyunca birikmiş duruş süresi `wᵢ(t)` olarak ölçülür. Bu araç için eşik üstü katkı `max(0, wᵢ(t) − T) × dt` olur. Karar aralığında bu katkılar tüm durmuş araç ve adımlar üzerinden toplanır. Sayaçtan alınan aralık farkı `ΔA` araç·s² birimindedir. Ödülde kullanılan `F = ΔA / T` araç·s cinsindendir.

Varsayılan `T = 90 s`, `EnvConfig.waiting_threshold_s` ile değiştirilir. Eşik altında ve tam eşikte ek ceza sıfırdır. Bir araç 91. ve 92. birikimli bekleme saniyelerini aynı karar aralığında doldurursa `ΔA = 1 × 1 + 2 × 1 = 3 araç·s²`. Hareketli araç bu integrale katkı vermez. `HumanCentricReward(fairness_weight=...)` ile `λf` ayarlanır, 0 ile ceza kapatılır. [Ödül formülleri ve örnek](reward_design.md)

## Deterministik müdahale

`FairnessConfig(enabled=True, max_unserved_s=90.0)` müdahaleyi etkinleştirir. Genel ortam ve learned controller’da varsayılan kapalıdır. Yumuşak cezanın araç başına eşiği ve bu kuralın faz grubu eşiği ayrı parametrelerdir.

1. Her simülasyon adımında iki faz grubu gözlenir. Bir grubun en az bir giriş kuyruğunda duran araç varsa ve o gruba yeşil verilmiyorsa süre başlar. Kuyruk boşalır veya grup yeşile ulaşırsa sayaç sıfırlanır. Süre, ambulans önceliği sırasında da izlenir.
2. Ambulans önceliği etkinse karar ona aittir. Normal politika tahmini ve adalet müdahalesi bu karar anında çalışmaz. Normal kontrol, bir sonraki planlı karar anında devam eder.
3. Normal karar anında ışık yeşilse, en uzun süredir hizmet alamayan ve eşiğe ulaşmış grup seçilir. Eşitlikte faz grubu sırası kullanılır. Ajan zaten gereken fazı talep ediyorsa ilave müdahale kaydı oluşmaz.
4. Sarı veya tüm-kırmızı sırasında adalet kuralı yeni bir hedef başlatmaz. Sürmekte olan geçişin hedefi halen eşik üstü bir gruptaysa ve ajan geçişi başka yöne çevirmek istiyorsa yönlendirme talebi `0` ile değiştirilir. Mevcut geçiş tamamlanır.
5. Faz taleplerini `SafeSignalController` uygular. Minimum yeşil, sarı ve tüm-kırmızı koşulları geçerlidir. Eşiğe ulaşılması yeşilin anında başlayacağı veya araçların bir sonraki yeşilde geçebileceği anlamına gelmez.

Eğitim ortamı ve canlı/deney `LearnedPolicyController` aynı `FairnessGuard` sınıfını kullanır. Eğitimde `EnvConfig.fairness` üzerinden, canlı veya deney controller’ında `LearnedPolicyController(..., fairness=...)` ya da `from_directory(..., fairness=...)` üzerinden yapılandırılır. Aynı modeli müdahale açık ve kapalı karşılaştırmak için controller fabrikasında yalnızca `enabled` değiştirilebilir. Model artefaktı, seed, talep, süre ve ambulans ayarı sabit tutulmalı. Deney grubu kimlikleri farklı olmalı. Klasik controller’lar mevcut ambulans ve sinyal davranışlarını kullanır.

Müdahale kaydı simülasyon zamanı, neden, hedef faz, hizmet alamama süresi, önerilen aksiyon ve uygulanan aksiyonu taşır. Gymnasium kaydı `info["fairness_intervention"]` alanına yazar, backend aynı olayı günlüğe geçirir ve deney çıktısı olayları `control.fairness_interventions` altında saklar. Uygulanan aksiyon güvenlik katmanına iletilen karardır. Gymnasium `request_status` alanı, faz talebinin örneğin sıraya alındığını veya geçişi başlattığını ayrıca bildirir.

## Gerçek SUMO doğrulaması

`public_transport_heavy` senaryosunda seed 42 ve 240 saniyelik koşularda iki betikli politika kullanıldı. İlk politika yalnızca Kuzey–Güney yeşilini ister. İkinci politika iki aksa sırayla 30 saniyelik aralıklarla yeşil talep eder. Her satırdaki müdahale karşılaştırması aynı betik, seed ve talep altında yapıldı.

| Politika ve müdahale | Yeşil değişimi | Müdahale | Araç·s | Kişi·s | Geçen araç |
|---|---:|---:|---:|---:|---:|
| Kuzey–Güney, kapalı | 0 | 0 | 2.802 | 43.830 | 70 |
| Kuzey–Güney, 90 s | 3 | 4 | 1.756 | 31.630 | 80 |
| Sırayla yeşil, kapalı | 7 | 0 | 1.185 | 4.227 | 85 |
| Sırayla yeşil, 90 s | 7 | 0 | 1.185 | 4.227 | 85 |
| Sırayla yeşil, 8 s | 12 | 13 | 916 | 3.997 | 90 |

İlk politika için P95 araç beklemesi 168,25 s’den 100,5 s’ye indi ve 90 s’yi aşmaya devam etti. Sırayla hizmet veren betiğe 90 s eşiği müdahale etmedi. 8 s eşiği beş ek yeşil değişimi üretti. Aynı seed ve süreyle `unbalanced_traffic` senaryosunda da 90 s eşiği ile kapalı koşu eşleşti. Eşik 8 s’ye inince değişim sayısı 7’den 12’ye çıkarken kişi beklemesi 4.032’den 3.534 kişi·s’ye indi ve geçen araç sayısı 85’ten 89’a çıktı. Beş ek değişim, iki senaryoda da 30 saniye ek sarı ve tüm-kırmızı süresi anlamına gelir. Ölçülen bu koşularda ek geçişlere rağmen B07 bekleme ve geçiş sonuçları kötüleşmedi. Bu sonuçlar tek seed’li davranış kontrolleridir.

Ambulans senaryosunda aynı seed ve betikli politika ile eğitim ve canlı çalıştırma, öncelik hem açık hem kapalıyken aynı adalet olaylarını, saniye bazında sinyal durumlarını ve çalışma süresi dışındaki B07 metriklerini üretti. Backend günlüğündeki olaylar ile deney kaydındaki olaylar da eşleşti.

10 Aralık 2026’da macOS ARM64 ve SUMO 1.29.0 ile 15 adalet testi başarılı oldu. Ödül testleri dahil 30 yeni test geçti. Tam Python paketinde 139 test başarılı, 1 isteğe bağlı XQuartz GUI testi atlandı ve 95 alt test başarılı oldu.

## Sınırlamalar ve ölçüm

- 90 saniye araç başına kesin bekleme üst sınırı değildir. Karar aralığı, güvenli geçiş süreleri, ambulans önceliği, ağın doygunluğu ve kuyruk boşalma kapasitesi eşiğin aşılmasına yol açabilir.
- Deterministik kural, simülatörün kavşak girişlerindeki duran araç sayısını kullanır. Yeşil hizmet fırsatı olarak sayılır. Hareketi engellenen bir araç yeşil sırasında da bekleyebilir. Giriş kuyruklarına ulaşmamış talep deterministik sayaca dahil değildir. Ödül bu talebin giriş gecikmesini ayrıca ölçer.
- Yeni bir faza geçiş kapasite maliyeti taşır. Örneğin 4 s sarı ve 2 s tüm-kırmızı sık tekrarlanırsa geçiş sayısı ve kişi beklemesi kötüleşebilir. Düşük eşik veya uzun karar aralığı etkisi, aynı politika ve aynı talep altında aç/kapat deneyleriyle ölçülmeli. Müdahale sayısı ve yeşil değişimleri, B07 kişi/araç beklemesi, P95 ve geçiş sayısıyla birlikte raporlanmalı.

```bash
.venv/bin/python -m pytest -q -s tests/test_s06_fairness.py
```

## Optimizasyon protokolü

Öğrenilmiş politikanın etkisini ayırmak için kişi ödülüyle hard müdahalesiz soft katsayıları 0, 0,5 ve 1,0 ayrı koşul olarak tanımlandı. Soft katsayısı 1,0 ve 90 s hard eşiği tam referans koludur. Aynı ağırlıkla kapalı, 60, 90 ve 120 s çalışma anı probu, hard müdahalenin doğrudan etkisini ayrı ölçer. B07 adalet metriğindeki 90 s değerlendirme eşiği bütün kollarda sabittir. [Ablation tasarımı](ablation_study.md)

### Sabit 20.000 adım ağırlıklarıyla 510–524 paneli

| Hard eşik | Kişi s | Araç s | P95 s | Maks. s | >90 s | Yön farkı s | Yeşil değişimi | Müdahale toplamı | Geçen araç / yolcu | Ambulans s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| Kapalı | 15,279 | 16,028 | 49,54 | 90,93 | %1,06 | 13,85 | 11,80 | 0 | 145,27 / 604,27 | 5,00 |
| 60 s | 15,046 | 15,638 | 47,24 | 82,27 | %0,73 | 11,50 | 12,07 | 3 | 145,67 / 604,67 | 5,00 |
| 90 s | 15,080 | 16,009 | 49,71 | 89,20 | %0,94 | 13,07 | 11,87 | 1 | 145,07 / 604,07 | 5,00 |
| 120 s | 15,279 | 16,028 | 49,54 | 90,93 | %1,06 | 13,85 | 11,80 | 0 | 145,27 / 604,27 | 5,00 |

Müdahale sayısı 15 bölümün toplamı. Diğer sütunlar bölüm ortalamasıdır. Ambulans beklemesi ambulanslı üç bölümün ortalamasıdır. 60 s eşiğinin üç müdahalesi ve 90 s eşiğinin bir müdahalesi dengesiz trafik vakalarında oluştu. 120 s, bu panelde hiçbir müdahale üretmedi ve kapalı koşuyla aynı sonuçları verdi. 90 s, kapalı koşuya göre maksimumu kısaltırken P95’i 0,17 s yükseltti. 60 s, P95’i 2,30 s ve maksimumu 8,67 s düşürürken bölüm başına 0,27 ek yeşil değişimi üretti. Bu farklar aynı öğrenilmiş politikanın çalışma anındaki etkisidir. Ambulans önceliği açıktı ve bekleme bu probda değişmedi.

30.000 adımlık Human-Centric modelindeki ayrı tanılamada 60 s eşik geliştirme panelinin P95 toleransını geri kazandırdı. Bu gözlem yeni doğrulama için aday oluşturur. Seçilen 20.000 adım modelinin 90 s ayarı araştırma artefaktında tutuldu. [30.000 adım tanılaması](rl_optimization_analysis.md)

![Öğrenilmiş politikanın çalışma anı adalet eşiğine duyarlılığı](assets/rl_optimization_fairness.svg)

## Nihai çalışma öncesi üç seed

525–539 panelinde önceki Human-Centric 20.000 adım ağırlıklarıyla üç ajan seed’i ölçüldü. Her hard ayar için 45 bölüm. Soft katsayı, güvenlik ve ambulans önceliği sabitti. Sütunlar ortalama, son sütun bölüm başına müdahale.

| Hard | Kişi s | Talep kişi s | Araç s | P95 s | Maks. s | >90 s | Yön farkı s | Araç / yolcu | Ambulans s | Yeşil | Müdahale |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| Kapalı | 15,535 | 17,452 | 16,572 | 47,37 | 83,78 | %0,82 | 13,02 | 147,98 / 603,64 | 0,67 | 13,53 | 0 |
| 60 s | 15,525 | 17,442 | 16,502 | 46,61 | 83,16 | %0,67 | 12,58 | 148,11 / 602,04 | 0,67 | 13,58 | 0,089 |
| 90 s | 15,522 | 17,439 | 16,564 | 47,22 | 83,78 | %0,76 | 12,98 | 148,00 / 603,67 | 0,67 | 13,56 | 0,022 |
| 120 s | 15,535 | 17,452 | 16,572 | 47,37 | 83,78 | %0,82 | 13,02 | 147,98 / 603,64 | 0,67 | 13,53 | 0 |

60 s P95 ve maksimumu düşürdü. Değişim seed 7’de oluştu. Seed 21 ve 42 sonuçları aynı kaldı. Üç seed’in birleşik kişi skoru 90 s’de 16,48022, 60 s’de 16,48364. Önceden sabitlenen skor artmama kuralı uyarınca nihai eğitime 90 s ile devam edildi. Sabit ağırlık probunda bazı çalışma eşikleri eğitimdekinden farklıydı. [Nihai protokol](final_training.md)
