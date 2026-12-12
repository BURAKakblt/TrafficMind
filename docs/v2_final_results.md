# TrafficMind V2 · Nihai araştırma raporu

**Human-Centric V1 önerilen model olarak kaldı.** Aday `v2_residual`, öğrenmeyen en güçlü referans `v2_pressure_person_flow`. 720/720 bağımsız koşu başarılı. Nihai panel duvar süresi 416 s. Başlangıç envanterinden son koşuya ilk tur 1,31 saat sürdü. Seçim `4016–4019` trafiğinde yapıldı. `6000–6019` açılmadan önce ağırlık ve konfigürasyon hash’leri kilitlendi.

## Başlıca sonuçlar

| Algoritma | Kişi (s/kişi) | Araç (s/araç) | Giriş dahil (s/kişi) | P95 (s) | Ort. maks. (s) | >90 s (%) | Araç geçişi | Yolcu geçişi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed-Time | 19,40 | 20,00 | 20,66 | 60,90 | 103,72 | 1,79 | 143,39 | 602,67 |
| Density-Based | 14,23 | 14,28 | 15,54 | 41,21 | 74,93 | 0,53 | 146,29 | 608,70 |
| Standard DQN V1 | 14,65 | 14,17 | 15,77 | 41,17 | 78,02 | 0,64 | 148,03 | 614,45 |
| Human-Centric V1 | 13,06 | 16,32 | 14,19 | 46,86 | 82,49 | 0,67 | 145,79 | 619,63 |
| Yaklaşım baskısı | 12,87 | 13,79 | 14,14 | 38,62 | 72,10 | 0,49 | 147,37 | 610,95 |
| V2 adayı | 12,84 | 15,70 | 14,10 | 43,79 | 77,59 | 0,61 | 145,45 | 616,27 |

### Eşleşmiş değişim ve belirsizlik

| Metrik | Fixed-Time | Density-Based | Standard DQN V1 | Human-Centric V1 | Yaklaşım baskısı |
| --- | --- | --- | --- | --- | --- |
| İnsan beklemesi | +33,85% | +9,79% | +12,39% | +1,69% | +0,29% |
| Giriş dahil kişi gecikmesi | +31,77% | +9,29% | +10,62% | +0,65% | +0,33% |
| Araç beklemesi | +21,50% | -9,93% | -10,78% | +3,79% | -13,88% |
| P95 araç beklemesi | +28,09% | -6,27% | -6,38% | +6,55% | -13,40% |
| Maksimum araç beklemesi | +25,19% | -3,55% | +0,55% | +5,94% | -7,61% |
| 90 s üzeri araç oranı | +65,92% | -15,96% | +4,58% | +8,94% | -24,50% |
| Geçen araçlar | +1,44% | -0,57% | -1,74% | -0,23% | -1,30% |
| Geçen yolcular | +2,26% | +1,24% | +0,30% | -0,54% | +0,87% |

| Referans | V2 − referans kişi beklemesi | %95 bootstrap aralığı |
| --- | --- | --- |
| Fixed-Time | -6,57 | -7,75 – -5,49 |
| Density-Based | -1,39 | -2,18 – -0,70 |
| Standard DQN V1 | -1,81 | -2,71 – -1,00 |
| Human-Centric V1 | -0,22 | -0,65 – 0,16 |
| Yaklaşım baskısı | -0,04 | -0,47 – 0,41 |

Seed’ler senaryolar arasında aynı ağırlıktadır. Eşleşme için talep parmak izi ve rota SHA-256 aynı olmalıdır. Yüzde işareti iyi yönü izler. Her güven aralığı trafik seed’ine dayanır. Bir araç bağımsız deney birimi sayılmaz. Aralıklar 1.000 tekrar ve sabit bootstrap RNG’si kullanır. Çoklu keşifsel karşılaştırmalar için anlamlılık ilan edilmedi.

## Beş senaryo · kişi beklemesi

