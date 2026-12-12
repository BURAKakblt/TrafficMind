# TrafficMind canlı demo

Python 3.12 ve Node.js 22.18 veya üzeri uyumlu bir Node 22 sürümü kullanın. Depodaki iki nihai model paketiyle yeniden eğitim gerekmez. Python bağımlılıkları projeye ait sanal ortama kurulur.

Proje kökünde birinci terminali açın.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-rl.txt
TRAFFICMIND_CONTROLLER_MODULES=simulation.controllers.v2_registration \
  .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Windows PowerShell komutları ve SUMO platform gereksinimleri [kurulum rehberinde](installation.md) bulunur. İkinci terminalde frontend’i başlatın.

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

1. Tarayıcıda `http://127.0.0.1:5173` adresini açın ve canlı akış durumunu kontrol edin.
2. **Toplu taşıma yoğun** senaryosunu ve **Human-Centric DQN** seçin. Gelişmiş ayarlarda trafik seed’ini **610**, süreyi **300 s** yapın. Gösterim için 10× veya daha yavaş hız seçin.
3. **Başlat** ile haritaya ve kişi beklemesi KPI’ına bakın. **Model kararları** bölümünde ajan önerisi, sinyale iletilen aksiyon ve gerçek fazı izleyin. **Model paketi** bölümünde seçilen 30.000 adımı ve 100.000 adımlık koşu bütçesini görün.
4. Ambulans önceliğini göstermek için **Ambulans senaryosu** seçin, yine ayrı demo seed’i kullanın ve varsayılan 180 s olayına kadar çalıştırın. Ambulans devralınca ajan önerisi boş kalabilir.
5. Karşılaştırmada iki algoritmayı aynı seed, süre, yoğunluk, yolcu varsayımı ve ambulans ayarıyla sırayla çalıştırın. **Sıfırla** ile önceki koşuyu kapatın. Aşağıdaki tek seed’lik CLI örneği dört kontrolcünün sonuçlarını Deneyler ekranına kaydeder.

```bash
.venv/bin/python -m experiments.run_experiments \
  --scenarios balanced_traffic \
  --controllers fixed_time density_based standard_dqn human_centric_dqn \
  --seeds 610 --duration 300 --ambulance-priority on --group demo-610
```

Bu bir sunum koşusudur. Bilimsel S10 karşılaştırması için ayrılan trafik seed’leri 42–46 kullanılmaz. Tek demo koşusundan model üstünlüğü çıkarılmamalı. Eğitim sonrası ölçümlerde Human modeli kişi beklemesinde öne çıkarken araç P95 ve maksimumunda daha yüksek değerler gösterebildi. [Nihai doğrulama](final_training.md)

Canlı bağlantı, model paketleri ve sorun giderme bilgisi [entegrasyon rehberinde](rl_integration.md) yer alır. Uygulama yerel ve tek simülasyon işçili çalışır.

## Gerçek uygulama görüntüleri

- [Canlı kavşak ve altı kontrol seçeneği](assets/release-dashboard.png) · Human-Centric V1, toplu taşıma yoğun trafik, seed 625.
- [Human-Centric V1 modeli karar paneli](assets/release-decision.png) · Faz önerisi, güvenli geçiş ve uygulanan faz.
- [Ambulans önceliği](assets/light-ambulance.png) · Human-Centric V1, ambulans senaryosu, seed 677.
- [Residual RL V2 strateji geçmişi](assets/release-residual.png) · DQN ve yaklaşım baskısı arasında geçişler.
- [Altı algoritmanın bilimsel sonuç ekranı](assets/v2-dashboard.png) · 720 bağımsız koşunun 600 koşuluk ana paneli.

## V2 araştırma kollarıyla demo

Tarihsel S10 paneli ve V2 bağımsız paneli, Deney Sonuçları sayfasındaki grup seçiciden açılır. Son arşiv varsa karşılaştırma ekranı için ek model eğitimi gerekmez. Canlı V2 adayını ve dondurulmuş yaklaşım baskısı referansını açmak için opt-in denetleyici modülünü ekleyin.

macOS ve Linux terminali:

```bash
TRAFFICMIND_CONTROLLER_MODULES=simulation.controllers.v2_registration .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-rl.txt
$env:TRAFFICMIND_CONTROLLER_MODULES = "simulation.controllers.v2_registration"
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Linux’ta da proje kapsamlı Python 3.12 sanal ortamını ve Node 22.18+ kullanın. Önce `.venv/bin/sumo --version`, sonra `npm ci` ve `npm run dev` ile doğrulayın. Windows’ta venv içindeki SUMO çalıştırılabilir dosyasını veya uyumlu yerel SUMO kurulumunu kullanın. Bu teslimin tarayıcı ve model doğrulama makinesi macOS ARM64’tür. V2 eğitim ve araştırma yürütücüsündeki POSIX işlemleri Unix tabanlı terminal içindir. Windows çalıştırma adımları backend, frontend ve CPU inference içindir.

Gösterimde final seed’leri yerine örneğin 684’ü kullanın. V2 adayı kabul ölçütlerini geçemediyse kartı araştırma adayı adıyla görünür ve önerilen model V1 kalır. [Nihai protokol](v2_final_experiment_protocol.md) · [Sonuçlar](v2_final_results.md)

Canlı V2 çalışmasında Model Kararları panelini açın. DQN önerisini, sinyale iletilen faz isteğini, etkin strateji kaynağını ve araç bekleme göstergelerini birlikte izleyin. [Gerçek hibrit karar ekranı](assets/v2-strategy.png)
