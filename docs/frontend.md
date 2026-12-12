# TrafficMind frontend (B10)

React + TypeScript + Vite + Recharts + düz CSS. Türkçe arayüz, açık temalı
kontrol merkezi. Bütün veriler B09 backend'inden gelir. Frontend sahte
simülasyon, grafik ya da deney sonucu üretmez.

```bash
cd frontend
npm install            # package-lock.json'a göre
npm run dev            # http://127.0.0.1:5173 (geliştirme)
npm run build          # tsc -b + vite build -> frontend/dist/
npm run preview        # build çıktısını 5173'te sunar
npm run typecheck      # yalnızca TypeScript kontrolü
npm test               # birim testleri (node --test, ek bağımlılık yok)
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
    useSimulationForm.ts   başlatma formu durumu ve senaryo varsayılanları
                           (saf doğrulama ve istek üretimi: utils/startRequest.ts)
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

- **Kamera:** Varsayılan "Kavşak" görünümü merkez çevresinde dikey ±38 m,
  "Yaklaşımlar" ±65 m gösterir. "Tüm ağ" ağ sınırlarının tamamını sığdırır.
  Artı ve eksi düğmeleri kamerayı yakınlaştırır ve uzaklaştırır. Harita
  fareyle sürüklenebilir ve sıfırlama varsayılan merkeze döner.
  `ResizeObserver`, `viewBox` oranını görünüm alanına uyarlar.
- **Ekran sabit boyutlar:** `mpp` (metre / CSS piksel) hesaplanır. Etiketler,
  ölçek çubuğu, pusula, sinyal başları ve ambulans halkası bu değerle
  ölçeklenir, böylece her yakınlaştırmada okunur kalır. Araç gövdeleri
  ölçeklenmez, her zaman gerçek boyuttadır; bu yüzden kuyruktaki araçlar
  çakışmış görünmez.
- **Dönüş okları:** Giriş şeritlerinde durma çizgisinin 9 m gerisine çizilir.
  Hangi şeritten hangi dönüşe gidildiği gerçek sinyal bağlantılarından
  (`SignalHead.turn`) okunur. Oklar çok küçüleceği için "Tüm ağ"
  görünümünde gizlenir.
- **Tam ekran:** Kavşak kartı Fullscreen API ile tam ekran yapılabilir. Aynı
  bileşen bağlı kaldığı için canlı akış kesilmez. Tarayıcı yerel tam ekrana
  izin vermezse görünüm pencereyi dolduran sunum modunda açılır. Esc veya
  tam ekrandan çık düğmesiyle geri dönülür.
- **Şeritler:** Her şerit gerçek `shape` çoklu çizgisi boyunca gerçek
  `width_m` genişliğinde çizilir. Şeritler 0,16 m dar çizildiği için alttaki
  açık renkli katman şerit çizgisi olarak görünür.
- **Kavşak ögeleri:** Kavşak çokgeni `junctions[].shape`, dönüş yolları
  `internal_lanes`, durma çizgileri ise giriş şeritlerinin sonundan, yöne dik
  olarak çizilir.
- **Şematik çevre:** Ağaçlar, yeşil parseller ve bina çatıları dekoratif SVG
  ögeleridir. Yol bağlantıları ve şerit konumları gerçek ağ geometrisinden
  gelir. Araçlar metre ölçeğinde çizilir. Otobüsün üzerindeki sayı, yakın
  görünümde WebSocket karesindeki yolcu sayısını gösterir.
- **Işıklar:** Her `traffic_lights[].signals[]` bağlantısı için durma
  çizgisinin hemen önüne, kavşak ağzına bir ışık konur. Böylece kuyruktaki
  araçlar ışıkları örtmez.
  - **Yerleşim:** Aynı şeridi paylaşan bağlantılar şerit genişliği içinde,
    sağ dönüş sağda olacak şekilde yan yana dizilir.
  - **Boyut:** Yarıçap yaklaşık 5 ekran pikselidir ve şerit diliminden
    taşmayacak şekilde sınırlandırılır.
  - **Renk:** Canlı `signal.state[link_index]` karakterinden gelir: `G`/`g`
    yeşil, `y` sarı, `r` kırmızı.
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

## Tasarım sistemi

- **Renkler:** `styles/theme.css` içindeki CSS değişkenleri tek kaynaktır.

  | Kullanım | Renk |
  |---|---|
  | Zemin | #0B1120 |
  | Panel | #111C2D |
  | Metrik kartı | #172338 |
  | Kenarlık | #263449 |
  | Ana metin | #F1F5F9 |
  | İkincil metin | #94A3B8 |
  | Ana vurgu ve araç verileri | #3B82F6 |
  | İnsan odaklı metrikler | #2DD4BF |
  | Başarı ve yeşil ışık | #22C55E |
  | Uyarı ve sarı ışık | #FBBF24 |
  | Hata ve kırmızı ışık | #EF4444 |

  Grafikler aynı renkleri `components/common/chartTheme.ts` üzerinden
  kullanır.
- **Biçim:** Kart köşe yuvarlaklığı 12 px, iç boşluk 16 px, ince kenarlık.
  Gradient, parlama veya dekoratif animasyon yoktur.
- **Yazı tipi ve ikonlar:** Sistem sans-serif yığını kullanılır (Türkçe
  karakterler sorunsuz). İkonlar kütüphanesiz satır içi SVG'dir
  (`components/common/Icon.tsx`).
- **Yerleşim:**
  - **Masaüstü:** Üst çubuk yapışkandır (marka · sekmeler · bağlantı
    durumu). Canlı sayfa yukarıdan aşağıya şöyle sıralanır: 6 KPI kartı,
    %70 kavşak / %30 kontrol paneli, trafik ışığı ve ambulans kartları,
    grafikler ve ayrıntılı metrikler. 1440×900'de KPI'lar, kavşak ve
    kontroller ilk ekrana sığar.
  - **Daha küçük ekranlar:** 1100 px altında bileşenler alt alta dizilir,
    820 px altında tek sütuna geçilir. Hiçbir genişlikte yatay taşma yoktur.
- **Ortak bileşenler:** `Kpi`, `Collapsible` (kapalıyken içerik bağlı
  kalır, değerler kaybolmaz), `Modal` (Esc ile kapanır, odak geri döner),
  `ChartCard` (aynı canlı grafiği büyük pencerede açar), `CopyButton`.

## Ekranlar ve bileşenler

**Canlı Simülasyon**

- `IntersectionView`: Kavşak görünümü (`NetworkLayer`, `SignalLayer`,
  `VehicleLayer`).
- `KpiStrip`: Altı temel metrik kartı. İnsan odaklı metrikler turkuaz,
  kapsam (anlık/birikimli) her kartta yazılı.
- `ControlPanel`: Sırasıyla durum, süre ve ilerleme, ikonlu komutlar,
  senaryo, kompakt algoritma kartları, oynatma hızı, ambulans önceliği ve
  "Gelişmiş ayarlar" gelir.
  - **Algoritma kartları:** Pasif olanlarda kilit ikonu ve kısa açıklama
    gösterilir.
  - **Gelişmiş ayarlar:** Seed, süre, yoğunluk ve yolcu sayılarını içerir.
    Seçili algoritmanın backend'den gelen parametreleri de burada
    düzenlenebilir; yalnızca varsayılandan farklı olanlar
    `controller_params` olarak gönderilir.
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
- `LiveCharts`: Önce ortalama bekleme ve kavşak geçişleri gelir.
  Farklı birimler ayrı eksenlerde gösterilir ve her grafik büyütülebilir.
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
- `ComparisonCharts`: İnsan beklemesi (öne çıkarılmış), araç beklemesi,
  P95/maksimum, geçişler ve kuyruk için ortalama ± standart sapma hata
  çubuklu grafikler.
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

## DQN ve karar paneli

Dört algoritma seçimi ve beş senaryo canlı katalogdan gelir. Backend
`available` ve `unavailable_reason` alanları seçimi yönetir. Kurulu paketlerde
DQN seçilince ambulans önceliği açık başlar. Kullanıcı koşu başlamadan ayarı
değiştirebilir. Model bilgisi kartı, ajan seed’i ve seçilen checkpoint ile
eğitim bütçesini ayrı gösterir.

Model karar paneli son gerçek WebSocket olayını gösterir. Önerilen aksiyon,
öncelik ve adalet sonrası sinyale iletilen aksiyon, güvenlik katmanının
durumu ve gerçek sinyal fazı ayrı alanlardır. Kavşak gerçek SUMO kareleriyle
çizilir. Kişi beklemesi öncelikli KPI, giriş gecikmesi ve P95 üst şerittedir.
Diğer ölçümler ayrıntılı KPI grubunda yer alır. Boş ölçüm “—” olarak görünür.

Deney ekranındaki toplu grafikler ve tablolar eşit seed, talep, rota, süre
ve öncelik kümelerini birlikte gösterir. Yüzde farklarını backend eşleşmiş
koşulardan hesaplar. Tüm koşular kayıt tablosunda erişilebilir.
[Canlı demo](demo_guide.md)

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
- **Test kapsamı:** `npm test` saf yardımcıları test eder: biçimlendirme,
  seri sınırı, koordinat dönüşümü, deney matematiği ve başlatma isteği
  (`frontend/tests/`). React bileşenleri otomatik testle değil, gerçek
  backend'e karşı tarayıcıda doğrulanmıştır ([testing.md](testing.md)).
