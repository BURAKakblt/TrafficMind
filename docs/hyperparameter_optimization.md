# CPU DQN aday taraması

Çalışma kimliği opt-20261210-v1. Ajan seed’i ilk taramada 7. Aşama A her eşleşen aile/konfigürasyon için 10.000 adım. Aşama B ortak kazanan tarifi iki ailede 30.000 adıma tamamlar. Tarama ve terfi aynı 30.000 adımlık epsilon takvimini kullanır. Böylece terfi edilen koşu takvimi değiştirmeden devam eder. Replay buffer, optimizer, RNG durumları ve aktif SUMO bölümünün önerilen aksiyonları checkpoint’te saklanır.

| Tarif | Profil | Ağ | Öğrenme hızı | Gamma | Batch / replay | Hedef aralığı | Epsilon oranı / son epsilon |
|---|---|---|---:|---:|---|---:|---|
| reference | v1 | 64, 64 | 0,0003 | 0,99 | 64 / 50.000 | 1.000 | 0,30 / 0,05 |
| steady | v1 | 64, 64 | 0,0003 | 0,97 | 64 / 50.000 | 2.000 | 0,50 / 0,10 |
| compact | v1 | 32, 32 | 0,0001 | 0,995 | 32 / 25.000 | 500 | 0,30 / 0,05 |
| steady-v2 | v2 | 64, 64 | 0,0003 | 0,97 | 64 / 50.000 | 2.000 | 0,50 / 0,10 |

Bütün tariflerde 1.000 adım ısınma, dört adımda bir optimizer güncellemesi ve bir gradient adımı uygulanır. Steady ve compact birlikte değişen parametre gruplarını sınar ve sonuçları tek bir hiperparametreye atfetmek mümkün değildir. Steady ile steady-v2 arasındaki fark sürümlü gözlem paketidir. Ek beş Human-Centric ablation koşusu, eşit bütçeli esas sekiz taramanın seçimine girmez.

## Yeniden üretme

    .venv/bin/python -m reinforcement_learning.training.optimization screen --study opt-20261210-v1 --workers 2 --budget-minutes 45
    .venv/bin/python -m reinforcement_learning.training.optimization promote --study opt-20261210-v1 --workers 2 --budget-minutes 25
    .venv/bin/python -m reinforcement_learning.training.optimization replicate --study opt-20261210-v1 --workers 2 --budget-minutes 22
    .venv/bin/python -m reinforcement_learning.training.optimization confirm --study opt-20261210-v1 --budget-minutes 5

Replicate, seçilen ortak tarifin her iki ailede ajan seed 21 ve 42 ile 30.000 adımlık tanılama tekrarlarını yürütür. İlk tarama sırasında aynı anda çalışan 10.000 adımlık bir koşu, panel dahil yaklaşık iki dakikada tamamlandı. Bu ölçüm, üç ajan seed’inde 30.000 adımlık bütçeyi korumaya izin verdi. Ajan seed 42, nihai trafik seed’i 42 ile aynı sayı olsa da farklı rastgelelik kaynağıdır. Kayıtlar çalışma kimliğiyle .local-tools ve models altındaki training_runs dizinlerine yazılır. Attempts kaydı tamamlanan, başarısız veya süre nedeniyle başlamayan koşuları, komut ve günlük yollarıyla kaydeder. Süre dolarsa çalışan işçiye kesinti sinyali gönderilir. Son tamamlanan atomik checkpoint yeniden kullanılabilir.

Karar kuralı ve sabit vaka kataloğu [model seçimi belgesinde](model_selection.md) yer alır. Aşama C’deki 100.000 adımlık nihai eğitim bu tarama komutlarının kapsamında değildir.

## Aşama A ölçümleri

13 koşunun tamamı 10.000 adıma ulaştı. Aşağıdaki değerler geliştirme panelindeki 15 eşlenmiş koşunun ortalaması. Süre yalnızca eğitim dilimini içerir. Tolerans ihlali bir değerlendirme sonucudur ve eğitim sürecinin başarısızlığı anlamına gelmez.

