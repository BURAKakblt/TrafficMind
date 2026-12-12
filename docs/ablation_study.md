# Yolcu bilgisi, ödül ve adalet ablation çalışması

İnsan merkezli ablation kolları 10.000 adım, ajan seed 7 ve steady-v2 hiperparametreleriyle eğitilir. Aynı trafik sıralaması, doğrulama paneli ve güvenlik kuralları kullanılır. Yolcu bilgisi ölçülürken iki koşul da araç beklemesini ödüllendirir. Diğer karşılaştırmalarda insan gözlemi sabit kalır.

| Kol | Gözlem | Ödül | Soft katsayı | Hard |
|---|---|---|---:|---|
| Standard steady-v2 | standard_v2 | araç | 0 | kapalı |
| vehicle-reward | human_centric_v2 | araç | 0 | kapalı |
| person-only | human_centric_v2 | kişi | 0 | kapalı |
| soft-half | human_centric_v2 | kişi | 0,5 | kapalı |
| soft-only | human_centric_v2 | kişi | 1,0 | kapalı |
| Human steady-v2 | human_centric_v2 | kişi | 1,0 | 90 s |
| mixed | human_centric_v2 | kişi + 1,25 kişi/araç ağırlıklı araç maliyeti | 1,0 | 90 s |

Vehicle-reward ile Standard steady-v2 arasındaki fark gözleme yolcu bilgisinin eklenmesini, vehicle-reward ile person-only arasındaki fark ödülün kişi birimine geçirilmesini sınar. Person-only ve soft-only yumuşak cezayı, soft-only ve Human steady-v2 müdahaleli eğitim ve çalıştırmanın birleşik etkisini ölçer. Soft-half, soft katsayısının duyarlılığına bakar. Mixed, aynı soft ve hard ayarında araç beklemesinin ek etkisini ölçer.

Seçilmiş Human-Centric checkpoint’inde ikinci bir değerlendirme, ağırlıkları sabit tutarak yalnızca çalışma anındaki hard müdahale ayarını kapalı, 60, 90 ve 120 s arasında değiştirir. Böylece çalışma anındaki değişim, farklı müdahale kuralları altında öğrenilen politikaların farkından ayrılır. Bu prob 510–524 geliştirme panelinde yapılır. 560–574 bağımsız panelde yeni bir ayar seçilmez.

Bir ablation sıralamasının tek ajan seed’inden gelmesi, farkın farklı eğitim seed’lerinde de korunacağını kanıtlamaz. Ödül büyüklüklerinden başarı sıralaması çıkarılmaz.

## 510–524 panelinde ölçülen 10.000 adım sonuçları

| Kol | Kişi beklemesi, s/kişi | Talep kişi gecikmesi, s/kişi | Araç P95, s | Geçen araç | Hard müdahale/bölüm |
|---|---:|---:|---:|---:|---:|
| Standard steady-v2 | 16,755 | 18,316 | 44,52 | 143,07 | 0 |
| vehicle-reward | 16,092 | 17,584 | 42,98 | 143,27 | 0 |
| person-only | 16,624 | 18,057 | 43,09 | 142,60 | 0 |
| soft-half | 16,583 | 18,142 | 42,35 | 142,13 | 0 |
| soft-only | 16,371 | 17,945 | 42,22 | 141,67 | 0 |
| Human steady-v2 | 17,024 | 18,650 | 43,59 | 141,47 | 0 |
| mixed | 15,507 | 17,049 | 43,36 | 143,07 | 0 |

Aynı araç ödülünde yolcu gözleminin eklenmesi, bu kısa koşuda kişi beklemesini 0,663 s/kişi azalttı. Kişi ödülüne geçiş aynı gözlemde 0,532 s/kişi artışla sonuçlandı. Soft 1,0 kolu person-only kolundan 0,253 s/kişi düşük ve P95’i 0,873 s düşük çıktı. Soft-half kişi beklemesinde benzer, talep bazlı gecikmede zayıf kaldı. Hard müdahaleyle eğitilen steady-v2 kolunun doğrulaması boyunca aktif hard olay görülmedi. Soft-only ile arasındaki fark, çalışma anında gerçekleşen bir adalet müdahalesiyle açıklanamaz. Mixed kolu kısa ablation panelinde en düşük kişi beklemesini verdi. Bu kol birden çok ajan seed’inde veya bağımsız seçim panelinde henüz aynı sonucun alınacağını göstermez.

## Eşit v1 gözlemli 20.000 adım ödül karşılaştırması

Soft 1,0 ve hard 90 s sabit. Karma ödüldeki tek değişiklik araç·s başına 1,25 kişi ek maliyet. Aynı ajan seed’inde başlangıç ağırlığı ve eğitim talepleri ortaktır. 525–539 panelinde her kol ve seed için 15 bölüm ölçüldü.

| Ajan seed’i | Ödül | Kişi s | Talep kişi s | Araç s | P95 s | Maks. s | Birleşik skor |
|---:|---|---:|---:|---:|---:|---:|---:|
| 7 | Saf | 15,678 | 17,366 | 17,931 | 48,57 | 83,53 | 16,522 |
| 7 | Karma | 15,755 | 18,711 | 17,448 | 46,73 | 77,20 | 17,233 |
| 21 | Saf | 16,516 | 19,057 | 17,418 | 43,11 | 77,93 | 17,786 |
| 21 | Karma | 14,494 | 16,864 | 16,406 | 42,74 | 82,40 | 15,679 |
| 42 | Saf | 17,464 | 20,225 | 17,652 | 43,99 | 74,93 | 18,844 |
| 42 | Karma | 16,154 | 18,644 | 17,045 | 42,09 | 74,87 | 17,399 |

İki kol da bütün seed’lerde klasik referans toleranslarını karşıladı. Karma ortalama birleşik skoru 17,718’den 16,770’e düşürdü, ancak seed 7 için %2 skor bozulma sınırını aştı. Eşleşmiş karar kuralı saf ödülü korudu. Bu sonuç v2 ile v1 arasındaki format farkından bağımsız bir ödül karşılaştırmasıdır.

![Üç ajan seed’inde eşleşmiş adalet ve ödül karşılaştırmaları](assets/rl_final_probes.svg)