| Senaryo | Fixed-Time | Density-Based | Standard DQN V1 | Human-Centric V1 | Yaklaşım baskısı | V2 adayı |
| --- | --- | --- | --- | --- | --- | --- |
| balanced_traffic | 14,68 | 9,18 | 9,11 | 9,67 | 8,03 | 8,68 |
| unbalanced_traffic | 22,57 | 9,04 | 9,81 | 8,17 | 8,33 | 8,40 |
| public_transport_heavy | 11,25 | 10,73 | 11,42 | 6,96 | 7,43 | 6,43 |
| rush_hour | 29,63 | 27,55 | 27,96 | 25,60 | 26,08 | 25,87 |
| ambulance_emergency | 18,87 | 14,64 | 14,95 | 14,87 | 14,49 | 14,79 |

## Ambulans, fairness ve tamamlanmamış talep

| Denetleyici | Ambulans s kapalı | Ambulans s açık | Kişi s/kişi kapalı | Kişi s/kişi açık | Adalet müdahalesi/ana koşu | Tamamlanmamış araç/ana koşu |
| --- | --- | --- | --- | --- | --- | --- |
| Fixed-Time | 0,00 | 0,00 | 18,87 | 18,87 | 0,00 | 42,08 |
| Density-Based | 11,00 | 0,95 | 14,58 | 14,64 | 0,00 | 38,36 |
| Standard DQN V1 | 9,50 | 0,80 | 14,98 | 14,95 | 0,00 | 36,93 |
| Human-Centric V1 | 18,10 | 0,55 | 14,18 | 14,87 | 0,02 | 38,65 |
| Yaklaşım baskısı | 13,00 | 1,00 | 14,12 | 14,49 | 0,00 | 37,84 |
| V2 adayı | 17,30 | 1,05 | 13,95 | 14,79 | 0,02 | 38,90 |

Girişte bekleyen ve ağda kalan, zamanı gelmiş araçlar ayrı tutuldu. Bekleme 300 s kesiminde sağdan sansürlüdür. Hard guard kümülatif beklemeye üst sınır garantisi vermez. Başarılı nihai koşularda 0 sinyal güvenliği ihlali ve 1 SUMO acil frenleme uyarısı kaydedildi. Bu iki sayaç ayrı tutuldu.

## Kabul ölçütleri ve hedefler

Geliştirme sonrası ayrı doğrulamada aday kabulü **hayır**. Nihai panelde karşılanmayan kriterler **yok**. Yayımlanan öneri `human_centric_dqn`. Aday sonucu görüldükten sonra başka ağırlık seçilmedi.

Araştırma doğrulamasında Residual kişi skoru 14,58 s/kişi, V1 skoru 13,96 s/kişi oldu. Residual bu eşikte elendi. Bağımsız panelde tüm sayısal eşikleri sonradan karşılaması, daha önce kaydedilen yayınlama kararını değiştirmedi. Kişi beklemesi farkının V1’e ve yaklaşım baskısına karşı güven aralıkları sıfırı içeriyor. Yaklaşım baskısının P95, maksimum bekleme ve araç geçişi sonuçları Residual’dan daha iyiydi. Residual toplu taşımada 6,43 s/kişi ile en düşük sonucu verdi. Dengesiz trafikte 8,40 s/kişi ile Density-Based’in 9,04 s değerini geçti, Human-Centric V1’in 8,17 s değerinin gerisinde kaldı.

Residual’ın 120 nihai koşusunda 165, V1’in 120 koşusunda 192 araç 90 saniyeyi aştı. Gözlenen tek araç maksimumları 174 ve 188 saniyeydi. İki denetleyicide de ikişer V1 faz grubu adalet olayı kayda girdi. Tek acil frenleme uyarısı yaklaşım baskısı denetleyicisinin dengeli trafik 6002 koşusundaydı. Bu olay sinyal güvenliği ihlali sayacına girmedi.

| Araştırma hedefi | Ölçülen kişi kazanımı | Hedef alt sınırına erişim |
| --- | --- | --- |
| Fixed-Time karşısında ≥ %35 | +33,85% | Hayır |
| Density-Based karşısında ≥ %10 | +9,79% | Hayır |
| Standard DQN V1 karşısında ≥ %15 | +12,39% | Hayır |

