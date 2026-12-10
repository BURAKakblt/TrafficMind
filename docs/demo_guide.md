# TrafficMind canlı demo

Python 3.12 ve Node.js 22.18 veya üzeri uyumlu bir Node 22 sürümü kullanın. Depodaki iki nihai model paketiyle yeniden eğitim gerekmez. Python bağımlılıkları projeye ait sanal ortama kurulur.

Proje kökünde birinci terminali açın.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-rl.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Windows PowerShell’de sanal ortamı oluşturduktan sonra `.venv\Scripts\Activate.ps1` çalıştırın ve `.venv/bin/python` yerine `python` kullanın. İkinci terminalde frontend’i başlatın.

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

- [Canlı kavşak ve kişi KPI’ları](assets/s09-canli-kavsak.png) · Human-Centric, toplu taşıma yoğun trafik, seed 625.
- [Model kararları ve ambulans önceliği](assets/s09-model-kararlari.png) · Human-Centric, ambulans senaryosu, seed 627.
- [Dört algoritmanın sonuç ekranı](assets/s09-algoritma-karsilastirma.png) · Eşleşmiş 45 s entegrasyon koşusu, seed 650.
