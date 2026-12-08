# TrafficMind frontend (B10)

React + TypeScript + Vite + Recharts + düz CSS. Türkçe arayüz, koyu temalı
kontrol merkezi. Bütün veriler B09 backend'inden gelir. Frontend sahte
simülasyon, grafik ya da deney sonucu üretmez.

```bash
cd frontend
npm install            # package-lock.json'a göre
npm run dev            # http://127.0.0.1:5173 (geliştirme)
npm run build          # tsc -b + vite build -> frontend/dist/
npm run preview        # build çıktısını 5173'te sunar
npm run typecheck      # yalnızca TypeScript kontrolü
```

Backend aynı anda çalışmalıdır (proje kökünde):

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

> `/ws/simulation` için Uvicorn'un bir WebSocket kütüphanesine ihtiyacı vardır.
> `websockets` bu yüzden `requirements.txt`'e eklendi. Bu kütüphane olmadan
> endpoint 404 döner. B09 testleri TestClient kullandığı için bu eksik
> testlerde görünmez.

## Mimari

```text
frontend/src/
  main.tsx, App.tsx        giriş; sekme yönlendirme (#/canli, #/deneyler, #/hakkinda)
  types/api.ts             backend şemalarının birebir TypeScript karşılıkları
  services/
    config.ts              VITE_API_BASE_URL / VITE_WS_URL
    api.ts                 merkezi REST istemcisi (tek `request` fonksiyonu)
    errors.ts              ApiError + Türkçe hata mesajları
    simulationSocket.ts    WebSocket bağlantısı, yeniden bağlanma, ping, sıra kontrolü
  hooks/
    useLiveSimulation.ts   canlı durum (reducer): status, kareler, seriler, B07 raporu
    useSimulationSocket.ts socket'in bileşen ömrüne bağlanması
    useInterpolatedVehicles.ts  iki gerçek kare arasında görsel yumuşatma
    useSimulationForm.ts   başlatma formu, doğrulama, senaryo varsayılanları
    useCatalog.ts, useApiResource.ts, useBackendHealth.ts, useHashRoute.ts
  components/
    common/                Card, Stat, Badge, Segmented, ChartFrame, boş/hata durumları, grafik teması
    layout/Header.tsx      marka, sekmeler, API ve canlı akış durumu
    live/                  kavşak (intersection/), kontrol paneli (controls/), metrikler, sinyal, ambulans, grafikler
    experiments/           filtreler, grup özeti, algoritma/eşleştirilmiş/öncelik karşılaştırması, koşu tabloları
  pages/                   LivePage, ExperimentsPage, AboutPage
  utils/                   biçimlendirme, etiketler, geometri, sinyal karakterleri, sınırlı seri, deney yardımcıları
  styles/                  theme.css (renk değişkenleri), layout.css, components.css, live.css
```

Router veya durum yönetimi kütüphanesi yoktur. Sekme geçişi hash ile yapılır.
Canlı durum tek bir `useReducer` içinde tutulur. WebSocket bağlantısı `App`
düzeyinde açılır, bu yüzden sekme değiştirilse de mesaj kaçırılmaz.

## API bağlantısı

- **Adres:** `VITE_API_BASE_URL` (varsayılan `http://127.0.0.1:8000`).
  `VITE_WS_URL` verilmezse bu adresten `ws://…/ws/simulation` türetilir.
  Örnek: `frontend/.env.example`.
- **CORS:** Backend varsayılan olarak `http://localhost:5173` ve
  `http://127.0.0.1:5173` adreslerine izin verir. Bu yüzden Vite portu 5173'e
  sabitlenmiştir (`strictPort`).
- **Hatalar:** Tüm hatalar `services/api.ts` içindeki tek `request`
  fonksiyonundan geçer. Backend'in `{"error": {code, message, details}}`
  gövdesi `ApiError`'a çevrilir ve kullanıcıya Türkçe gösterilir:

  | Kod | Mesaj |
  |---|---|
  | `conflict` | Bu işlem simülasyonun mevcut durumunda yapılamaz. |
  | `controller_unavailable` | Algoritma henüz kullanılamıyor; başka algoritmaya otomatik geçilmez. |
  | `invalid_request` | Geçersiz istek; alan adları Türkçeleştirilir. |
  | `simulation_error` | SUMO başlatılamadı veya yanıt vermedi. |
  | Ağ hatası | Backend'e ulaşılamıyor; denenen adres yazılır. |

  Backend'in özgün mesajı "Sunucu yanıtı" satırında ayrıca gösterilir.
