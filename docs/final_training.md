# TrafficMind nihai DQN çalışması

## Deneylerden önce sabitlenen protokol

Çalışma kimliği `final-20261210-v1`. Eğitim trafik seed’leri 1000–1999 aralığında. Ajan seed’leri 7, 21 ve 42. Ön kararlar 525–539 panelinde, nihai koşuların checkpoint ve model seçimi 510–524 panelinde yapılır. 580–594 paneli seçim kilitlendikten sonra doğrulama için açılır. Daha önce görülen 560–574 bu aşamada seçim veya bağımsız doğrulama paneli olarak kullanılmaz. S10 için 42–46 ayrılır. Her panel aynı 15 vakalık yoğunluk ve yolcu protokolünü, 300 s bölüm ve 5 s karar aralığını kullanır.

- Adalet probu, önceki üç Human ajanının 20.000 checkpoint’ini sabit tutar. Kapalı, 60, 90 ve 120 s ayarları 525–539’da ölçülür. Kapalı ve 120 s tanılayıcıdır. 60 s her seed’de ortak toleransları karşılar, birleşik kişi skoru hiçbir seed’de 90 s’ye göre %2’den fazla yükselmez, üç seed ortalama skoru artmaz ve P95/maksimumdan en az biri iyileşirken diğeri artmazsa 60 s seçilir. Diğer durumda 90 s korunur.
- Ödül karşılaştırmasında Human v1, steady, seçilen adalet eşiği ve üç eşleşen ajan seed’iyle saf kişi ödülü ve 1,25 kişi/araç karma ödülü ayrı ayrı sıfırdan 20.000 adım eğitilir. Bu kısa koşular aynı 20.000 adımlık epsilon takvimini kullanır. Karma ödül için saf ödüle karşı aynı %2 seed sınırı, ortalama skor ve uç bekleme kuralı geçerlidir. Yetersiz kanıtta saf kişi ödülü korunur.
- Nihai altı koşu yeni ağırlıklarla 100.000 karara kadar eğitilir. Her 10.000 adımda 510–524 paneli kullanılır. Algoritmik erken durdurma kullanılmaz. CPU, iki işçi, işçi başına bir Torch thread ve headless SUMO kullanılır.
- Ortak toleranslar Density-Based’e göre araç throughput ≥ %95, P95 ≤ %125, ortalama maksimum ≤ %135 ve ambulans beklemesi en fazla +10 s. Trafik sinyali ihlali koşuyu geçersiz kılar. Human birleşik skoru ağ içi ve giriş dahil kişi beklemesinin eşit ağırlıklı ortalamasıdır. Standard araç karşılıklarını kullanır. Tolerans karşılanınca düşük skor, P95 ve yeşil değişimi sırasıyla tercih edilir.
- Her seed’de tolerans içindeki en iyi checkpoint, aynı seed’in önceki araştırma checkpoint’i ile 510–524’te karşılaştırılır. Önceki araştırma kontrolü Standard 30.000, Human 20.000 ve Human hard 90 s. Tolerans içinde olan ve daha iyi sıralanan checkpoint o seed için korunur. Yayımlanacak temsilci, tolerans içindeki seçili seed’lerin birleşik skor medyanına en yakın olanıdır. Eşitlikte düşük seed kullanılır. Uygun seed yoksa o aileye nihai kart yayımlanmaz. Bağımsız panel açıldıktan sonra seçim değişmez.

Talep parmak izleri her panelde klasik ve öğrenilmiş kontrolcüler arasında karşılaştırılır. Eğitim ve canlı inference, yayınlanan kartın hard adalet ayarını kullanır. Sabit ağırlık probundaki farklı eşikler yalnızca çalışma anı tanılamasıdır.

## Ön deneyler ve nihai konfigürasyon