| Aile | Tarif | Kişi beklemesi | Araç beklemesi | P95 | Seçim skoru | Tolerans ihlali | Eğitim s |
|---|---|---:|---:|---:|---:|---:|---:|
| Standard | reference | 16,493 | 16,143 | 43,63 | 16,861 | 0 | 103,33 |
| Standard | steady | 17,277 | 15,817 | 43,59 | 16,486 | 0 | 103,35 |
| Standard | compact | 24,086 | 20,713 | 75,94 | 21,364 | 2 | 107,43 |
| Standard | steady-v2 | 16,755 | 15,700 | 44,52 | 16,469 | 0 | 105,46 |
| Human-Centric | reference | 17,267 | 16,735 | 43,02 | 17,962 | 0 | 104,64 |
| Human-Centric | steady | 15,509 | 15,831 | 45,25 | 16,322 | 0 | 104,60 |
| Human-Centric | compact | 24,840 | 22,473 | 83,70 | 26,244 | 3 | 108,55 |
| Human-Centric | steady-v2 | 17,024 | 16,770 | 43,59 | 17,837 | 0 | 106,43 |

V2 paketi Standard seçim skorunda küçük bir iyileşme getirdi. Aynı teknik tarifte Human-Centric kişi beklemesi v2 ile yükseldi. İki ailedeki derece toplamı steady ve steady-v2 için eşit kaldı ve önceden tanımlanan eşitlik kuralı steady’yi seçti. Kompakt ağın Standard için 2.339, Human-Centric için 2.595 çevrimiçi parametresi vardır. Daha küçük ağa rağmen ölçülen bu koşular daha kısa sürmedi. Trafik akışı, TraCI iş yükü ve birden fazla hiperparametrenin aynı anda değişmesi bu süre karşılaştırmasını etkiler.

64–64 ağın v1 profillerindeki çevrimiçi parametre sayısı Standard için 6.723, Human-Centric için 7.235. 128 nöronlu profiller ve daha büyük replay/batch seçenekleri taranmadı. Steady tarifinin 30.000 adıma verdiği yanıtı iki model ailesinde ve üç ajan seed’inde ölçmeye öncelik verildi.

![Adayların eğitim süresi, seçim skoru ve tolerans durumu](assets/rl_optimization_screen.svg)

## Aşama B ölçümleri

Steady tarifi her iki modelde de 10.000’den 30.000 adıma devam ettirildi. İki modelin de ağırlığı güncellendi ve 500 bölüm tamamlandı. Standard’da toplam eğitim 305,21 s, Human-Centric’te 306,49 s sürdü. Doğrulama süreleri sırasıyla 25,77 s ve 25,61 s. Python süreci tepe belleği 324,7 MiB ve 314,4 MiB. Bunlar SUMO alt süreci belleği hariç değerlerdir.

| Aile | Checkpoint | Kişi beklemesi | Araç beklemesi | Araç P95 | Seçim skoru | İhlal |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 10.000 | 17,277 | 15,817 | 43,59 | 16,486 | 0 |
| Standard | 20.000 | 16,343 | 15,467 | 43,69 | 16,133 | 0 |
| Standard | **30.000** | 15,898 | 14,859 | 44,30 | 15,530 | 0 |
| Human-Centric | 10.000 | 15,509 | 15,831 | 45,25 | 16,322 | 0 |
| Human-Centric | **20.000** | 15,080 | 16,009 | 49,71 | 15,647 | 0 |
| Human-Centric | 30.000 | 14,394 | 16,642 | 53,72 | 14,992 | 1 |

Human-Centric 30.000 adımda daha düşük kişi ve talep bazlı kişi beklemesi üretti. P95 sonucu 52,725 s toleransını aştı. Bu nedenle Human-Centric için 20.000, Standard için 30.000 seçildi. Seçilen modellerin toplam eğitim bütçesi eşit, kullanılacak checkpoint’leri farklıdır.