- **İstek iptali:** Her okuma isteği `AbortController` ile iptal edilir.
  Filtre değişince veya bileşen kapanınca geç gelen cevap yeni veriyi ezemez.
- **Metrik sorgulama:** WebSocket `frame` mesajlarında ortalamalar, P95, CO₂
  ve ambulans toplamları yoktur. Bu değerler B07 raporundan
  (`GET /api/simulation/metrics`) alınır. Rapor, koşu çalışırken 2 saniyede
  bir, duraklatılınca ve durdurulunca bir kez çekilir. Koşu bitince
  `completed` mesajındaki son rapor kullanılır.

## WebSocket yönetimi

`SimulationSocket` (`services/simulationSocket.ts`):

- **Yeniden bağlanma:** Bağlantı koparsa 1, 2, 4, 8 ve 10 saniye aralıklarla
  yeniden bağlanır. Başlıkta durum gösterilir ("Yeniden bağlanıyor (deneme
  n)" ve "Şimdi bağlan" düğmesi).
- **Durumu yeniden kurma:** Her bağlantı `hello` ile başlar ve güncel durumu
  ile son kareyi verir.
- **Ping:** Boştaki bağlantıların kapanmaması için 20 saniyede bir
  `{"type": "ping"}` gönderilir.
- **Mesaj kontrolü:** `schema_version` "1" olmayan mesajlar yok sayılır.
  `sequence` değeri son görülen mesajdan büyük olmayanlar düşürülür (her
  bağlantıda `hello` yeni başlangıç noktasıdır).
- **Kapanış:** `close()` zamanlayıcıları temizler ve yeniden bağlanmayı
  kapatır. Bileşen kapanırken çağrılır. StrictMode'daki çift mount güvenlidir.

**Eski koşu verisinin ayıklanması** (`useLiveSimulation`):

- **Koşu kimliği:** `status.started_at` kullanılır. Farklı `started_at`
  yeni koşu, `null` (idle) sıfırlama demektir. İkisinde de kareler, grafik
  serileri ve rapor temizlenir.
- **Geriye giden zaman:** Kare zamanı geriye giderse yeni koşu kabul edilir.
  Bu, `status` mesajı yavaş istemci kuyruğundan düşmüş olsa bile çalışır.
- **Rapor kontrolü:** Rapor cevapları, istendikleri koşunun kimliğiyle
  etiketlenir. Koşu değişmişse cevap atılır.
- **Idle durumu:** Idle iken gelen kareler kabul edilmez.
- **Saat:** Kontrol panelindeki saat ve ilerleme kare zamanından güncellenir.

**Bağlantı yokken** komut düğmeleri kapatılır. Açık bir WebSocket, sağlık
yoklamaları arasında backend'in ayakta olduğunun kanıtı sayılır. Canlı akış
yeniden bağlanınca sağlık kontrolü hemen tekrarlanır.

## Kavşak koordinat dönüşümü

Kaynak `GET /api/network`'tür (sürüm kontrollü `basic_intersection.net.xml`).
Çizim `utils/geometry.ts` ile yapılır:

```text
SUMO:  metre, x doğu, y kuzey (yukarı)
SVG:   ekranX = x − min_x,   ekranY = max_y − y      (1 SVG birimi = 1 m)
```

- **Ölçekleme:** `viewBox` ile yapılır. "Kavşak" ±60 m, "Yaklaşımlar"
  ±130 m, "Tüm ağ" 400 × 400 m gösterir.
- **Şeritler:** Her şerit gerçek `shape` çoklu çizgisi boyunca gerçek
  `width_m` genişliğinde çizilir. Şeritler 0,16 m dar çizildiği için alttaki
  açık renkli katman şerit çizgisi olarak görünür.
- **Kavşak ögeleri:** Kavşak çokgeni `junctions[].shape`, dönüş yolları
  `internal_lanes`, durma çizgileri ise giriş şeritlerinin sonundan, yöne dik
  olarak çizilir.
