# TrafficMind

**İnsan Merkezli Uyarlanabilir Trafik Yönetimi**

TrafficMind, canlı bir SUMO kavşağında altı trafik sinyal denetleyicisini aynı trafik taleplerinde karşılaştırır. Araç ve kişi beklemesini birlikte ölçerek otomobille dolu bir otobüsün gecikmesi arasındaki farkı görünür kılar.

[English](README.md) · [Türkçe](README_TR.md)

![TrafficMind canlı kavşak, yolcu metrikleri ve kontrol paneli](docs/assets/release-dashboard.png)

![Python 3.12, Eclipse SUMO 1.29, PyTorch CPU, FastAPI REST ve WebSocket, React ve TypeScript](docs/assets/technology-badges.svg)

## Proje ve yöntem

| Denetleyici | Karar yaklaşımı |
| --- | --- |
| Fixed-Time | Sabit süreyle iki yeşil fazı sırayla çalıştırır. |
| Density-Based | Araç kuyruğu ve yaklaşım yoğunluğuna göre faz seçer. Yeşil süre sınırlarını ve en uzun kırmızı kuralını kullanır. |
| Standard DQN | 36 araç odaklı özellikle ağ içindeki ve girişteki araç beklemesini azaltmayı öğrenir. |
| **Human-Centric DQN V1** | 44 özellikle yolcu beklemesini azaltmayı öğrenir. Eğitimde yumuşak uç bekleme cezası ve çalıştırmada 90 s faz hizmeti müdahalesi kullanır. |
| Passenger-Aware Approach Pressure | Yolcu ve araç sayısını içeren kural tabanlı yaklaşım baskısı ve kırmızı kuyruk hizmet kuralı kullanır. |
| **Residual RL V2** | Human-Centric V1’in dondurulmuş CPU politikasını kullanır. Güçlü yaklaşım baskısı veya aktif yönde hizmet edilecek yakın aracın kalmaması, baskı faz isteğini öne çıkarabilir. Hibrit karar seçicisi deterministik bir kuraldır. |

