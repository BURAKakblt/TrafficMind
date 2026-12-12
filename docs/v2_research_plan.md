# TrafficMind V2 araştırma planı

Bu plan yeni V2 ölçümleri başlamadan önce oluşturuldu. V1 model paketleri, S10 arşivi ve S10–S11 çalışma ağacı için SHA-256 envanteri alındı. V2 araştırmasının dosya ve deney kimlikleri ayrıdır.

| Bölüm | Trafik seed’leri | Kullanım |
|---|---|---|
| Eğitim | 2000–3999 | Ajan eğitimleri |
| Geliştirme | 4000–4099 | 4000–4003 düşük maliyetli tarama, 4010–4015 eğitim adayları ve ilave tarama |
| Araştırma doğrulaması | 5000–5099 | 5000–5007 aday karşılaştırması, 5020–5023 uzun koşular |
| Nihai test | 6000–6019 | Ağırlık ve seçme kuralı kilitlendikten sonra bir kez |

Ana paneller dengeli, dengesiz, toplu taşıma, yoğun saat ve ambulans senaryolarını eşit ağırlıkla kullanır. Ana koşu 300 s ve tahmin anındaki trafik bilgileriyle yürür. İlk tarama varsayılan senaryolarla başlar. Eğitim rastgeleleştirmesi yoğunluk 0,8–1,2, otobüs doluluğu 25–55, otomobil doluluğu 1–2 aralığıyla karşılaştırılır. Eğitim vakası seçimi ajan seed’inden bağımsız sabit bir trafik sırası izler. Nihai panelde seed sıra numarası mod 4 üzerinden sırasıyla varsayılan, yoğunluk 0,85, yoğunluk 1,15 ve otobüs yolcusu 50 kullanılır. Son varyant toplu taşıma ve ambulans dışındaki senaryolarda da yolcu varsayımını aynı şekilde değiştirir.

V1 eğitim kodu trafik seed’lerini 1000–1999, V1 doğrulamasını 500–599 aralığında zorunlu kılıyor. S10 arşivi 42–46, yerel S08–S10 demo kayıtları ayrı 600’lü seed’ler kullanıyor. Mevcut paket kartları, arşiv manifestleri ve geçmiş eğitim yapılandırmaları tarandığında V2 trafik aralıklarına çakışan geçmiş bir deney konfigürasyonu bulunmadı. Bu kontrole erişilebilir proje kayıtları dahildir.

Önce V1 izleri ve eğitim günlükleri incelenir. Ardından araç eşiği, yaş ağırlığı, yolcu ağırlığı ve mevcut DQN ile hibrit kararların ayrı katkıları ölçülür. RL taramasında aynı karar sayısındaki küçük pilotlar kullanılır. Eleyici ölçütler güvenlik, kişi hedefi ve maliyettir. Ümit vadeden aileler 7, 21 ve 42 ajan seed’leriyle kararlılık için tekrar ölçülür. Açık veri ve kod, başarısız adayları da saklar.

Model seçimi için kişi skoru, ağ içi ve giriş dahil kişi ortalamalarının eşit ağırlıklı toplamıdır. Önce sinyal ihlali sıfır, araç throughput’u Density-Based’in en az %98’i, araç P95’i Human-Centric V1’i aşmayan ve ambulans beklemesi Density-Based’den en fazla 5 s yüksek adaylar alınır. V1’e göre kişi skorunda iyileşme gereklidir. Eşitlikte ortalama maksimum bekleme, eşik aşımı ve CPU maliyeti kullanılır. Model seçildikten sonra 5000–5007 araştırma doğrulamasında aynı eşikler kontrol edilir. Uygun öğrenen aday bulunmazsa V1 önerilen model olarak kalır. Güçlü öğrenmeyen aday ayrı referans olarak gösterilir.

Nihai gösterim altı sistem × beş senaryo × 20 seed ve ayrıca önceliği kapalı ambulans koşularını hedefler. Bütün referanslar yeni ortak panelde yeniden ölçülür. Trafik ve rota kimlikleri eşleşmeden yüzde hesaplanmaz. Bootstrap birimi trafik seed’idir. Birden çok ajan seed’inde eğitim değişkenliği ayrıca ölçülür. Araç gözlemleri bağımsız tekrar sayılmaz. Duvar saati üst sınırı 6 saattir. Simülasyonlar CPU ve headless SUMO ile çalışır.

Max-Pressure, bitişik upstream/downstream hareket kuyrukları ve servis oranları kullanır. TrafficMind tek kavşakta komşu ışıkların hareket kuyruklarına sahip olmadığı için burada denenen kollar yaklaşım baskısıdır. [Varaiya, 2013](https://www.sciencedirect.com/science/article/pii/S0968090X13001782)

SB3 2.9.2 vanilla DQN sunar. Double DQN, Dueling ve PER SB3 DQN’de yerleşik değildir. Double DQN hedef hesabını değiştiren küçük bir adaydır. Dueling ağın durum değeri ve eylem avantajını ayırır. PER seyrek ve yüksek TD-hatalı örneklerin ağırlığını değiştirir ve önem örneklemesi gerektirir. PPO farklı rollout ve hesap maliyetine sahiptir. [SB3 DQN](https://stable-baselines3.readthedocs.io/en/v2.9.2/modules/dqn.html) · [Double DQN](https://arxiv.org/abs/1509.06461) · [PER](https://arxiv.org/abs/1511.05952)
