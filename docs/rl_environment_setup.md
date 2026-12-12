# TrafficMind S01–S02 yerel ortam kurulumu

Doğrulama 10 Aralık 2026’da `feature/rl` dalında, `a8fa667` temel revizyonu üzerinde yapıldı. Sistem macOS 27.2.1 (26B131), mimari ARM64. Kurulumlar ve geçici doğrulama dosyaları proje klasöründe tutuldu.

## Sürümler

| Bileşen | Doğrulanan sürüm |
|---|---|
| Python / pip | 3.12.1 / 23.2.1, proje ortamı `.venv` |
| Eclipse SUMO, sumo-data, TraCI ve sumolib | 1.29.0, SUMO ARM64 |
| FastAPI, Uvicorn ve websockets | 0.165.2, 0.56.0 ve 17.4 |
| NumPy, Pandas, pytest ve httpx | 2.5.5, 3.1.2, 9.2.0 ve 0.28.1 |
| Gymnasium, Stable-Baselines3 ve PyTorch | 1.3.0, 2.9.2 ve 2.15.0 |
| Proje Node.js / npm | 22.22.0 / 10.9.4, `.local-tools/` |
| React, TypeScript ve Vite | 19.3.1, 7.0.2 ve 8.4.2, `package-lock.json` üzerinden |

Aktif sistem Node.js ve npm sürümleri sırasıyla 20.20.2 ve 10.8.2 olarak kaldı. Frontend kurulum, test ve derleme komutlarında proje Node.js dizini yalnızca ilgili komutun `PATH` değerine eklendi. CPU doğrulamasında Torch bir NumPy dizisini CPU tensörüne dönüştürdü ve geri yayılımda beklenen `[2.0, 2.0]` gradyanını üretti. Stable-Baselines3 `get_device("cpu")` sonucu `cpu`, `torch.version.cuda` sonucu `None`. `pip check` bağımlılık çakışması bulmadı.

## Kurulumu yeniden üretme

Komutlar proje kökünde çalıştırılır. [Temel bağımlılıklar](../requirements.txt) sabitleriyle kurulur. [RL bağımlılık dosyası](../requirements-rl.txt) bu listeye üç doğrudan RL bağımlılığı ekler. SUMO ve veri paketi pip üzerinden gelir. Model eğitimi ve tahmininde CPU açıkça seçilecektir.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip --disable-pip-version-check --no-cache-dir install -r requirements.txt
.venv/bin/python -m pip --disable-pip-version-check --no-cache-dir install -r requirements-rl.txt
.venv/bin/python -m pip --disable-pip-version-check --no-cache-dir check
.venv/bin/sumo --version
```

Node.js 22.22.0 Darwin ARM64 arşivi ve SHA-256 listesi resmi [Node.js dağıtım dizininden](https://nodejs.org/dist/v22.22.0/) indirildi. Arşiv, yayımlanan özetle doğrulandıktan sonra `.local-tools/` altında açıldı.

```bash
mkdir -p .local-tools
(
  cd .local-tools
  curl -fsSLO https://nodejs.org/dist/v22.22.0/node-v22.22.0-darwin-arm64.tar.gz
  curl -fsSLo node-v22.22.0-SHASUMS256.txt https://nodejs.org/dist/v22.22.0/SHASUMS256.txt
  rg -F '  node-v22.22.0-darwin-arm64.tar.gz' node-v22.22.0-SHASUMS256.txt | shasum -a 256 -c &&
    tar -xzf node-v22.22.0-darwin-arm64.tar.gz
)
(
  cd frontend
  export PATH="$PWD/../.local-tools/node-v22.22.0-darwin-arm64/bin:$PATH"
  npm ci --cache ../.local-tools/npm-cache --no-audit --no-fund
  npm test
  npm run build
)
```

## Doğrulama sonuçları

| Kontrol | Sonuç |
|---|---|
| Python testleri | 92 başarılı, 1 atlanan, 95 alt test başarılı. 75,53 saniye. Mevcut XQuartz kontrolü macOS’ta GUI bağımlılığı bulunmadığı için atlandı. Headless SUMO testleri geçti. |
| Frontend testleri | 23 başarılı, 0 başarısız, 0 atlanan. |
| Frontend üretim derlemesi | `tsc -b` ve Vite üretim derlemesi başarılı. Ana JS dosyası 798,14 kB, gzip ile 231,99 kB. Vite 500 kB parça boyutu uyarısı verdi. |
| Paket tutarlılığı ve CPU | `pip check` başarılı. Gymnasium, SB3 ve Torch içe aktarıldı, CPU üzerinde NumPy–Torch veri aktarımı ve gradyan hesabı başarılı. |
| Headless SUMO | Varsayılan ağda seed 42 ile 60 adım ve 26 araç kalkışı. |
| TraCI ve sinyal güvenliği | Seed 42 ile 40 saniyelik demoda doğu–batı fazı talebi geçişi başlattı. Yeşil → sarı → tüm-kırmızı → yeşil dizisi gözlendi. |
| Senaryolar ve klasik kontrol | Beş senaryonun her biri `fixed_time` ve `density_based` ile tamamlandı. Aynı senaryodaki iki koşunun talep parmak izi eşleşti. |

Senaryo kontrolleri seed 42 ile yapıldı. `balanced_traffic`, `unbalanced_traffic`, `public_transport_heavy` ve `rush_hour` 60 saniye, `ambulance_emergency` varsayılan ambulans giriş zamanını kapsamak için 220 saniye çalıştırıldı. Bunlar kurulum doğrulamalarıdır. DQN performans karşılaştırması S10 kapsamındadır.

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m simulation.run_simulation --duration 60 --seed 42
.venv/bin/python -m simulation.run_traci_demo --duration 40 --seed 42 --request-at 15 --request-phase east-west-green
.venv/bin/python -m simulation.run_simulation --scenario balanced_traffic --controller fixed_time --duration 60 --seed 42
.venv/bin/python -m simulation.run_simulation --scenario balanced_traffic --controller density_based --duration 60 --seed 42
```

