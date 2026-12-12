# V2 eğitim ve kaynak protokolü

Trafik seed’i 2000–3999, ajan seed’i ilk pilottaki 7 ve kararlılık panelindeki 7, 21, 42 olarak ayrılır. Düz karışık eğitim beş senaryoyu aynı sıra ile döndürür. Aşamalı kolda önce dengeli ve dengesiz, sonra toplu taşıma, ardından tüm senaryolar kullanılır. Randomization kolunda aynı seed yoğunluk ve doluluk değişkenlerini belirler. Hiçbir eğitim bölümü 4000 veya üzeri trafik seed’i kullanmaz.

Sabit ilk eğitim bütçesi 10.080 karar, eşit DQN replay kapasitesi 50.000, batch 64, hedef ağ güncellemesi 2.000, dört kararda bir optimizer güncellemesi ve 1.000 adım ısınmadır. PPO 240 adım rollout, 60 batch ve dört epoch kullanır. Bir PPO kararının hesap maliyeti DQN ile aynı varsayılmaz. Steady, 64–64 ağ, 0,0003 öğrenme hızı ve gamma 0,97 ile referanstır. Küçük mimari kolu 32–32, öğrenme hızı 0,0005, gamma 0,95 kullanır.

Double DQN bir sonraki eylemi online ağla seçer ve hedef ağla değerlendirir. Dueling ayrı değer ve avantaj başlıkları kullanır. PER mutlak TD-hatasından örnekleme olasılığı ve normalize önem ağırlığı üretir. Pressure warm-start kolunda öğretmen yalnız eğitim trafiğindeki güncel yaklaşım baskısını bilir. Ajan yaklaşık 2.400 gözlemle öğretmen aksiyonlarını taklit ettikten sonra kendi reward’u ile öğrenmeye devam eder. Bu kolun ek CPU ve etkileşim maliyeti ayrıdır.

Her 5.040 kararda checkpoint, hash, optimizer, model, DQN replay, RNG ve mevcut SUMO bölümünü yeniden kurmak için aksiyon izi kaydedilir. Hatalı hash ile devam edilmez. Yerel ara eğitim dosyaları `.local-tools/trafficmind-v2/models/` altındadır. Eğitim ve çıkarım CPU ve headless SUMO kullanır.

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m experiments.v2_study screen
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m experiments.v2_study tune
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m reinforcement_learning.training.v2_study pilots
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m experiments.v2_release qualify
```

Sıralı çalışma tüm pilotları içerir. `qualify` geliştirme ve araştırma doğrulamasından sonra seçimi kaydeder. `evaluate` ancak seçim kaydı ve dondurulan konfigürasyon doğrulandığında bağımsız paneli açar. Mevcut sonuçlar grup ve koşu kimliğiyle devam eder.

Double DQN’in 5.040 adımlık checkpoint’i ayrıca açıldı. Replay boyutu 5.040, eğitim izinde 84 bölüm ve CPU cihazı doğrulandı. Kaydedilen aksiyon iziyle SUMO gözlemi yeniden oluşturulup modelin kayıtlı gözlemiyle eşleşti.

[Double DQN](https://arxiv.org/abs/1509.06461) · [Dueling](https://proceedings.mlr.press/v48/wangf16.html) · [PER](https://arxiv.org/abs/1511.05952) · [PPO](https://arxiv.org/abs/1707.06347)
