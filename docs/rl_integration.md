# S08–S09 RL entegrasyonu

## Nihai paketler

| Controller | Paket dizini | Gözlem | Ajan seed’i | Checkpoint |
|---|---|---|---:|---:|
| `standard_dqn` | `models/standard_dqn/final/final-20261210-v1/` | `standard_v1:0596199b0360` · 36 | 21 | 30.000 |
| `human_centric_dqn` | `models/human_centric_dqn/final/final-20261210-v1/` | `human_centric_v1:afb8dc31d8f7` · 44 | 42 | 30.000 |

Her dizinde `model.zip` ve `model_card.json` vardır. Ağırlıklar 100.000 adım bütçeli koşulardan seçildi ve yeniden eğitim gerektirmeden CPU’da yüklenir. Yayımlanan dosyaların SHA-256 özetleri [model kartları belgesinde](final_model_cards.md).

## Modelin yüklenmesi

Registry, dört controller’ı API, CLI ve deney alt süreçlerine aynı girişten sunar. `reinforcement_learning/agents/inference.py` yalnız ilgili yerleşik paketin dizinini kabul eder. Kart, dosya adı, controller kimliği, framework, CPU hedefi, gözlem, iki fazlı aksiyon, 5 s karar aralığı, eğitim ödülü ve adalet ayarlarını doğrular. ZIP özeti kodda sabitlenen özetle kontrol edilir. Denetlenen baytlar SB3’e bellekten verilir. Bir isteğin aynı dizine değiştirilmiş kartla farklı bir arşiv yerleştirmesi yeterli değildir.

SB3, Gymnasium ve NumPy ilk DQN yüklemesinde alınır. Yüklenen iki politika işlemin belleğinde sınırlı önbelleğe alınır. Her yeni yükleme isteğinde kart ve ağırlık bütünlüğü tekrar denetlenir. Her koşu ayrı `LearnedPolicyController`, sayaçlar ve adalet durumuyla başlar. Bağımlılıklar veya paket dosyaları eksikse katalog gerekçeyi gösterir ve API `409 controller_unavailable` döndürür. Klasik controller’lar çalışır. İzinli dizin dışındaki bir yol veya 5 s dışında bir karar aralığı `422 invalid_request` döndürür.

macOS ARM64 üzerindeki tek yerel ölçümde dört modlu katalog, iki CPU paketini
ilk yükleyişinde yaklaşık 1,29 s, önbellek ısındıktan sonra yaklaşık 3 ms
sürdü. Bu ölçüm HTTP gecikmesini içermez.

## Canlı veri ve ölçüm

Model, eğitimle ortak gözlem üreticisini ve `two_phase_v1` aksiyonlarını kullanır. `ControlledSession`, öneriyi normal güvenlik katmanından geçirir. Minimum yeşil, 4 s sarı, 2 s tüm-kırmızı ve ambulans geçiş önceliği korunur. Human paketinde soft adalet katsayısı 1,0, soft eşik 90 s, çalışma anındaki hard eşik 90 s. Soft ceza eğitim ödülünün parçasıdır. Canlı karar anında model yeniden optimize edilmez.

REST `state` ve WebSocket v1 `frame` yeni `policy_decision` alanında son gerçek olayı taşır. `applied_action`, öncelik ve hard adalet sonrası sinyal katmanına iletilen eylemdir. `request_status` talebin kabul, kuyruk veya geçiş durumunu gösterir. Fiziksel olarak yanmakta olan ışıklar ayrı `signal.state` alanındadır. Ambulans devralırken ajan çağrılmadığı için `proposed_action` boştur. Kare akışı hızla çalışırken her kararın ayrı ekrana yansıması beklenmez. Karar paneli son olayı gösterir. [API sözleşmesi](backend.md) · [Dashboard](frontend.md)

## Sorun giderme

- DQN kartı kapalıysa `GET /api/controllers` içindeki gerekçeyi okuyun. Projenin sanal ortamında `requirements-rl.txt` kurulu olmalı. Kart ve ZIP ilgili nihai dizinde birlikte bulunmalı.
- Eski pilot veya araştırma dosyası kopyalamayın. Özeti uyuşmayan bir ZIP yerleşik registry tarafından reddedilir. Onaylı dosyayı depo sürümünden geri yükleyin.
- Bağlantı yoksa iki yerel hizmetin adreslerini ve frontend’deki `VITE_API_BASE_URL` ayarını kontrol edin. Farklı frontend portu kullanılıyorsa `TRAFFICMIND_CORS_ORIGINS` ile açıkça izin verin.
- Tek simülasyon işçisi kullanılır. Yerel gösterim için tasarlanan uygulama kimlik doğrulama içermiyor. [Demo ve başlatma](demo_guide.md)
