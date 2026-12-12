# TrafficMind RL optimizasyon analizi

## S07 pilotlarının yeniden denetimi

İki 5.000 adımlık modelin ağırlıkları CPU’da yüklendi. Her politika aynı beş S07 doğrulama vakasında, aynı talep ve güvenlik ayarlarıyla tekrar çalıştırıldı. Her karar anında üç Q değeri, ham ve normalize gözlem, istenen/uygulanan aksiyon ve gerçek faz değişimi incelendi. Replay buffer’daki 5.000 aksiyon, eğitim kaydındaki önerilen aksiyonlarla tek tek eşleşti.

    .venv/bin/python -m reinforcement_learning.training.pilot_audit

| Senaryo | Standard kişi beklemesi, s/kişi | Human-Centric kişi beklemesi, s/kişi | Standard / Human-Centric araç P95, s | Standard / Human-Centric geçen yolcu |
|---|---:|---:|---:|---:|
| Dengeli | 8,575 | 12,095 | 26,8 / 50,8 | 278 / 238 |
| Dengesiz | 16,380 | 20,259 | 32,0 / 49,0 | 261 / 250 |
| Toplu taşıma yoğun | 15,350 | 13,611 | 35,45 / 44,45 | 897 / 974 |
| Yoğun saat | 39,978 | 37,343 | 104,8 / 150,3 | 968 / 1.050 |
| Ambulans | 10,076 | 24,818 | 36,5 / 61,0 | 517 / 507 |

Human-Centric pilotun kişi beklemesi Fixed-Time’a göre %4,7 daha düşük, Standard DQN’e göre %19,7 daha yüksek. Otobüs yoğun senaryoda Standard’a göre %11,3 daha düşük. Ambulanslı senaryonun yanında dengeli ve dengesiz senaryolar da ortalamayı yükseltti. Her iki modelin ambulanslı doğrulama vakasında üç karar anı ambulans önceliği tarafından devralındı. Farkın normal trafik akışına hizmet dağılımıyla da ilişkili olduğu bir hipotezdir.

| İncelenen konu | Ölçüm ve çıkarım |
|---|---|
| Keep | Human-Centric önerileri 0/162/138, Standard önerileri 51/176/73 (aksiyon 0/1/2). Human-Centric’in 22 açık faz talebi keep ile aynı faz isteğini üretti. Human-Centric 75, Standard 76 gerçek yeşil değişimi yaptı. Aksiyon histogramı tek başına gereksiz geçiş göstergesi değildir. |
| Q değerleri | Human-Centric’in ortalama en iyi–ikinci Q farkı senaryoya göre yaklaşık 0,080–0,129. Keep ortalama Q’su toplu taşıma vakasında −1,401, diğer aksiyonlar −1,379 ve −1,353. Politika iki faz talebini tercih etmeyi öğrenmiş. Q değerleri farklı ödül ölçekleri arasında kıyaslanmaz. |
| Kırpılma | Standard’da 10.800 skaler gözlem örneğinde üst sınıra gerçek kırpılma yok. Human-Centric’te 13.200 örneğin 10’u v1 araç bekleme üst sınırını aştı. Sıfır ve bir değerlerinin önemli bir bölümü durum bayrakları veya boş yaklaşımlar. Ölçülen kırpılma yerel bir bilgi kaybıdır. |
| Gözlem eksikleri | v1 araç, yolcu, kuyruk, bekleme, yeşil faz, süre ve ambulansı gösteriyor. Girişte bekleyen talep ve hedef faz gözlemde açıkça yok. Grup hizmet alamama süresi deterministik adalet katmanının iç durumu. Varış hızı ve geçiş potansiyeli ayrı bir zaman serisi olarak gözlenmiyor. |
| Keşif ve bütçe | 1.000 rastgele ısınma adımından sonra etkin epsilon yaklaşık 0,367, 1.500’de 0,05. 5.000 adımın 3.500’ü taban epsilon’daydı. Son checkpoint iki pilotta da en iyi eğitilmiş checkpoint olduğundan ek eğitim ve daha uzun keşif sınanmaya değer. |
| Ceza ölçeği | Human-Centric eğitiminde adım başına ortalama 374,10 kişi·s ağ içi, 97,92 kişi·s giriş ve 8,13 kişi·s adalet maliyeti. Adalet payı yaklaşık %1,7. Bu ortalama uç olayları ve senaryo farklarını gizleyebilir. |
| Müdahaleler ve replay | Standard’da 66 ambulans karar anı ve 30 farklı uygulanan aksiyon var. Human-Centric’te 48 ambulans karar anı, 134 adalet olayı ve toplam 155 farklı uygulanan aksiyon var. Replay önerilen aksiyonu saklıyor. Farklı önerilerin aynı geçişe dönüşmesi kredi atamasını zorlaştırabilir. |
| Genelleme | Beş S07 doğrulama vakası ve tek ajan seed’i, underfitting ile overfitting’i kesin olarak ayırmaya yetmiyor. Son modelin önceki checkpoint’leri geçmesi ve hedef ağ kopyalamalarında kayıp sıçramaları, kararlı yakınsama iddiasını desteklemiyor. |