## Pilotlar, üç ajan seed’i ve CPU maliyeti

| Pilot | Kişi skoru | Araç P95 | Duvar süresi (s) | Geçemediği eşikler |
| --- | --- | --- | --- | --- |
| v2_learned_person_v1_s7_t10080 | 19,54 | 60,58 | 104,76 | vehicle_throughput, vehicle_p95, person_score |
| v2_learned_mixed_v1_s7_t10080 | 19,63 | 55,88 | 104,37 | person_score |
| v2_learned_mixed_v3_s7_t10080 | 15,20 | 50,71 | 109,73 | — |
| v2_learned_double_s7_t10080 | 16,16 | 49,07 | 110,39 | — |
| v2_learned_dueling_s7_t10080 | 16,00 | 52,89 | 104,84 | — |
| v2_learned_double_dueling_s7_t10080 | 14,65 | 53,33 | 100,34 | — |
| v2_learned_ppo_s7_t10080 | 15,06 | 58,92 | 105,04 | vehicle_p95 |
| v2_learned_dynamic_s7_t10080 | 15,61 | 48,60 | 104,53 | — |
| v2_learned_tail_s7_t10080 | 15,59 | 51,06 | 106,00 | — |
| v2_learned_constrained_s7_t10080 | 16,50 | 49,29 | 105,13 | person_score |
| v2_learned_curriculum_s7_t10080 | 14,32 | 55,22 | 99,29 | — |
| v2_learned_randomized_s7_t10080 | 16,08 | 49,25 | 109,10 | — |
| v2_learned_per_s7_t10080 | 20,11 | 57,00 | 107,42 | vehicle_p95, person_score |
| v2_learned_pressure_warm_s7_t10080 | 16,33 | 59,05 | 128,67 | vehicle_p95 |
| v2_learned_compact_s7_t10080 | 15,40 | 54,05 | 103,14 | — |

Seçilen eğitim ailesi **curriculum**, her seed için **50400** karar.

| Ajan ve checkpoint | Kişi skoru | Araç P95 | Geçen araç | Kabul |
| --- | --- | --- | --- | --- |
| v2_learned_curriculum_s7_t50400 | 12,48 | 58,19 | 151,80 | Hayır |
| v2_learned_curriculum_s21_t50400 | 11,53 | 52,19 | 153,65 | Hayır |
| v2_learned_curriculum_s42_t50400 | 12,42 | 58,39 | 152,10 | Hayır |

Kayıtlı eğitim işçi duvar sürelerinin toplamı **53,30 dakika**. macOS süreç tepe RSS değerleri yerel bayt cinsinden çevre kayıtlarına yazıldı. Paralel yürüyen süreler duvar takvimine bire bir eklenmez.

## Ablation ve uzun süreli çalışma

### v2-f-ablation

| Kontrolcü | Kişi s | Giriş dahil s | Araç P95 | Geçen araç |
| --- | --- | --- | --- | --- |
| human_centric_dqn | 13,48 | 14,77 | 50,08 | 149,35 |
| v2_pressure_person_flow | 14,80 | 15,83 | 39,04 | 149,65 |
| v2_residual | 14,21 | 15,45 | 45,08 | 149,00 |
| v2_nohard_v2_residual | 14,21 | 15,45 | 45,08 | 149,00 |
| v2_shield_75 | 13,45 | 14,67 | 48,08 | 148,60 |
| v2_learned_person_v1_s7_t10080 | 18,30 | 20,60 | 46,47 | 143,65 |
| v2_learned_mixed_v1_s7_t10080 | 18,55 | 20,56 | 44,08 | 144,30 |
| v2_learned_mixed_v3_s7_t10080 | 12,82 | 13,98 | 41,38 | 149,35 |
| v2_learned_dynamic_s7_t10080 | 13,25 | 14,40 | 40,71 | 148,75 |
| v2_learned_curriculum_s42_t50400 | 12,81 | 13,83 | 66,47 | 148,25 |

