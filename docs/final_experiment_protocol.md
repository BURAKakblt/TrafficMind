# TrafficMind nihai deney protokolü

Grup kimliği `s10-final-v1`. Sonuçlara erişilmeden sabitlenen matris, [devir planındaki](handoff.md#10-s10--dört-algoritmanın-karşılaştırılması) 120 koşuyu korur.

| Panel | Senaryolar | Öncelik | Koşu |
|---|---|---|---:|
| Ana | balanced_traffic, unbalanced_traffic, public_transport_heavy, rush_hour | Kapalı, senaryolarda ambulans yok | 80 |
| Ana | ambulance_emergency | Açık | 20 |
| Ek | ambulance_emergency | Kapalı | 20 |

Her hücre Fixed-Time, Density-Based, Standard DQN ve Human-Centric DQN ile trafik seed’leri 42–46 üzerinde, 300 simülasyon saniyesi boyunca ölçülür. Aynı seed’ler daha önce devir belgesinde belirtilen klasik kontrol ön bulgusunun bir bölümünde kullanılmıştır. DQN seçimi ve optimizasyonunda ayrı trafik seed’leri kullanılmıştır. Human-Centric ağırlıklarının eğitim RNG seed’i 42’dir. Trafik seed’i ile eğitim RNG seed’i ayrı parametrelerdir.

İki DQN için `final-20261210-v1` paketleri ve CPU üzerinde deterministik çıkarım kullanılır. Standard SHA-256 değeri `b81f61beb09ea2a2e6b5ae06bc3d65f483d4fd951a400b7e8166545ae684772d`, Human-Centric değeri `9294569e8759ac4628d9da1d0c51991439c847b9619e854b9ba50fb5cf5af54d`. Simülasyon ve klasik denetleyiciler mevcut varsayılanları kullanır.

Başarılı kayıtlar senaryo, süre, trafik seed’i, öncelik ayarı, talep parmak izi ve rota SHA-256 değeri üzerinden karşılaştırılır. Öncelik ablasyonunda yalnızca öncelik ayarı değişir. Birincil metrikler kişi başına ağ içi bekleme, giriş gecikmesi dahil kişi başına talep gecikmesi ve toplam ağ içi kişi beklemesidir. Genel ana panel ortalamalarında her senaryo eşit ağırlıklıdır. Genel güven aralığı, önce her seed için beş senaryo ortalanarak beş seed değeri üzerinden hesaplanır. Kişi ağırlıklı toplu ortalama ayrıca kişi-saniye toplamının ağa giren kişi toplamına bölünmesiyle hesaplanır. İkili karşılaştırmalarda aynı talebe dayanan farklar kullanılır. Düşük istenen metriklerde yüzde `100 × (referans − aday) / referans`, yüksek istenenlerde `100 × (aday − referans) / referans` olur. Sıfır referansta yalnız mutlak fark raporlanır. %95 aralıkları yaklaşık Student t aralıklarıdır. Anlamlılık testi kullanılmaz.

Başarısız koşular ayrı saklanır. Ölçülemeyen değerler boş kalır. Koşu sonunda bekleme süresi sansürlenir. Girişi henüz gelmemiş planlı araçlar, girişte bekleyenler ve ağda aktif olanlar ayrılır.