Pilot kayıtlarında ilk ve son 16 tamamlanmış bölümün ortalama ödülü Standard için −52,163 ve −43,726, Human-Centric için −42,810 ve −46,953. Her senaryodan 16 veya 17 tamamlanmış bölüm var. Human-Centric’te senaryo başına ilk ve son beş bölüm karşılaştırıldığında toplu taşımada kişi beklemesi 26,447’den 18,605’e düştü. Dengeli trafikte 17,942’den 39,510’a, dengesiz trafikte 33,662’den 47,792’ye çıktı. Standard’da bu beşli karşılaştırma her senaryoda düşüş gösterdi. Eğitim pencereleri değişen trafik seed’lerini ve epsilon değerlerini içerdiğinden bu, eşleştirilmiş politika etkisi tahmini değildir. Ajanın keşifli eğitim bölümleri ile sabit greedy doğrulaması ayrı okunmalıdır.

1.001–2.000 ve 4.001–5.000 adım aralıklarında ortalama loss Standard için 0,272 ve 0,137, Human-Centric için 0,239 ve 0,179. İkinci aralıktaki tepe loss sırasıyla 0,991 ve 0,789. Eğri sonuna doğru ortalama loss düşse de iki modelde sıçramalar devam ediyor. Farklı reward ölçekleri loss değerlerini modeller arası başarı ölçütü olarak kullanmayı engeller. [Pilot eğrileri](assets/dqn_pilot_curves.svg)

## Tasarım hipotezleri ve kapsam

- Daha uzun keşif ve daha yavaş hedef ağ güncellemesi, pilotta kısa kalan keşif aralığına karşı bir adaydır. Kompakt ağ seçeneği hesap maliyeti ve doğrulama başarısını birlikte sınar.
- v2 şeması hedef faz için iki bayrak ve bekleyen giriş talebi için bir özellik ekler. Yön başına toplam araç beklemesi ölçeği 3.000’den 6.000 araç·s’ye çıkarılır. v1 şema kimlikleri ve özellik sırası korunur. v2 yalnızca gözlem anındaki sinyal ve giriş kuyruğu bilgisini kullanır.
- Mevcut ödüller referanstır. Ayrı bir keşif kolunda kişi maliyetine araç başına 1,25 kişi eşdeğeri eklenir. Soft ve hard adalet bileşenleri ayrı ablation kollarında incelenir. Aksiyon dağılımına veya faz değişimine yapay ceza eklenmedi.
- Kurulu SB3 2.9.2 DQN kodunda hedef ağ hem en büyük sonraki Q değerini seçiyor hem değerlendiriyor. Double DQN bu iki işi çevrimiçi ve hedef ağa ayırarak aşırı tahmini hedefler. Dueling mimari durum değeri ile aksiyon avantajını ayırır. Prioritized Replay yüksek TD hatalı geçişleri daha sık örnekleyerek veri verimliliğini hedefler. Bu üçü kurulu vanilla DQN’in etkin özellikleri değildir. Bunlara geçme kararı eşit vanilla aday ölçümlerinden sonra verilir. [Double DQN](https://arxiv.org/abs/1509.06461) · [Dueling DQN](https://arxiv.org/abs/1511.06581) · [Prioritized Experience Replay](https://arxiv.org/abs/1511.05952)

Hızlı headless bağlantı yalnızca bu eğitim ve deney yapılandırmasında etkin. Aynı SUMO komutu ve güvenli adım döngüsü korunur. Standart TraCI başlatıcısının yaklaşık 1 s yeniden deneme aralığı yerine yerel porta 25 ms aralıklarla bağlanılır. Opt-in bağlantı yolu süre aşımında kendi SUMO sürecini kapatır. İki CPU işçisi ve işçi başına bir Torch thread kullanılır. [Aday bütçesi](hyperparameter_optimization.md) · [Seçim protokolü](model_selection.md)

## 30.000 adımda gözlenen ödünleşim

Geliştirme panelinde Human-Centric steady politikasının kişi beklemesi 20.000’den 30.000 adıma 15,080’den 14,394 s/kişiye düştü. Aynı geçişte P95 49,71’den 53,72 saniyeye çıktı. Dengesiz senaryonun P95 değeri iki checkpoint’te sırasıyla 60,75 ve 64,48 saniyeydi. Density-Based aynı senaryoda 38,05 saniye ölçtü. Yoğun saatte Human-Centric P95 her iki checkpoint’te 74,57 saniyeydi. Bu ayrım, ortalama kişi avantajının uzun araç beklemeleriyle birlikte incelenmesini gerektiriyor. Sabit tolerans kuralı 20.000 adımı seçti.

P95 artışı üzerine 30.000 adımlık checkpoint’te 60 s hard eşik ayrıca sınandı. Aynı ağırlıklarla 510–524 geliştirme panelinde P95 53,717’den 52,397 s’ye indi ve 52,725 s seçim sınırını bu kez karşıladı. Kişi beklemesi 14,394’ten 13,674 s/kişiye, ortalama maksimum 92,47’den 90,27 s’ye indi. Geçen araç sayısı 145,13’ten 145,07’ye değişirken ortalama yeşil değişimi 10,93’te kaldı. Adalet müdahalesi bölüm başına 0,13’ten 0,40’a yükseldi. Bu, sonuca bakılarak başlatılan tek seed’li bir tanılamadır. 60 s eşiğinin ek seed’lerde ve bağımsız trafik koşullarında doğrulanması gerekir. Önceden sabitlenen seçim 20.000 adım ve 90 s olarak korundu.