- **Işıklar:** Her `traffic_lights[].signals[]` bağlantısı için durma
  çizgisinin 1,8 m gerisine bir ışık konur. Aynı şeridi paylaşan bağlantılar
  yan yana dizilir. Renk, canlı `signal.state[link_index]` karakteridir:
  `G`/`g` yeşil, `y` sarı, `r` kırmızı.
- **Araçlar:** SUMO `VAR_POSITION` ön tampondur. Araç, önü orijinde ve
  yukarıyı (−y) gösterecek şekilde çizilir, ardından
  `rotate(heading_deg)` uygulanır. SUMO açısı 0° kuzey ve saat yönündedir;
  ekranda da kuzey yukarı ve saat yönü aynı olduğundan ek dönüşüm gerekmez.
  - **Boyutlar:** Uzunluklar vType'lardan alınır (otomobil 4,5 m, otobüs
    12 m, ambulans 5,5 m). Genişlikler SUMO vClass varsayılanlarıdır.
  - **Renkler:** Otomobil mavi, otobüs amber. Ambulans beyaz gövdeli, kırmızı
    haçlıdır ve etrafında kesikli bir halka vardır. Öncelik aktifken halka
    turkuaz olur. Duran araçların (< 0,1 m/s) beyaz kenarı vardır.
- **Yumuşatma** (`useInterpolatedVehicles`): Araç, önceki gerçek kareden
  güncel kareye, iki karenin geliş aralığı boyunca doğrusal taşınır (bir kare
  gecikme). Güncel karenin ötesine tahmin yapılmaz. 25 m'den büyük sıçramalar
  yumuşatılmaz. Simülasyon `running` değilse animasyon döngüsü durur ve
  araçlar son gerçek konumlarında kalır.

## Ekranlar ve bileşenler

**Canlı Simülasyon**

- `IntersectionView`: Kavşak görünümü (`NetworkLayer`, `SignalLayer`,
  `VehicleLayer`).
- `ControlPanel`:
  - **Senaryo:** Seçilince seed, süre, yoğunluk ve yolcu varsayılanları
    `GET /api/scenarios/{id}`'den doldurulur.
  - **Diğer ayarlar:** Oynatma hızı, algoritma kartları, seed, süre,
    yoğunluk, yolcu sayıları ve ambulans önceliği.
  - **Komutlar:** Başlat, Duraklat, Devam et, Durdur, Sıfırla ve "Aynı
    ayarlarla yeniden başlat".
  - **Kilitler:** Düğmeler duruma göre etkinleşir. Koşu sırasında yalnızca
    oynatma hızı (PATCH) değiştirilebilir; diğer alanlar kilitlenir ve
    çalışan koşunun gerçek ayarlarını (`status.config`) gösterir.
- `SignalStatus`: Faz türü ve ekseni, geçen süre, yön ve dönüş bazında ışık
  rengi.
- `AmbulanceStatus`: Ağdaki ambulanslar (aşama, yön, durma çizgisine mesafe,
  hız, anlık duruş, öncelik) ve B07 ambulans toplamları.
- `LiveMetrics` üç grup gösterir:
  - **Anlık:** O saniyedeki değerler.
  - **Birikimli:** Koşu başından beri olan değerler.
  - **B07 raporu:** Ortalama araç ve insan beklemesi, ortalama kuyruk, P95,
    ambulans beklemesi ve tahmini CO₂.

  `null` değerler "—" olarak gösterilir, asla 0 olarak gösterilmez.
- `LiveCharts`:
  - **Zaman serileri:** Birikimli bekleme (araç·s, kişi·s), ortalama bekleme
    (rapordan), anlık bekleyen araç ve insan, kavşaktan geçen araç ve yolcu,
    ambulans sayısı ve öncelik durumu.
  - **Yön bazlı:** Araç ve yolcu sayıları ile kuyruk.
  - **Bellek sınırı:** Her seri simüle edilen saniye başına en fazla bir
    nokta ve toplam en fazla 600 nokta tutar (`utils/series.ts`). Dolunca
    eski yarı seyreltilir, böylece uzun koşularda bellek sınırlı kalır.

**Deney Sonuçları**