### v2-f-resilience-600

| Kontrolcü | Kişi s | Giriş dahil s | Araç P95 | Geçen araç |
| --- | --- | --- | --- | --- |
| fixed_time | 25,28 | 30,25 | 78,94 | 302,65 |
| density_based | 19,28 | 24,07 | 49,84 | 303,25 |
| standard_dqn | 18,65 | 22,09 | 50,81 | 306,95 |
| human_centric_dqn | 17,62 | 21,47 | 60,57 | 304,30 |
| v2_pressure_person_flow | 17,29 | 22,21 | 48,33 | 304,50 |
| v2_residual | 17,14 | 21,48 | 53,55 | 304,50 |

### v2-f-resilience-900

| Kontrolcü | Kişi s | Giriş dahil s | Araç P95 | Geçen araç |
| --- | --- | --- | --- | --- |
| fixed_time | 29,02 | 38,77 | 102,68 | 464,75 |
| density_based | 21,52 | 30,55 | 62,98 | 466,80 |
| standard_dqn | 20,40 | 27,80 | 62,49 | 469,05 |
| human_centric_dqn | 19,10 | 25,95 | 73,24 | 470,20 |
| v2_pressure_person_flow | 18,91 | 28,10 | 58,89 | 467,00 |
| v2_residual | 18,92 | 26,84 | 64,76 | 467,30 |

## Deney kayıtları

| Grup | Koşu | Başarılı | Başarısız | Koşu duvar süresi toplamı (s) |
| --- | --- | --- | --- | --- |
| v2-a-screen | 300 | 300 | 0 | 175,33 |
| v2-a-tune | 300 | 300 | 0 | 172,60 |
| v2-learned-references | 60 | 60 | 0 | 38,34 |
| v2-c-multi-seed | 240 | 240 | 0 | 140,27 |
| v2-d-fixed-validation | 640 | 640 | 0 | 361,77 |
| v2-d-learned-validation | 120 | 120 | 0 | 70,03 |
| v2-f-ablation | 200 | 200 | 0 | 118,91 |
| v2-f-resilience-600 | 120 | 120 | 0 | 115,38 |
| v2-f-resilience-900 | 120 | 120 | 0 | 167,96 |
| v2_learned_ppo_s7_t10080-development | 15 | 15 | 0 | 9,71 |
| v2_learned_double_dueling_s7_t10080-development | 15 | 15 | 0 | 9,05 |
| v2_learned_mixed_v1_s7_t10080-development | 15 | 15 | 0 | 9,30 |
| v2_learned_curriculum_s7_t10080-development | 15 | 15 | 0 | 9,29 |
| v2_learned_mixed_v3_s7_t10080-development | 15 | 15 | 0 | 9,51 |
| v2_learned_person_v1_s7_t10080-development | 15 | 15 | 0 | 9,23 |
| v2_learned_compact_s7_t10080-development | 15 | 15 | 0 | 9,27 |
| v2_learned_constrained_s7_t10080-development | 15 | 15 | 0 | 9,38 |
| v2_learned_double_s7_t10080-development | 15 | 15 | 0 | 9,39 |
| v2_learned_tail_s7_t10080-development | 15 | 15 | 0 | 9,25 |
| v2_learned_dynamic_s7_t10080-development | 15 | 15 | 0 | 9,27 |
| v2_learned_per_s7_t10080-development | 15 | 15 | 0 | 9,44 |
| v2_learned_pressure_warm_s7_t10080-development | 15 | 15 | 0 | 9,10 |
| v2_learned_dueling_s7_t10080-development | 15 | 15 | 0 | 8,97 |
| v2_learned_randomized_s7_t10080-development | 15 | 15 | 0 | 9,46 |

## Yorum ve sınırlamalar