Adalet karşılaştırmasında 60 s, 90 s’ye göre P95’i 47,22’den 46,61 s’ye ve ortalama maksimumu 83,78’den 83,16 s’ye indirdi. Fark seed 7’de görüldü. Üç seed birleşik skoru 16,48022’den 16,48364’e yükseldiği için 90 s korundu. Karma ödül üç seed’in kişi beklemesini 16,553’ten 15,468 s/kişiye düşürdü. Seed 7’nin birleşik skoru %4,30 yükselerek %2 toleransını aştı. Nihai Human koşuları saf kişi ödülü, soft 1 kişi/araç ve hard 90 s ile başlatıldı. [Adalet ayrıntıları](fairness.md) · [Ödül ablation’ı](ablation_study.md)

İki aile SB3 DQN MlpPolicy, 64–64 gizli katman, Adam, öğrenme hızı 0,0003, gamma 0,97, batch 64, replay 50.000, warm-up 1.000, güncelleme sıklığı dört karar ve hedef ağ sıklığı 2.000 ile eğitildi. Epsilon 1,0’dan 50.000 adımda 0,10’a indi. Standard araç ödülü ve 36 özellikli v1 ile, Human kişi ödülü ve 44 özellikli v1 ile çalıştı. Standard adaleti kapalı. Ambulans önceliği iki ailede açık.

## Altı koşu ve 510–524 checkpoint seçimi

Her koşu sıfırdan 100.000 adıma ulaştı. Araştırma checkpoint’leri aynı geliştirme taleplerine göre seçime girdi. Skorlar aileye göre araç veya kişi birimindedir. Eğitim süresi checkpoint ve doğrulama yazımından ayrıdır.

| Aile | Seed | Eğitim s | Adım/s | RSS MiB | En iyi yeni adım / skor | Araştırma adımı / skor | Seçilen |
|---|---:|---:|---:|---:|---|---|---|
| Standard | 7 | 1.035,35 | 96,59 | 329,84 | 30.000 / 15,627 | 30.000 / 15,530 | Araştırma 30.000 |
| Human | 7 | 1.035,51 | 96,57 | 332,61 | 30.000 / 15,996 | 20.000 / 15,647 | Araştırma 20.000 |
| Standard | 21 | 1.039,23 | 96,22 | 382,72 | 30.000 / 15,346 | 30.000 / 16,796 | **Yeni 30.000, temsilci** |
| Human | 21 | 1.046,34 | 95,57 | 382,97 | 20.000 / 16,046 | 20.000 / 14,954 | Araştırma 20.000 |
| Standard | 42 | 1.042,32 | 95,94 | 303,70 | 90.000 / 15,175 | 30.000 / 15,874 | Yeni 90.000 |
| Human | 42 | 1.048,73 | 95,35 | 320,39 | 30.000 / 15,046 | 20.000 / 17,543 | **Yeni 30.000, temsilci** |

Her koşuda 1.666 bölüm tamamlandı. 10.000 adım aralığında 60 doğrulama checkpoint’i üretildi. Son replay doluluğu 50.000 ve optimizer güncelleme sayısı 24.750. Her Human seed’inin en düşük sınırsız kişi skoru daha geç ortaya çıktı. Seed 7’nin 80.000 adımı 11,765 skorla 53,94 s P95 verdi ve 52,725 s sınırını aştı. Seed 21’in 100.000 adımı 12,089 skorla 59,97 s P95 ve 105,93 s maksimum, seed 42’nin 90.000 adımı 11,334 skorla 61,31 s P95 ve 104,67 s maksimum verdi. İki geç checkpoint P95 ve maksimum sınırlarını birlikte aştı. Replay dolduktan sonraki kişi kazancı, uç bekleme toleranslarıyla birlikte değerlendirildi.

![Altı koşunun ödül, kayıp ve epsilon eğrileri](assets/rl_final_learning.svg)

![Checkpoint bazında geliştirme doğrulaması](assets/rl_final_checkpoints.svg)

## 580–594 bağımsız doğrulaması