- **Filtreler:** Grup, senaryo, algoritma ve öncelik filtreleri backend'e
  sorgu parametresi olarak gider. Referans algoritma seçilebilir (varsayılan
  `fixed_time`).
- `GroupOverview`: Koşu sayıları, seed'ler ve talep tutarlılığı.
- `AlgorithmComparison`: Ortalama ± standart sapma (n−1), hata çubuklu
  bekleme grafiği; P95, maksimum, kuyruk, geçiş ve CO₂.
- `PairedComparison`: Referansa göre seed eşleştirmeli iyileşme yüzdesi,
  seed başına değerler ve daha iyi / kötü / eşit sayıları. Yüzdenin anlamı
  ekranda açıklanır: pozitif = referanstan daha iyi.
- `PriorityComparison`: Aynı algoritma ve aynı seed'lerde öncelik
  kapalı/açık ortalamaları başarılı koşu kayıtlarından hesaplanır. Bu
  tabloda değişim işareti çevrilmez.
- `RunsTable` ve `FailedRuns`: Başarısız koşular ayrı listelenir ve
  istatistiklere girmez.
- **Boş durum:** Sonuç klasörü boşsa açıklama ve mevcut deney çalıştırma
  komutu gösterilir.

**Proje Hakkında**

Amaç, insan merkezli yaklaşım, teknolojiler, dört algoritma, varsayımlar ve
sınırlamalar anlatılır. Algoritmaların kullanılabilirliği
`GET /api/controllers`'tan canlı okunur.

## DQN modellerinin etkinleşmesi

Frontend'de DQN durumu sabit yazılmamıştır:

- **Kaynak:** Algoritma kartları, About sayfası ve başlatma doğrulaması
  yalnızca `GET /api/controllers` cevabındaki `available` ve
  `unavailable_reason` alanlarını kullanır.
- **Etkinleştirme:** Sude DQN controller'ını ve modelini kaydettiğinde
  (`docs/ai_integration.md`) backend
  `TRAFFICMIND_CONTROLLER_MODULES=reinforcement_learning.agents.registration`
  ile başlatılır.
- **Sonuç:** `available: true` döndüğü anda kart seçilebilir olur ve
  "Başlat" çalışır. Frontend'de değişiklik gerekmez; sayfanın yenilenmesi
  yeterlidir.
- **Ek controller'lar:** Kayıtta olup bu dört algoritmadan farklı olanlar da
  listede ve About sayfasında görünür.
- **Ret durumu:** Backend kullanılamayan bir controller'ı yine de reddederse
  (409 `controller_unavailable`) kullanıcıya Türkçe mesaj gösterilir ve
  başka algoritmaya geçilmez.

## Bilinen sınırlamalar

- **Kare hızı:** Backend saniyede en fazla 10 kare gönderir. Hız 10×'in
  üzerindeyken aradaki adımlar kavşakta ve zaman serilerinde görünmez ama
  B07 metriklerine dahildir. Hız değişimi, anlık seri çözünürlüğünü de
  değiştirir.
- **Rapor sıklığı:** Ortalamalar ve CO₂ 2 saniyede bir güncellenir; kareler
  kadar sık değildir.
- **Sayfa yenileme:** Grafikler yalnızca bağlantı açıkken gelen mesajlardan
  oluşur. Sayfa koşu ortasında yenilenirse seriler o andan başlar (backend
  geçmiş kare tutmaz).
- **Kopma sonrası:** Bağlantı kopukken gelen kareler kaybolur.
  Yeniden bağlanınca `hello` güncel durumu kurar; grafikte boşluk kalabilir.
- **Araç boyutları:** Kare verisinde araç boyutu yoktur. Uzunluklar
  vType'lardan sabit alınır; vType değişirse `VehicleLayer.tsx` güncellenmelidir.
- **Bundle boyutu:** Recharts nedeniyle tek JS paketi yaklaşık 775 kB'tır
  (gzip ~225 kB). Vite 500 kB uyarısı verir; yerel kullanım için kod
  bölünmesi yapılmamıştır.
- **Ekran boyutu:** Masaüstü odaklıdır. Dar ekranlarda tek sütuna geçer;
  telefon kullanımı hedeflenmemiştir.
- **Test kapsamı:** Otomatik frontend testi yoktur (kapsamlı testler B11'de
  yapılacaktır).
