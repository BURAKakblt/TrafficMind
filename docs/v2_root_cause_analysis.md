# V1 kök neden analizi

Tarihsel S10 paneli arşiv olarak kaldı. Kök neden probu yeni geliştirme seed’leri 4000–4003, beş senaryo ve üç denetleyiciyle 60 kez çalıştı. 300 s bölümler V1 paketlerinin özgün güvenlik ve karar aralığını kullandı. Beş saniyede bir yaklaşım kuyruğu, faz, ajan önerisi, güvenli istek sonucu, ağ girişi ve Q-değeri kaydedildi. Araç geçişi ve duruş süresi gerçek SUMO izinden geldi. [Tanılama çalıştırıcısı](../experiments/v2_diagnostics.py)

## Dengesiz senaryo

| Algoritma | İnsan (s/kişi) | Araç (s/araç) | P95 (s) | Geçen araç | Yeşil değişimi |
|---|---:|---:|---:|---:|---:|
| Density-Based | 9,591 | 12,019 | 49,14 | 129,75 | 8,50 |
| Standard DQN | 11,801 | 12,839 | 45,30 | 126,50 | 9,75 |
| Human-Centric V1 | 11,081 | 14,174 | 54,29 | 127,25 | 8,25 |

Human-Centric’te dört koşuda 240 önerinin 182’si kuzey–güney, 53’ü doğu–batı, 5’i koru aksiyonuydu. Standard’da aynı sıra 134, 35, 71. Ajan önerileri ve runner’ın uygulanan aksiyon kayıtları bu senaryoda eşleşti. Uygulanan aksiyon faz isteğidir. Sinyalin gerçekten değişmesi minimum yeşil, sarı ve tüm-kırmızı aşamalarına bağlıdır. Koru ile mevcut yeşili istemek bazı yeşil anlarında işlevsel olarak aynı isteği oluşturabilir. Dolayısıyla koru sayısı tek başına yeşil tutma davranışını açıklamaz.

Human, Density-Based karşısında daha az araç geçirdi ve kişi gecikmesinde geride kaldı. Araç P95’i ve tek araç maksimumu arttı. Dört koşudaki en yüksek araç beklemesi Human’da 122 s, Density’de 103 s. Human koşusu başına 0,25 araç girişte kaldı, Density’de 0. Bu örneklerde girişte tutma kişi farkının tamamını açıklamaz. Yolcu ağırlığı ve aktif yaklaşımın hizmet dağılımı gözlenen aday nedenlerdir. Bunların ayrı etkileri, aynı gözlemli ödül ve aynı ağırlıklı guard kollarıyla ölçülür.

## Fairness, durum ve eğitim

V1’in hard guard’ı yeşil gördüğünde fazın servis alamama sayacını sıfırlar. Aynı yeşilde kuyruğun arkasındaki bir araç geçemeyebilir. Kümülatif beklemenin farklı döngülerde birikmesi bu nedenle mümkündür. Beş senaryodaki 20 Human-Centric tanılama koşusunda hard müdahale oluşmadı. Araç bazlı V2 sayaçları bu farkı görünür kılar.

Tanılamadaki örneklenmiş V1 gözlemlerinde hiçbir giriş ölçek tavanını aşmadı. Dolayısıyla bu panelde kırpılma kök neden olarak desteklenmedi. Bununla birlikte ortalama ve maksimum değerler tek başına araç yaş dağılımını, bekleme eşiğini aşan kuyruk oranını veya kısa vadeli servis potansiyelini tanımlamaz. V3 bu bilgiyi ayrı ve sürümlü özelliklerle sınar.

V1’in kaydedilmiş S07 pilotunda replay, politika önerisini sakladı. Ambulans ve adalet katmanları bazı önerileri başka faz isteklerine çevirdi. Öneriyi saklamak Gym sözleşmesini korur, ancak farklı öneriler aynı fiziksel geçişi oluşturduğunda kredi ataması zayıflayabilir. Eski pilotun epsilon’u 1.500 adımda 0,05’e düşmüştü. Nihai 100.000 adımlık eğitimde keşif takvimi daha uzundu. Yayımlanan modelin Q değerleri bu çalışmada yalnız deterministik çıkarımda incelendi. Kalibre edilmiş bekleme tahmini veya replay öncelik dağılımı olarak yorumlanmadı. [S07 eğitim analizi](rl_optimization_analysis.md) · [Nihai eğitim](final_training.md)

Yayımlanan 30.000 adım checkpoint’lerinin replay belleğinde 30.000 geçiş vardı. Koru, KG ve DB aksiyon sayıları Standard için **9.323 / 10.774 / 9.903**, Human için **8.279 / 11.059 / 10.662**. 20.001–30.000 arasındaki eğitim izinde epsilon yaklaşık 0,64’ten 0,46’ya indi. Replay ile sinyale gönderilen aksiyon Standard’da 97, Human’da 66 kez farklıydı. Aynı pencerede Human’da bir hard fairness olayı vardı. Beş eğitim senaryosunda bu pencerede 1.980–2.040 karar kaydedildi. Bu geçmiş kayıtlar senaryo sayısı dengesini gösterir. Her senaryonun uç bekleme ve doygunluk olaylarını eşit temsil ettiğini göstermez.

Dengesiz geliştirme probunda Human’ın en yüksek ve ikinci Q değeri arasındaki medyan fark 0,128, Standard’da 0,036 kendi reward birimlerindeydi. Human’ın Q-değeri argmax sayıları kaydedilmiş aksiyon dağılımıyla eşleşti. Bütün beş senaryonun dört seed’inde Human 706 aktif fazı yeniden isteme, 202 geçiş yönlendirme isteği, 153 bekleyen istek ve 147 başlatılan geçiş üretti. Standard için bu sıra 712 / 118 / 96 / 191. Bu göstergeler aynı fazı yeniden isteme, güvenli faz talebi ve fiziksel yeşil değişiminin neden ayrı kaydedildiğini gösterir.

## İlk kontrollü müdahale

4000–4003 panelinde 300/300 koşu başarılı. V1’in kişi beklemesi 15,64 s/kişi, giriş dahil kişi gecikmesi 16,93 s/kişi ve araç P95’i 51,28 s. 75 s araç guard’ı ortalama 0,65 müdahale, 50,77 s P95 ve 15,87 s/kişi üretti. 60 s guard P95’i 50,53’e indirdi, kişi beklemesini 16,08’e yükseltti. Residual yaklaşım 15,63 s/kişi, 16,86 s giriş dahil ve 46,80 s P95 üretti. Passenger-Aware Pressure 15,66 s/kişi, 44,21 s P95 ve dengesiz trafikte 8,66 s/kişi verdi. Bu değerler geliştirme taramasıdır ve aday performansını doğrulamak için ayrı seed’ler gerekir.