İyileşme en belirgin olarak toplu taşıma ve araç uç beklemesinde görüldü. Dengesiz trafikte V1 hala Residual’ın önünde, güçlü öğrenmeyen yaklaşım baskısı da P95 ve araç throughput’unda daha iyi. Ayrı bir öğrenen meta-controller, action masking ve 1.800 saniyelik ölçüm bu turda çalıştırılmadı. RL katkısı, Residual’ın V1 DQN alt politikası ve ayrı yeni öğrenme kollarından geliyor.

Tek sentetik kavşak, araç doluluğu varsayımları, sonlu bölüm süresi ve sınırlı ajan seed’i genellemeyi sınırlar. Güvenlik sayaçları bu simülasyondaki gözlemdir. Gerçek şehir uygulaması için akış ve toplu taşıma kalibrasyonu, çok kavşaklı değerlendirme ve yetkili bir saha güvenlik süreci gerekir.

[Ham sonuç](../experiments/published/v2-final-v1/runs.jsonl) · [CSV](../experiments/published/v2-final-v1/results.csv) · [Kilit ve hash](../experiments/published/v2-final-v1/pretest_lock.json) · [Araştırma kayıtları](../experiments/published/v2-research/experiments.csv) · [Grafikler](assets/v2-genel-ve-guven-araliklari.svg)

## Teslim doğrulaması

- 191 Python testi, 95 alt test ve 26 frontend testi geçti. Bir isteğe bağlı macOS XQuartz testi atlandı. TypeScript, production build, `pip check` ve `git diff --check` başarılı. Starlette test istemcisi ve Vite parça boyutu uyarıları kaldı.
- macOS ARM64, Python 3.12.1, SUMO/TraCI 1.29.0, Node.js 22.22.0 ve CPU. Altı canlı kontrolcü gerçek Chrome’da REST ve WebSocket üzerinden çalıştı. 1440, 1280, 1024 ve 768 px ölçülerinde ekran, filtreler, boş ve hata durumları, indirme ve etkileşimli maliyet örneği denetlendi.
- Kaynak ve arşivlerin temiz bir proje kopyasında, yerel eğitim checkpoint’leri olmadan FastAPI ve altı denetleyici kullanılabildi. Windows ve Linux komutları hazırlandı. Çalıştırma doğrulaması macOS ARM64 ile sınırlıdır. [Çalıştırma](demo_guide.md)
- Standard V1 ZIP 130.919 bayt. Human-Centric V1 ZIP 139.455 bayt. Residual aday aynı Human-Centric ZIP’ini kullanır. 15 V1 paket ve S10 arşiv dosyasının başlangıç özetleri korundu. [Residual kartı](../models/trafficmind_v2/v2_residual/controller_card.json) · [Son hash denetimi](../experiments/published/v2-final-v1/verification.json)
- Yayın arşivinde V1 kartından miras gelen yerel Python çalıştırılabilir dosyası yolu çıkarıldı. Ham pretest ve son doğrulama belgeleri yerel kopyada saklandı. Model, protokol ve konfigürasyon hash değerleri ile bütün deney metrikleri aynı kaldı.

[V2 dashboard](assets/v2-dashboard.png) · [Filtreli karşılaştırma](assets/v2-filtered.png) · [Canlı kavşak](assets/v2-live.png) · [Hibrit karar izleme](assets/v2-strategy.png) · [Proje Hakkında](assets/v2-about.png)

## GitHub’a manuel teslim

`feature/rl` üzerinde S10–S11 ve V2 dosyaları bir çalışma ağacında bulunuyor. Kaynakları, testleri, belgeleri, görselleri, küçük kontrolcü kartlarını ve `experiments/published/` sonuçlarını ekleyin. Yaklaşık 1,3 GB yerel V2 model çalışma klasörü içinde ara checkpoint, replay ve eğitim izleri bulunur. `.local-tools/`, `.venv/`, `node_modules/`, geçici SUMO rotaları, cache ve yerel build çıktıları Git dışında kalır.

```bash
git status --short --branch
git add -- .gitignore README.md backend docs experiments frontend models/trafficmind_v2 reinforcement_learning simulation tests
git diff --cached --stat
git commit -m "Publish TrafficMind research experiments and V2 evaluation"
git push origin feature/rl
```