![Terfi edilen tariflerin eğitim ödülü, kaybı, keşif oranı ve gecikme eğrileri](assets/rl_optimization_learning.svg)

CPU’da 44→64→64→3 ağ, 64 örneklik batch ve Adam ile yapılan kısa bağımsız mikro ölçümde medyan güncelleme süresi 1, 2 ve 4 Torch thread için sırasıyla 0,296, 0,329 ve 0,318 ms oldu. Aynı anda iki eğitim süreci ve işçi başına bir Torch thread seçimi, bu küçük ağdaki ölçümle uyumlu. Bu mikro ölçüm SUMO trafiğini içermez.

## Ajan seed’i tekrarları ve kaynak bütçesi

Ajan seed 21 ve 42 için her ailede dört ek 30.000 adımlık koşu tamamlandı. Toplam 17 ayrı eğitim koşusunda 290.000 benzersiz karar adımı üretildi. 19 eğitim komutunun tamamı başarıyla bitti. Bu komutların ikisi Aşama A’dan devam etme işlemidir. Eğitim ve ara doğrulama dahil işçi gruplarının duvar süresi Aşama A’da 13 dk 37 sn, Aşama B’nin ek bölümünde 3 dk 43 sn ve tekrarlarda 11 dk 5 sn. Ayrı panel, raporlama ve izin bekleme süreleri bu rakamlara dahil değildir.

30.000 adımlık altı çalışmada ölçülen hız 97,88–99,34 adım/s, Python tepe belleği 314,4–398,6 MiB/işçi. 10.000’de bir doğrulamayla 100.000 adımın yalın eğitim hesabı model başına yaklaşık 17 dk, 10 panel doğrulaması yaklaşık 1,4 dk. Kontrol noktası yazımı ve sistem yükü dahil bir ajan seed çifti için iki işçiyle yaklaşık 20–25 dk, üç eşleşen seed için yaklaşık 60–75 dk planlanabilir. Bu süre tahmindir. Replay ilk kez 50.000 geçişi aşıp dolduğunda ve daha büyük dosyalar yazıldığında hız değişebilir. İki araştırma adayının seçimi 30.000 adımlık keşif takvimiyle yapıldı. 100.000 adım için yeni takvimle eğitim ayrı kimlikte başlatılmalı ve sonraki checkpoint’ler aynı toleranslarla karşılaştırılmalı.

## Grafiklerin yeniden üretimi

```bash
export PYTHONPATH="$PWD/.local-tools/s07-plot"
export MPLCONFIGDIR="$PWD/.local-tools/s07-matplotlib-cache"
export XDG_CACHE_HOME="$PWD/.local-tools/s07-plot-cache"
.venv/bin/python -m reinforcement_learning.training.optimization_plot \
  .local-tools/opt-20261210-v1 docs/assets
.venv/bin/python -m reinforcement_learning.training.plot \
  models/standard_dqn/training_runs/opt-20261210-v1-steady \
  models/human_centric_dqn/training_runs/opt-20261210-v1-steady docs/assets/rl_optimization_learning.svg
```

Grafik betikleri yerel, isteğe bağlı Matplotlib ortamını kullanır. Eğitim komutlarının Matplotlib’e bağımlılığı yoktur.

## 100.000 adım çalışmasına aktarım

64–64 steady tarifi, v1 şemaları ve iki CPU işçisi nihai çalışmanın sabit ortak ayarları. Ödül taramasında mimari ve gözlem sabit kalır. Final koşuların epsilon takvimi 100.000, eşleşmiş kısa ödül koşularının takvimi 20.000 adımlık yeni bütçeye bağlanır. Araştırma modelleri aynı panelde geri dönüş adayları olarak korunur. [Nihai çalışma protokolü](final_training.md)