Seçim dosyası yazıldıktan sonra panel açıldı. Tablodaki karşılaştırma iki yayımlanan temsilci ve klasik kontrolcülerle 15 eşlenmiş vakadan gelir. Bekleme, geçiş ve giriş metrikleri vaka ortalamalarıdır. Maksimum sütunu vaka maksimumlarının ortalamasıdır. Ambulans sütunu yalnız üç ambulanslı vakayı kapsar.

| Sistem | Kişi s | Talep kişi s | Araç s | P95 s | Maks. s | >90 s | Geçen araç / yolcu | Ambulans s | Girişte kalan araç |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|
| Fixed-Time | 18,086 | 19,245 | 20,508 | 62,71 | 106,07 | %2,23 | 141,33 / 555,40 | 0,00 | 4,40 |
| Density-Based | 15,740 | 17,159 | 14,245 | 44,49 | 77,07 | %0,95 | 145,87 / 540,33 | 0,00 | 5,27 |
| Standard seed 21 | 15,434 | 16,811 | 14,568 | 43,19 | 85,33 | %1,09 | 147,13 / 546,53 | 1,67 | 3,93 |
| Human seed 42 | 13,575 | 14,641 | 17,468 | 52,28 | 93,80 | %1,50 | 144,93 / 562,13 | 3,67 | 3,27 |

Human kişi beklemesi Fixed-Time’a göre %24,94, Density-Based’e göre %13,75 ve Standard’a göre %12,04 düştü. Giriş dahil kişi gecikmesi sırasıyla %23,93, %14,68 ve %12,91 düştü. P95 Fixed-Time’a göre %16,63 düştü, Density-Based’e göre %17,51 ve Standard’a göre %21,04 arttı. Human geçen yolcuda üç referansı geçti. Geçen araçta Density-Based’in %0,64 ve Standard’ın %1,50 altında kaldı. En kötü tek araç beklemesi Human’da 201 s, Standard’da 174 s, Density-Based’de 162 s ve Fixed-Time’da 189 s. İki temsilci de önceden belirlenen ortak toleransları karşıladı.

| Senaryo | Fixed kişi s | Density kişi s | Standard kişi s | Human kişi s | Standard / Human P95 s |
|---|---:|---:|---:|---:|---|
| Dengeli | 11,631 | 8,346 | 9,086 | 8,236 | 28,02 / 34,57 |
| Dengesiz | 16,997 | 7,696 | 8,995 | 7,772 | 31,62 / 42,43 |
| Toplu taşıma | 11,470 | 13,759 | 13,388 | 9,264 | 27,85 / 40,43 |
| Yoğun saat | 28,054 | 28,680 | 26,637 | 23,997 | 75,28 / 76,67 |
| Ambulans | 22,277 | 20,219 | 19,063 | 18,609 | 53,18 / 67,28 |

Human dört senaryoda kişi beklemesinde ilk sırada. Dengesiz trafikte Density-Based 0,076 s/kişi önde. Toplu taşımada Human’ın kişi kazancı Standard’a göre yaklaşık %30,8. Daha yüksek araç P95’i bu senaryoda da sürüyor. Aksiyon sırası koru, kuzey–güney, doğu–batı. 900 öneride Standard 392/320/188, Human 69/411/420. Uygulanan sayılar 384/318/198 ve 68/410/422. Gerçek yeşil değişimi bölüm başına 12,53 ve 12,47. Bağımsız panelde yayımlanan Human’ın hard adaleti tetiklenmedi. Uzun Human koşularının eğitiminde toplam 949 adalet olayı kaydedildi.

