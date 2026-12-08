import { Badge } from "../components/common/Badge";
import { Card } from "../components/common/Card";
import type { Catalog } from "../hooks/useCatalog";
import { formatParam, unavailableText } from "../utils/controllers";

/** Explanations of the four control modes; availability always comes from GET /api/controllers. */
const ALGORITHMS: { id: string; title: string; focus: string; text: string }[] = [
  {
    id: "fixed_time",
    title: "Fixed-Time (sabit zamanlı)",
    focus: "Referans",
    text:
      "Kuzey–güney ve doğu–batı yönleri sırayla sabit süre (varsayılan 30 s) yeşil alır; trafik ve yolcu sayısını dikkate almaz. " +
      "Varsayılan ayarlarla SUMO'nun sabit programıyla aynı 72 saniyelik döngüyü üretir ve deneylerde karşılaştırma referansıdır.",
  },
  {
    id: "density_based",
    title: "Density-Based (yoğunluk tabanlı)",
    focus: "Araç odaklı",
    text:
      "Her 5 saniyede bir faz grubu için kuyruk ve hareketli araç sayısından bir skor hesaplar ve gerektiğinde yeşili daha yoğun gruba verir. " +
      "Minimum/maksimum yeşil, histerezis ve en uzun kırmızı (adalet) kuralları vardır. Yolcu sayısını kullanmaz.",
  },
  {
    id: "standard_dqn",
    title: "Standard DQN",
    focus: "Araç odaklı RL",
    text:
      "Pekiştirmeli öğrenme ajanı; araç odaklı 36 özellikli standard_v1 gözlemiyle karar verir. " +
      "Aksiyonlar (koru, KG yeşili, DB yeşili) her algoritmada olduğu gibi güvenlik katmanından geçer.",
  },
  {
    id: "human_centric_dqn",
    title: "Human-Centric DQN",
    focus: "İnsan odaklı RL",
    text:
      "Aynı DQN yapısı, human_centric_v1 gözlemine eklenen 8 yolcu özelliğiyle araçtaki kişi sayısını görür. " +
      "Amaç araç sayısını değil, kavşakta bekleyen insanların toplam süresini azaltmaktır.",
  },
];

const TECHNOLOGIES = [
  ["Simülasyon", "Eclipse SUMO 1.29, TraCI, sumolib"],
  ["Backend", "Python 3.12, FastAPI, Uvicorn, Pydantic, WebSocket"],
  ["Analiz", "NumPy, Pandas; B07 metrik ve çoklu seed deney sistemi"],
  ["Frontend", "React, TypeScript, Vite, Recharts, CSS; SVG kavşak çizimi"],
  ["Test", "Pytest, FastAPI TestClient"],
];

const ASSUMPTIONS = [
  "Tek, dört kollu, sinyalize bir kavşak modellenir (ağ 400 × 400 m, şerit genişliği 3,2 m).",
  "Araç başına yolcu sayısı bir simülasyon varsayımıdır: otomobil 1, otobüs 40, ambulans 2 (arayüzden değiştirilebilir).",
  "Hızı 0,1 m/s altındaki araç “bekliyor” sayılır (SUMO eşiği); bekleme her adımda birikimli olarak toplanır.",
  "Adım süresi 1 s'dir. Oynatma hızı yalnızca gerçek zamanlı gösterimi değiştirir, fizik ve metrikler değişmez.",
  "Koşu sonunda ağda kalan araçların beklemesi o ana kadar birikendir (sağdan sansürlü); kısa koşularda ortalama düşük kalabilir.",
  "Adalet eşiği 90 s'dir; ölçülmüş bir tolerans değil, bir varsayımdır.",
  "CO₂, SUMO'nun varsayılan emisyon sınıflarıyla yapılan bir tahmindir; otobüs ve ambulans için kalibre edilmemiştir.",
  "Sarı (4 s) ve tüm yönler kırmızı (2 s) güvenlik aralıkları ile çakışma kuralları her algoritma için zorunludur.",
];