React ve TypeScript arayüzü FastAPI’ye REST ve WebSocket ile bağlanır. Denetleyiciler TraCI üzerinden SUMO’yu sürer. İsteğe bağlı ambulans önceliği ve sarı/tüm-kırmızı güvenli geçişler ortak katmanlardır. DQN’lerde 64–64 gizli katman ve üç aksiyon bulunur. 90 s hizmet eşiğinden sonra da tekil araçlarda daha uzun beklemeler görülebilir. [Mimari diyagramları](README.md#system-architecture) · [Model kartları](docs/final_model_cards.md) · [V2 hibrit kontrol](docs/v2_hybrid_controller.md)

### İnsan merkezli ödül örneği

30 saniye bekleyen beş otomobilde toplam beş yolcu varsa maliyet **150 araç·s ve 150 kişi·s** olur. 40 yolculu tek otobüs aynı süre beklediğinde maliyet **30 araç·s ve 1.200 kişi·s** olur. Bu basitleştirilmiş örnek, yolcu katsayısının ödüle etkisini gösterir. DQN’in faz önerisi anlık gözleme bağlıdır. Uygulanacak fazı öncelik, adalet ve güvenlik kuralları da etkiler. [Ödül formülleri](docs/reward_design.md) · [Etkileşimli bölümün ekran görüntüsü](docs/assets/v2-about.png)

## Bilimsel sonuçlar

Tarihsel V1/S10 paneli **120/120 başarılı koşu** içerir. Dört denetleyici, beş senaryo, 42–46 trafik seed’leri ve 300 saniyelik süre kullanıldı. Ana panel 100, ek ambulans koşulları 20 koşudur. Human-Centric V1 kişi beklemesini Fixed-Time’a göre **%26,76**, Standard DQN’e göre **%6,26**, toplu taşıma senaryosunda Standard DQN’e göre **%36,72** düşürdü. Genel araç P95’i Standard DQN’e göre **%9,00 arttı**. [V1 akademik raporu](docs/final_project_report.md) · [V1 ham CSV](experiments/published/s10-final-v1/results.csv)

V2 bağımsız paneli **720/720 başarılı koşu** içerir. Altı denetleyici 6000–6019 seed’lerinde eşleşmiş trafik talepleriyle sınandı. Ana panel 600 koşudur ve 120 ek koşu ambulans önceliği karşılaştırmasına ayrılmıştır. V2’nin ayrı araştırma arşivinde **2.325 koşu** vardır. [V2 protokolü](docs/v2_final_experiment_protocol.md) · [Araştırma envanteri](experiments/published/v2-research/groups.json)

| Bağımsız ana panel | Kişi beklemesi (s/kişi) | Araç beklemesi (s/araç) | Araç P95 (s) | Geçen araç / kişi |
| --- | ---: | ---: | ---: | ---: |
| Fixed-Time | 19,40 | 20,00 | 60,90 | 143,39 / 602,67 |
| Density-Based | 14,23 | 14,28 | 41,21 | 146,29 / 608,70 |
| Standard DQN | 14,65 | 14,17 | 41,17 | 148,03 / 614,45 |
| **Human-Centric V1 · önerilen** | 13,06 | 16,32 | 46,86 | 145,79 / 619,63 |
| Yolcu duyarlı yaklaşım baskısı | 12,87 | 13,79 | **38,62** | 147,37 / 610,95 |
| **Residual RL V2 · araştırma adayı** | **12,84** | 15,70 | 43,79 | 145,45 / 616,27 |

Residual, bağımsız panelde V1’e göre kişi beklemesini **%1,69**, araç P95’ini **%6,55** azalttı. Her denetleyicinin 120 koşusu üzerinden 90 saniyeyi aşan araç sayısı **192’den 165’e** düştü. Kişi beklemesi farkının eşleşmiş %95 bootstrap aralığı **[−0,65, +0,16] s/kişi** ve sıfırı içeriyor. Yaklaşım baskısı daha düşük P95 ve daha yüksek araç geçişi sağladı. V1 dengesiz senaryoda Residual’dan daha düşük kişi beklemesi ölçtü. [V2 nihai raporu](docs/v2_final_results.md) · [V2 ham kayıtları](experiments/published/v2-final-v1/runs.jsonl)

**Human-Centric V1 önerilmeye devam ediyor.** Residual, önceden belirlenen araştırma doğrulamasında V1’e göre P95’i 49,43’ten 47,13 saniyeye düşürürken birleşik kişi skorunu 13,96’dan 14,58 s/kişiye çıkardı ve seçim ölçütünü geçemedi. Bağımsız panel, ağırlıklar ve yapılandırmalar kilitlendikten sonra açıldı. [Model seçimi](docs/v2_model_selection.md) · [Deney öncesi kilit](experiments/published/v2-final-v1/pretest_lock.json)

![Bağımsız V1/V2 panelinin genel sonuçları ve güven aralıkları](docs/assets/v2-genel-ve-guven-araliklari.svg)

[Uygulama galerisi](README.md#application-screenshots) · [V1 senaryoları](docs/assets/s10-scenarios.svg) · [V2 senaryo ve ambulans grafikleri](docs/assets/v2-senaryo-seed-ambulans.svg) · [Uç bekleme dağılımı](docs/assets/v2-dagilim-ablasyon-dayaniklilik.svg)

## Hızlı başlangıç

Python 3.12 ve Node.js 22 serisinden 22.18 veya üstünü kullanın. Aşağıdaki komutlar macOS ve Linux içindir. Kurulum ve canlı sistem macOS ARM64’te doğrulandı. Windows ve Linux çalışma zamanı bu teslimde denenmedi. [Windows komutları ve sorun giderme](docs/installation.md)

```bash
git clone --branch feature/rl https://github.com/BURAKakblt/TrafficMind.git
cd TrafficMind
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-rl.txt
TRAFFICMIND_CONTROLLER_MODULES=simulation.controllers.v2_registration \
  python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

İkinci terminalde proje kökünden frontend’i başlatın.

```bash
cd frontend
npm ci
npm run dev
```

`http://127.0.0.1:5173` adresinde **Canlı Simülasyon**, **Deney Sonuçları** ve **Proje Hakkında** sekmelerini açın. İki onaylı ZIP paketi CPU’ya yüklenir. Residual, Human-Centric V1 ağırlığını paylaşır. Yayımlanan deney kayıtları yeniden eğitim ve yeniden deney çalıştırmadan açılır.

## Test ve yeniden üretim

Proje kökünde etkin Python ortamıyla `python -m pytest -q`, `python -m pip check` ve `python -c "from experiments.final_evaluation import verify_models; print(verify_models())"` çalıştırın. Frontend için `npm --prefix frontend test`, `npm --prefix frontend run typecheck` ve `npm --prefix frontend run build` kullanın. [Test rehberi](docs/testing.md) · [V1 protokolü](docs/final_experiment_protocol.md) · [Deney arşivleri](experiments/published/)

Tek sentetik kavşak, varsayılan yolcu doluluğu, 300 saniyede kesilen beklemeler ve sınırlı sayıda eğitim seed’i sonuçların genellenebilirliğini sınırlar. İleri çalışma gerçek trafik kalibrasyonu, çok kavşaklı değerlendirme ve daha uzun ölçüm sürelerini kapsar.

## Katkıda bulunanlar

- **Selver Sude Özdemir** RL ortamını, ödül ve adalet tasarımını, DQN eğitimi ve entegrasyonunu ve arayüz güncellemelerini geliştirdi. [GitHub](https://github.com/SelverSudeOzdemir)
- **Burak Akbulut** SUMO simülasyonunu, klasik kontrolcüleri, ambulans önceliğini, metrik ve deney altyapısını, FastAPI/WebSocket servisini ve React arayüzünü geliştirdi. [GitHub](https://github.com/BURAKakblt)

## Belgeler

[Akademik proje raporu](docs/final_project_report.md) · [V2 araştırma raporu](docs/v2_final_results.md) · [Sunum rehberi](docs/presentation_guide.md) · [Canlı demo rehberi](docs/demo_guide.md)