| Grup | Kişi s | Talep kişi s | Araç s | P95 s | Maks. s |
|---|---:|---:|---:|---:|---:|
| Standard seçilenler | 15,017 ± 0,621 | 16,259 ± 0,732 | 14,386 ± 0,162 | 44,918 ± 2,199 | 85,444 ± 4,101 |
| Human seçilenler | 14,447 ± 0,891 | 15,515 ± 0,848 | 15,930 ± 1,339 | 49,920 ± 2,041 | 86,378 ± 6,470 |
| Standard yalnız yeni koşuların en iyileri | 14,846 ± 0,566 | 16,090 ± 0,693 | 14,444 ± 0,118 | 44,454 ± 2,553 | 83,689 ± 6,882 |
| Human yalnız yeni koşuların en iyileri | 13,729 ± 0,332 | 14,981 ± 0,342 | 17,218 ± 1,123 | 51,757 ± 1,531 | 92,800 ± 4,452 |
| Önceki Standard araştırma | 15,721 ± 1,632 | 16,912 ± 1,630 | 14,962 ± 0,678 | 47,039 ± 5,455 | 85,889 ± 8,065 |
| Önceki Human araştırma | 15,133 ± 0,642 | 16,261 ± 0,658 | 15,577 ± 0,735 | 47,058 ± 2,917 | 79,444 ± 5,629 |

Değerler üç ajan seed’inin ortalaması ± örneklem standart sapmasıdır. Seçilen Human grubu Standard’a karşı kişi beklemesini %3,80, önceki Human grubuna karşı %4,53 düşürdü. Aynı grubun talep kişi gecikmesi Density-Based’den %9,58 düşük. Yalnız yeni koşuların en iyi checkpoint’leri karşılaştırıldığında Human üç eşleşen seed’in üçünde Standard’dan düşük kişi beklemesi üretti. Ortalamada fark %7,52. Yeni Human koşularının kişi beklemesi sapması önceki araştırmadaki 0,642 s’den 0,332 s’ye düştü. Seçilen politika kümesinde bu sapma 0,891 s’ye çıktı. Bağımsız gözlemler önceden dondurulan seçimi değiştirmedi.

Önceki yayımlanmış Human seed 7 checkpoint’i aynı yeni panelde 15,357 s/kişi ve 48,74 s P95 üretti. Yeni temsilci kişi beklemesini %11,60 iyileştirdi ve P95’i %7,26 yükseltti. Aynı seed 42 araştırma politikasına göre kişi beklemesi %13,16 düşük ve P95 %19,65 yüksek. Eski 560–574 panelinin 48,32 s P95 değeri doğrudan karşılaştırmaya katılmadı.

![Bağımsız panelde senaryo metrikleri](assets/rl_final_scenarios.svg)

![Aksiyonlar ve CPU süresi ile kişi beklemesi](assets/rl_final_actions_runtime.svg)

## Güvenilirlik ve kullanım

İki işçiyle altı ödül komutu üç dalgada 11 dk 36 sn, altı nihai komut üç dalgada 57 dk 2 sn sürdü. 60 checkpoint ZIP dosyasının ve iki model kartındaki nihai ZIP dosyalarının SHA-256 değerleri doğrulandı. 165 Python testi ve 95 alt test geçti. İsteğe bağlı XQuartz GUI testi atlandı. `pip check` ve `git diff --check` temiz. Trafik sinyali doğrulayıcısı hata üretmedi. Eğitim günlüklerinde nihai altı koşuda dokuz, ödül taramasında sekiz acil frenleme uyarısı var. Nihai uyarıların yedisi `:center_14_0` şeridinde oluştu. Çalışma sonunda açık TrafficMind SUMO süreci bulunmadı.

Bu çalışma S08–S09 için iki taşınabilir CPU paketi üretti. P95, ortalama maksimum ve 90 s aşımı özellikle Human için açık performans hedefleri. Tek kavşak, 300 s gözlem ufku, simülasyon yolcu varsayımları ve üç ajan seed’i genelleme sınırlarını belirler. S10 trafik seed’leri 42–46 model eğitimi ve araştırma panellerinde kullanılmadı. [Model kartları ve yerel yükleme](final_model_cards.md)
