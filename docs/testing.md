# Testler

Bütün komutlar proje kökünde ve sanal ortam etkinken çalıştırılır.

```bash
python -m pytest -q                       # backend + simülasyon: 92 passed, 1 skipped (~1 dk)
cd frontend && npm test                   # frontend birim testleri: 23 test (<1 s)
cd frontend && npm run build              # TypeScript kontrolü + üretim derlemesi
```

Atlanan tek test, macOS'ta XQuartz gerektiren isteğe bağlı SUMO GUI
kontrolüdür.

## Backend ve simülasyon (`tests/`, pytest)

| Dosya | Kapsam |
|---|---|
| `test_environment.py` | Bağımlılıklar, SUMO kurulumu, paket yapısı |
| `test_b02_simulation.py` | Ağ, rota ve senaryo XML'leri; temel simülasyon |
| `test_b03_traci.py` | TraCI adaptörü, güvenli sinyal kontrolü, çakışma kuralları |
| `test_b04_scenarios.py` | Senaryolar, seed ile tekrarlanabilir talep, ağın kaynaklarından üretilebilirliği |
| `test_b05_controllers.py` | Fixed-Time ve Density-Based |
| `test_b06_emergency.py` | Ambulans önceliği ve güvenli geçiş |
| `test_b07_metrics.py` | Metrik formülleri, deney kayıtları, eşleştirilmiş istatistik |
| `test_b08_environment.py` | RL ortamı, gözlem şeması, aksiyonlar, `RewardSignals`, model kartı |
| `test_b09_backend.py` | REST API, simülasyon yaşam döngüsü, WebSocket mesajları, deney API'si |
| `test_b11_delivery.py` | Teslim kontrolleri (aşağıda) |

`test_b11_delivery.py`, önceki aşama testlerinin kapsamadığı yolları
doğrular:

- **Gerçek sunucuda WebSocket:** Gerçek Uvicorn sunucusu üzerinden
  `/ws/simulation` bağlantısı kurulur. `websockets` paketi eksik olursa bu
  test başarısız olur. TestClient bu eksiği göstermiyordu.
- **SUMO dosya adları:** Windows'ta `.exe` ve sanal ortam düzeniyle SUMO
  bulunabiliyor.
- **Parametre doğrulaması:** Web formundan gelen algoritma parametreleri
  doğrulanıyor. Geçersizler 422 ile reddediliyor, geçerliler çalışan
  controller'a ulaşıyor.
- **Öğrenen controller kaydı:** `tests/b11_stub_controller.py` (betikli
  politika, model değil) ile kaydedilen `standard_dqn`:
  - API'de kullanılabilir görünüyor ve tam bir koşu çalıştırıyor,
  - deney sisteminin alt süreçlerinde yükleniyor ve Fixed-Time ile
    eşleştiriliyor,
  - model dosyası yoksa tek tip 409 hata gövdesi dönüyor.

## Frontend (`frontend/tests/`, `node --test`)

Ek bağımlılık gerekmez; Node 22 TypeScript dosyalarını doğrudan çalıştırır.
Testler yalnızca saf yardımcıları kapsar (React bileşenleri tarayıcıda
doğrulanmıştır, aşağıya bakın).

| Dosya | Kapsam |
|---|---|
| `format.test.ts` | `null` değerlerin "—" gösterilmesi (asla 0 değil), Türkçe sayı ve yüzde biçimi, ortalama ± std |
| `series.test.ts` | Grafik serilerinin bellek sınırı (≤ 600 nokta) ve zaman sırası |
| `geometry.test.ts` | SUMO → SVG koordinat dönüşümü, yön açısı interpolasyonu |
| `experiments.test.ts` | Yüzde değişim formülü (backend'deki `change_pct` ile aynı), eksik değerleri atlayan ortalamalar, karşılaştırılan algoritmalar, benzersiz grafik etiketleri, kopyalanan komut |
| `startRequest.test.ts` | Başlatma isteği: şema sınırları, yalnızca değişen algoritma parametrelerinin gönderilmesi, liste parametrelerinin biçimi, çalışan koşunun ayarlarının forma yansıtılması |
| `labels.test.ts` | Aşama ifadelerinin temizlenmesi, SUMO ışık karakterleri, faz ekseni, kullanılabilirlik metinleri |

## Tarayıcıda doğrulanan akışlar

Bu kontroller headless Chrome ile gerçek backend'e karşı elle yapılmıştır;
otomatik test olarak depoda yoktur.

- **Canlı akış:** Bağlantı kurulur. Backend durdurulunca "yeniden
  bağlanıyor" gösterilir, backend geri gelince otomatik bağlanılır.
- **Simülasyon kontrolleri:** Başlat, Duraklat, Devam Et, Durdur, Sıfırla ve
  Yeniden butonları duruma göre etkinleşir. Duraklatınca ve durdurunca
  araçlar donar; sıfırlama grafikleri temizler.
- **KPI kartları:** Duraklatılmış anda API'deki `state` ve `metrics`
  değerleriyle birebir aynıdır.
- **Gelişmiş ayarlar:** Kapatılıp açılınca değerler korunur. Değiştirilen
  parametre (örneğin `max_green_s=50`) backend'e ulaşır.
- **DQN aktivasyonu:** Backend sahte DQN kaydıyla
  (`TRAFFICMIND_CONTROLLER_MODULES=tests.b11_stub_controller`) başlatılınca
  Standard DQN kartı frontend değişmeden aktifleşir ve çalışır.
- **Hata durumları:** Tarayıcı tam ekrana izin vermezse uyarı gösterilir.
  Kopyalama başarısız olursa "elle seçin" mesajı gösterilir.
- **Grafik penceresi:** Odak pencere içinde kalır, Esc pencereyi kapatır.
- **Ekran boyutları:** 1440×900, 1280×800, 1024×768 ve 390×844'te yatay
  taşma yoktur.
- **Deney ekranı:** Boş durum ve gerçek deney grubuyla dolu durum
  kontrol edilmiştir.

Headless tarayıcıda tam ekran ve pano erişimi tarayıcı tarafından
engellendiği için bu iki özelliğin yalnızca hata yolları doğrulanabildi.
Başarılı yolları normal bir tarayıcıda bir kez denenmelidir.
