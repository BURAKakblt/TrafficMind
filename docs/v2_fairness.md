# TrafficMind V2 araç düzeyinde fairness

V1 faz sayacı aynen korunur. Opt-in araç guard’ı, gerçek SUMO duruşu ve metrik toplayıcısındaki kümülatif beklemeyi okur. Grup düzeyinde araç, yolcu, duran araç, kümülatif maksimum, kesintisiz maksimum, nearest-rank P95, 60/90/120 s üzeri araç sayıları ve araç yaş ağırlığının toplamı hesaplanır. Son hizmet, yaklaşım baskısında yeşil gelene kadar işleyen kırmızı kuyruk süresiyle izlenir. Kuyruk hizmeti yaklaşım üzerindeki konumla yaklaşık olarak değerlendirilir. Bu özellik gelecekteki çıkış kapasitesini ölçmez.

Karşı yönde bekleyen bir araç eşik üstündeyse, karşı yönün en yaşlı duran aracı aktif yöndekinden en az 12 s fazla beklediyse, 12 s asgari hizmet tamamlandıysa ve önceki müdahalenin üzerinden 15 s geçtiyse guard güvenli faz isteği oluşturabilir. Önerilen politika zaten hedef fazı istemişse yeni bir müdahale sayılmaz. Sarı veya tüm-kırmızı sürerken guard devreye girmez. Ambulans kontrolü önceliklidir. Ölçümler araç başına bekleme üst sınırı taahhüt etmez.

Yaş ağırlıklı yaklaşım baskısı durmakta olan araçları kümülatif beklemeyle daha yüksek skorlar. Dinamik kapı, karşı grubun yaşını aktif grubun yaşıyla karşılaştırır. Tail-risk eğitim kolu, eşik üstü maliyeti daha yüksek katsayıyla tartar. Yaklaşım baskısı ayrıca 55 s kesintisiz kırmızı kuyrukta hizmet istemi verir. Bu kollar V1 politikasını değiştirmek yerine bağımsız kimliklerle değerlendirilir.

| Geliştirme kolu | Kişi s | Araç P95 s | Geçen araç | Müdahale/koşu |
|---|---:|---:|---:|---:|
| V1 | 15,64 | 51,28 | 146,35 | 0,00 |
| Guard 60 s | 16,08 | 50,53 | 145,90 | 0,70 |
| Guard 75 s | 15,87 | 50,77 | 145,85 | 0,65 |
| Guard 90 s | 15,71 | 51,12 | 146,25 | 0,25 |

Bu 4000–4003 geliştirme sonuçlarında tek başına araç guard’ı kişi skorunu iyileştirmedi. P95 kazanımı sınırlıydı. [Kök neden analizi](v2_root_cause_analysis.md) · [Denetleyici kodu](../simulation/controllers/research_v2.py)