## Web uygulaması

FastAPI `http://127.0.0.1:8000`, Vite `http://127.0.0.1:5173` üzerinde başlatıldı. Frontend HTTP 200 döndü. API sağlık cevabı SUMO 1.29.0’ı bildirdi. Beş senaryo, dört controller kaydı ve Vite kaynağı için CORS doğrulandı. Standart DQN başlatma isteği beklenen `409 controller_unavailable` cevabını verdi.

Gerçek WebSocket üzerinden `hello` ve `pong` mesajları alındı. Fixed-Time ve Density-Based REST üzerinden ayrı ayrı başlatıldı. İkisi de 45 simülasyon saniyesini tamamladı, 13’er canlı kare yayımladı ve son metrik raporu hem WebSocket hem REST üzerinden doğrulandı. Geçici profille açılan headless Chrome’da iki klasik mod arayüzden seçilip çalıştırıldı ve DQN kartlarının kilitli olduğu görüldü. Doğrulama bitince test sunucuları ve tarayıcı kapatıldı.

Geliştirme sunucuları iki terminalde proje kökünden başlatılabilir.

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
env PATH="$PWD/../.local-tools/node-v22.22.0-darwin-arm64/bin:$PATH" npm run dev
```

## Karşılaşılan sorunlar ve Git durumu

- Kısıtlı terminalde paket sunucularına erişim ve yerel soket açma başarısız oldu. İndirmeler ve bağlantı gerektiren doğrulamalar izinli komutlarla tamamlandı.
- İlk TraCI kontrolünün faz talebi zaten yeşil olan yönü hedefliyordu. Karşı faz istendiğinde güvenli geçiş doğrulandı. İlk web kontrolü REST metriklerini doğrudan rapor olarak okumaya çalıştı. Doğrulama betiği `report` alanını okuyacak şekilde düzeltildi ve kontrol yeniden geçti.
- Python testlerinde Starlette, mevcut TestClient kullanımında `httpx` için kullanımdan kaldırma uyarısı verdi. Testler geçti ve aşama kapsamında bağımlılık değişimi gerekmedi.
- Vite paket boyutu uyarısıyla birlikte üretim çıktısını oluşturdu.
- `.venv`, `.local-tools`, `frontend/node_modules`, `frontend/dist`, `.pytest_cache` ve üretilen SUMO senaryo dosyaları `git check-ignore` ile doğrulandı. `git ls-files` bu yollarda takip edilen dosya göstermedi.
- S03’e geçişi engelleyen bir sorun kalmadı. Bu aşamada Gymnasium adaptörü, ödül fonksiyonları veya modeller geliştirilmedi.
