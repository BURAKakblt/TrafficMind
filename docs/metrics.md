# TrafficMind metrikleri (B07)

Tüm koşu metrikleri tek bir yerde hesaplanır:
`simulation/metrics/collector.py` içindeki `MetricsCollector`. Kontrol
çalıştırıcısı (`simulation.controllers.runner.run_controlled`), karşılaştırma
araçları ve deney sistemi (`experiments`) bu raporu kullanır; B05/B06'daki
`RunMetrics` alanları da bu rapordan türetilir.

## Gösterim ve genel kurallar

- `dt`: simülasyon adım süresi (s). TraCI `getDeltaT()` saniye döndürür;
  collector `dt`'yi iki snapshot arasındaki süre farkından alır (varsayılan 1 s).
- `p_i`: araç `i`'nin yolcu sayısı. vType başına sabittir (otomobil 1, otobüs
  40, ambulans 2). Bu bir **simülasyon varsayımıdır**.
- **Bekleyen araç:** hızı 0,1 m/s'nin altında olan araç
  (`HALTING_SPEED_MPS`, SUMO'nun kendi eşiği).
- **Popülasyon (P):** koşu boyunca ağa giren her araç (rotasını tamamlayan
  ve sonunda hâlâ ağda olan). Ortalamaların payı ve paydası aynı popülasyonu
  kullanır.
- **`null` / boş hücre:** ölçülemeyen değerdir, asla 0 yerine kullanılmaz.
  Örnekler: popülasyon boşsa ortalamalar, planlanan talep bilinmiyorsa talep
  gecikmesi, bir araçta CO₂ değeri yoksa toplam CO₂.
- Değerler 3 ondalığa yuvarlanır.

## Bekleme

**Birikimli bekleme**, her adım sonunda araç bazında biriktirilir:

```text
w_i = Σ_adımlar dt · [v_i < 0,1 m/s]
```

SUMO'nun `getWaitingTime` değeri yalnızca *o anki* duruşun süresidir ve araç
hareket edince sıfırlanır. Her adımda bu değeri toplamak aynı beklemeyi
tekrar tekrar sayar, bu nedenle birikimli metriklerde kullanılmaz. Yalnızca
ayrı raporlanan `max_consecutive_waiting_s` (anlık, kesintisiz en uzun duruş)
metriğinde kullanılır.

| Metrik | Formül | Birim |
|---|---|---|
| `waiting.total_vehicle_waiting_s` | Σ_{i∈P} w_i | araç·s |
| `waiting.mean_vehicle_waiting_s` | Σ w_i / \|P\| | s/araç |
| `waiting.total_person_waiting_s` | Σ_{i∈P} p_i · w_i (= Σ_adımlar Σ_bekleyen p_i · dt) | kişi·s |
| `waiting.mean_person_waiting_s` | Σ p_i·w_i / Σ p_i (yolcu ağırlıklı) | s/kişi |
| `waiting.mean_vehicle_waiting_completed_s` | yalnızca rotasını tamamlayanlar | s/araç |
| `waiting.non_emergency_*` | aynı formüller, vClass `emergency` hariç | |
| `waiting.max_consecutive_waiting_s` | max SUMO `getWaitingTime` (giriş yollarında) | s |

Simülasyon sonunda ağda kalan araçların `w_i` değeri o ana kadar
biriken beklemedir (**sağdan sansürlü**). Bu araçlar popülasyona dahildir.
Kısa koşularda ortalama, tamamlanmış yolculukların gerçek ortalamasından
düşük kalabilir.

## Adalet

| Metrik | Formül |
|---|---|
| `fairness.max_vehicle_waiting_s` | max w_i |
| `fairness.p95_vehicle_waiting_s` | w_i'lerin 95. yüzdeliği (doğrusal enterpolasyon, NumPy varsayılanı) |
| `fairness.vehicles_over_threshold` | \|{i : w_i > eşik}\| |
| `fairness.share_over_threshold` | yukarıdaki sayı / \|P\| |
| `fairness.mean_vehicle_waiting_by_approach` | geliş yönüne göre ortalama w_i |

Varsayılan eşik **90 s**'dir ve `--waiting-threshold` ile değiştirilebilir.
Bu değer bir simülasyon varsayımıdır, ölçülmüş bir tolerans değildir.

## Yönlere göre metrikler (`approaches.<yön>`)

Aracın **geliş yönü**, ilk görüldüğü giriş yoludur. Bekleme metrikleri bu
yönden gelen araçlar üzerinden hesaplanır (aracın beklemesi kavşağı geçtikten
sonra da kendi yönüne yazılır). Kuyruk metrikleri ise o giriş yolundaki
anlık durumdan gelir:

- `mean_queue_vehicles = Σ q_t·dt / Σ dt`, burada q_t giriş yolunda bekleyen araç sayısıdır.
- `max_queue_vehicles`.
- `mean_queue_length_m` / `max_queue_length_m`: durma çizgisinden en uzaktaki
  bekleyen aracın arkasına olan mesafe; çok şeritli yolda şeritlerin
  maksimumu.

## Kuyruk

- `queue.mean_queue_vehicles`: Tüm giriş yollarındaki bekleyen araç
  toplamının zaman ortalaması.
- `queue.max_queue_vehicles`: Aynı toplamın en büyük değeri.
- `queue.max_queue_length_m`: Yönlerin en büyük kuyruk uzunluğu.

## Geçiş ve tamamlanma

| Metrik | Tanım |
|---|---|
| `throughput.crossed_vehicles` / `_passengers` | Giriş yolunda görülüp sonra bir çıkış yoluna ulaşan araçlar ve yolcuları; her araç bir kez sayılır (`ThroughputTracker`). Yönlere göre ayrımı da vardır. |
| `throughput.completed_vehicles` / `_passengers` | Ağdan ayrılan araçlar (ışınlanma kapalı olduğundan rotayı tamamlayanlar) ve yolcuları. SUMO'nun `arrived` sayısıyla eşleşir. |
| `throughput.active_*_at_end` | Simülasyon sonunda ağda kalan araçlar ve yolcuları. |

## Talep ve giriş gecikmesi

Planlanan talep, senaryonun üretilmiş rota dosyasındaki araçlardır.

| Metrik | Tanım |
|---|---|
| `demand.planned_vehicles` / `_passengers` | Planlanan araçlar ve yolcuları. |
| `demand.departed_vehicles` | Ağa giren araçlar (= \|P\|). |
| `demand.due_vehicles` | departed + sonda giriş bekleyen araçlar. |
| `demand.not_departed_vehicles` | planned − departed. |
| `demand.blocked_at_end_vehicles` | Kalkış zamanı gelmiş ama giriş yolu dolu olduğu için giremeyen araçlar (SUMO `getPendingVehicles`). |
| `demand.not_yet_due_vehicles` | not_departed − blocked: kalkış zamanı simüle edilmeyen son adıma düşen araçlar. |
| `demand.insertion_delay_vehicle_s` | Σ_{giren} d_i + Σ_{sonda bekleyen} (T_son − kalkış_planı). d_i, SUMO `getDepartDelay` (gerçek − planlanan kalkış). |
| `demand.insertion_delay_person_s` | Aynı toplam, p_i ile ağırlıklı. |
| `demand.mean_insertion_delay_s` | insertion_delay_vehicle_s / due_vehicles |
| `demand.blocked_vehicle_seconds` | Σ_adımlar (giriş bekleyen araç sayısı · dt). Adım çözünürlüğündedir ve planlanan talep gerektirmez. |
| `demand.mean_demand_delay_vehicle_s` | (giriş gecikmesi + yol beklemesi) / due_vehicles |
| `demand.mean_demand_delay_person_s` | (giriş gecikmesi_kişi + toplam insan beklemesi) / due yolcuları |

Giriş gecikmesi yoldaki beklemeden ayrı raporlanır. Talep bazlı gecikme
ikisini birleştirir. Bu sayede giriş yolu dolduğu için araçları ağa hiç
almayan bir algoritma, düşük yol beklemesiyle avantajlı görünmez. Adım
süresi 1 s olduğundan d_i, zamanında giren araçlarda da 0–1 s arası bir
ayrıklaştırma payı içerir. Planlanan talep verilmezse (ör. B02'nin
akış tanımlı temel senaryosu) ve sonda giriş bekleyen araç varsa bu
metrikler `null` olur.

## Ambulans (`emergency`)

Ambulans kayıtları B06'daki `EmergencyPriority` izleyicisinden gelir. Öncelik
kapalıyken de ambulanslar izlenir.

- `total_ambulance_waiting_s` / `max_ambulance_waiting_s`: Ambulansın
  birikimli beklemesi (yukarıdaki formül).
- `mean_ambulance_crossing_s`: Ambulansın ilk görülmesinden kavşağı geçip
  çıkış yolunda 10 m ilerlemesine kadar geçen sürenin ortalaması.
- `total_priority_active_s`: Öncelik talebinden bırakılmasına kadar geçen
  sürelerin toplamı.

Ambulans yoksa sayılar 0, süreler `null` olur.

## Emisyon

`emissions.co2_g = Σ_adımlar Σ_araçlar CO2_i [mg/s] · dt / 1000`

SUMO her aracın son adımdaki emisyonunu mg/s olarak verir; `dt` ile çarpılıp
1000'e bölünerek grama çevrilir. Değer, her vType için SUMO'nun varsayılan
emisyon sınıfıyla yapılan bir **tahmindir**. TrafficMind vType'larında
emisyon sınıfı tanımlanmadığından otobüsler ve ambulanslar için kalibre
edilmemiştir.

## Koşu bilgisi

- `run.simulated_s`, `run.steps`, `run.step_length_s`: Simüle edilen süre,
  adım sayısı ve adım süresi.
- `run.wall_clock_s`: SUMO başlatma dahil gerçek çalışma süresi. Makineye
  bağlıdır, karşılaştırmada kullanılmamalıdır.

## İstatistikler (`experiments/statistics.py`)

- Yalnızca başarılı koşular kullanılır. Ortalama ve örneklem standart sapması
  (n−1) verilir; tek koşuda standart sapma `null` olur. Minimum, maksimum ve
  koşu sayısı da raporlanır.
- **Eşleştirilmiş karşılaştırma:** Her controller, referans (varsayılan
  `fixed_time`) ile aynı senaryo, seed, süre ve öncelik ayarında eşleştirilir.
  Eşleşme ancak iki koşu aynı talep fingerprint'ini ve aynı rota dosyası
  SHA-256'sını paylaşıyorsa kabul edilir.
- `change_pct = (x − ref) / |ref| · 100` (ref = 0 ise `null`).
  `improvement_pct`, düşük-iyi metriklerde −change, yüksek-iyi metriklerde
  +change'dir. Yani **pozitif değer her zaman daha iyi** demektir.
- Seed bazında iyileşme ve iyi/kötü/eşit sayıları verilir. Az sayıda seed
  genel başarı kanıtı değildir.

## B02 çalıştırıcısı

`python -m simulation.run_simulation` controller olmadan çalıştırıldığında
B02'nin doğrudan TraCI döngüsünü kullanır ve yalnızca
`total_waiting_person_seconds` hesaplar. Formül aynıdır
(Σ p_i·dt, v_i < 0,1 m/s, `dt` = `getDeltaT()` saniye) ve aynı eşik sabitini
kullanır. Tam rapor için `--controller` ile çalıştırın veya deney sistemini
kullanın.