const LIMITATIONS = [
  "Aynı anda tek simülasyon çalışır; kimlik doğrulama yoktur, sistem yerel kullanım içindir.",
  "Canlı akış saniyede en fazla 10 kare gönderir; yüksek hızlarda aradaki adımlar akışta görünmez ama metriklere dahildir.",
  "DQN modları, eğitilmiş model backend'e kaydedilene kadar kullanılamaz.",
  "Arayüz deney sonuçlarını yalnızca okur; yeni deneyler komut satırından çalıştırılır.",
  "Az sayıda seed ile elde edilen farklar genel başarı kanıtı değildir.",
];

export function AboutPage({ catalog }: { catalog: Catalog }) {
  const controllers = catalog.controllers.data ?? [];
  return (
    <div className="page page--about">
      <Card title="TrafficMind'in amacı">
        <p className="lead">
          TrafficMind, trafik ışıklarını yalnızca araç sayısına göre değil, <strong>araçların içindeki insan sayısına</strong> ve
          insanların <strong>toplam bekleme süresine</strong> göre değerlendiren bir akıllı trafik yönetimi projesidir. SUMO ile
          modellenen gerçek bir kavşakta klasik algoritmalar ile pekiştirmeli öğrenme (DQN) yaklaşımları aynı koşullarda ve aynı
          metriklerle karşılaştırılır.
        </p>
      </Card>

      <div className="two-col">
        <Card title="İnsan merkezli yaklaşım">
          <p>
            40 yolculu bir otobüsün 30 saniye beklemesi 1 200 kişi·saniye, tek kişilik bir otomobilin aynı beklemesi 30 kişi·saniye kayıptır.
            Araç odaklı yöntemler ikisini eşit sayar; TrafficMind ise birincil ölçüt olarak <strong>insan beklemesini</strong> kullanır:
          </p>
          <pre className="code">toplam insan beklemesi = Σ araçlar (yolcu sayısı × birikimli bekleme)</pre>
          <p>
            Bunun yanında adalet (P95 ve maksimum bekleme), kuyruk, geçiş, giriş gecikmesi ve ambulans önceliği birlikte izlenir; böylece bir
            yöntemin insan beklemesini azaltırken tek bir yönü aşırı bekletmesi veya araçları ağa almaması gizlenmez.
          </p>
        </Card>
        <Card title="Kullanılan teknolojiler">
          <dl className="tech-list">
            {TECHNOLOGIES.map(([k, v]) => (
              <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
            ))}
          </dl>
        </Card>
      </div>

      <Card title="Dört kontrol algoritması" subtitle="Kullanılabilirlik durumu backend'den (GET /api/controllers) canlı okunur.">
        <div className="algo-grid">
          {ALGORITHMS.map((a) => {
            const info = controllers.find((c) => c.controller_id === a.id);
            return (
              <article key={a.id} className={`algo ${info && !info.available ? "is-unavailable" : ""}`}>
                <header className="algo__head">
                  <h3>{a.title}</h3>
                  {info ? (info.available ? <Badge tone="ok">Kullanılabilir</Badge> : <Badge tone="muted">Henüz kullanılamaz</Badge>) : <Badge tone="muted">Bilinmiyor</Badge>}
                </header>
                <div className="algo__focus">{a.focus}</div>
                <p>{a.text}</p>
                {info && !info.available && <p className="algo__reason">{unavailableText(info)}</p>}
                {info && Object.keys(info.parameters).length > 0 && (
                  <div className="param-list">
                    {Object.entries(info.parameters).map(([k, v]) => (
                      <span key={k} className="param"><code>{k}</code> {formatParam(v)}</span>
                    ))}
                  </div>
                )}
              </article>
            );
          })}
        </div>
        {controllers
          .filter((c) => !ALGORITHMS.some((a) => a.id === c.controller_id))
          .map((c) => (
            <p key={c.controller_id} className="muted small">Ek kayıtlı algoritma: <strong>{c.display_name}</strong> — {c.description}</p>
          ))}
      </Card>

      <div className="two-col">
        <Card title="Simülasyon varsayımları">
          <ul className="bullets">{ASSUMPTIONS.map((t) => <li key={t}>{t}</li>)}</ul>
        </Card>
        <Card title="Sınırlamalar">
          <ul className="bullets">{LIMITATIONS.map((t) => <li key={t}>{t}</li>)}</ul>
        </Card>
      </div>
    </div>
  );
}
