"""Export auditable evaluation tables, compact research records and a Turkish report."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from experiments.final_analysis import METRICS, PERSON
from experiments.final_evaluation import SCENARIOS
from experiments.provenance import collect
from experiments.store import ResultStore, write_rows
from experiments.v2_analysis import AMBULANCE, CORE, DEMAND, FLOW, MAX, OVER, P95, PEOPLE, VEHICLE, compare, main_panel, priority_summary
from experiments.v2_release import PANEL, V1
from experiments.v2_study import WORK, study_deadline

NAMES = ("Fixed-Time", "Density-Based", "Standard DQN V1", "Human-Centric V1", "Yaklaşım baskısı", "V2 adayı")
STAGES = ("v2-a-screen", "v2-a-tune", "v2-learned-references", "v2-c-multi-seed", "v2-d-fixed-validation",
          "v2-d-learned-validation", "v2-f-ablation", "v2-f-resilience-600", "v2-f-resilience-900")


def num(number, decimals=2, sign=False):
    if number is None:
        return "—"
    if abs(number) < .5 * 10 ** -decimals:
        number = 0.0
    return (f"{number:+.{decimals}f}" if sign and number != 0 else f"{number:.{decimals}f}").replace(".", ",")


def mdtable(headers, lines):
    return "\n".join("| " + " | ".join(items) + " |" for items in (headers, ["---"] * len(headers), *lines)) + "\n"


def summary_row(results, controller, metrics):
    return [num(results[m]["rows"][controller]["mean"]) for m in metrics]


def archive_research():
    path = PANEL.parent / "v2-research"
    store = ResultStore(path)
    groups = tuple(dict.fromkeys([*STAGES, *(p.name for p in WORK.glob("v2_learned_*-development") if p.is_dir())]))
    info, data = [], []
    for group in groups:
        runs = ResultStore(WORK / group).latest()
        if not runs:
            continue
        info.append({"group": group, "records": len(runs), "statuses": dict(Counter(r["status"] for r in runs)),
                     "cpu_wall_s": round(sum(r["wall_clock_s"] for r in runs), 2)})
        for r in runs:
            row = {key: r.get(key) for key in ("experiment_id", "controller_id", "scenario_id", "seed", "status",
                                              "training_seed", "duration_s", "ambulance_priority", "model_sha256",
                                              "demand_fingerprint", "route_file_sha256", "wall_clock_s", "error")}
            row["group"] = group
            if r["metrics"] is not None:
                for key in CORE:
                    k1, k2 = key.split(".")
                    row[key] = r["metrics"][k1].get(k2)
            data.append(row)
    store.write_json("groups.json", info)
    write_rows(path / "experiments.csv", data)
    environment = collect()
    environment.pop("python_executable", None)
    store.write_json("environment.json", {**environment,
                     "device": "cpu", "packages": {name: version(name) for name in (
                         "torch", "stable-baselines3", "gymnasium", "numpy", "eclipse-sumo", "traci",
                     )}})
    training = []
    for folder in sorted((WORK / "models").iterdir()):
        filepath = folder / "training.json"
        if not filepath.is_file():
            continue
        logged = json.loads(filepath.read_text())
        card = json.loads((folder / "model_card.json").read_text())
        training.append({"identity": folder.name, "wall_seconds": logged["elapsed_s"],
                         "peak_rss_native": logged["peak_rss_native"], "steps": card["training"]["steps"],
                         "recipe": logged["recipe"], "model_sha256": card["training"]["model_sha256"],
                         "episode_count": len(logged["episodes"])})
    store.write_json("training.json", training)
    for group in info:
        folder = path / group["group"]
        folder.mkdir(exist_ok=True)
        count = group["records"]
        failures = group["statuses"].get("failed", 0)
        (folder / "experiment_notes.md").write_text(
            f"# {group['group']}\n\n{count - failures}/{count} koşu başarılı. "
            f"Toplam koşu duvar süresi {num(group['cpu_wall_s'])} s. Seed, talep özeti, model hash’i ve hata kaydı "
            "üst dizindeki deney CSV’sinde bulunur. Eğitim koşulları ve model seçimi ayrı tablolardadır.\n\n"
            "[Deney CSV](../experiments.csv) · [Eğitim kayıtları](../training.json) · "
            "[Araştırma planı](../../../../docs/v2_research_plan.md)\n",
            encoding="utf-8",
        )
    return info, training


def main():
    records = ResultStore(PANEL).latest()
    freeze = json.loads((PANEL / "pretest_lock.json").read_text())
    check = json.loads((PANEL / "verification.json").read_text())
    selection = json.loads((PANEL / "selection.json").read_text())
    groups, training = archive_research()
    controls = tuple(freeze["controllers"])
    candidate, pressure = freeze["candidate"], freeze["pressure_reference"]
    main = main_panel(records)
    values = {m: compare(main, controls, m, V1) for m in CORE}
    misses = check["final_criteria"][candidate]["excluded_for"]
    duration = datetime.fromisoformat(records[-1]["finished_at"]) - datetime.fromisoformat(records[0]["started_at"])
    run_hours = (datetime.fromisoformat(records[-1]["finished_at"]).timestamp()
                 - (study_deadline() - 6 * 3600)) / 3600
    safety = sum((r["metrics"] or {}).get("scientific", {}).get("signal_safety_violations", 0)
                 for r in records if r["status"] == "success")
    braking = sum((r["metrics"] or {}).get("scientific", {}).get("sumo_emergency_braking_warnings", 0)
                  for r in records if r["status"] == "success")
    status = "V2 öneri koşullarını karşıladı." if check["candidate_qualified"] else "Human-Centric V1 önerilen model olarak kaldı."
    out = [
        "# TrafficMind V2 · Nihai araştırma raporu", "",
        f"**{status}** Aday `{candidate}`, öğrenmeyen en güçlü referans `{pressure}`. "
        f"{sum(r['status'] == 'success' for r in records)}/{len(records)} bağımsız koşu başarılı. "
        f"Nihai panel duvar süresi {duration.total_seconds():.0f} s. "
        f"Başlangıç envanterinden son koşuya ilk tur {num(run_hours)} saat sürdü. "
        f"Seçim `4016–4019` trafiğinde yapıldı. `6000–6019` açılmadan önce ağırlık ve konfigürasyon hash’leri kilitlendi.", "",
        "## Başlıca sonuçlar", "",
        mdtable(["Algoritma", "Kişi (s/kişi)", "Araç (s/araç)", "Giriş dahil (s/kişi)", "P95 (s)",
                 "Ort. maks. (s)", ">90 s (%)", "Araç geçişi", "Yolcu geçişi"], [
            [name, *summary_row(values, c, (PERSON, VEHICLE, DEMAND, P95, MAX, OVER, FLOW, PEOPLE))]
            for name, c in zip(NAMES, controls)]),
        "### Eşleşmiş değişim ve belirsizlik", "",
    ]
    pct = {
        c: {m: compare(main, (c, candidate), m, c)["rows"][candidate] for m in CORE}
        for c in controls[:-1]
    }
    out += [mdtable(["Metrik", *NAMES[:-1]], [
        [METRICS[m][0], *[
            num(pct[c][m]["improvement_pct"], sign=True) + "%" if pct[c][m]["improvement_pct"] is not None else "—"
            for c in controls[:-1]
        ]] for m in (PERSON, DEMAND, VEHICLE, P95, MAX, OVER, FLOW, PEOPLE)
    ]), mdtable(["Referans", "V2 − referans kişi beklemesi", "%95 bootstrap aralığı"], [
        [n, num(pct[c][PERSON]["difference"]["mean"]),
         " – ".join(num(x) for x in pct[c][PERSON]["difference"]["ci95"] or [])]
        for n, c in zip(NAMES, controls[:-1])
    ]),
    "Seed’ler senaryolar arasında aynı ağırlıktadır. Eşleşme için talep parmak izi ve rota SHA-256 aynı olmalıdır. "
    "Yüzde işareti iyi yönü izler. Her güven aralığı trafik seed’ine dayanır. Bir araç bağımsız deney birimi sayılmaz. "
    "Aralıklar 1.000 tekrar ve sabit bootstrap RNG’si kullanır. Çoklu keşifsel karşılaştırmalar için anlamlılık ilan edilmedi.", "",
    "## Beş senaryo · kişi beklemesi", "",
    mdtable(["Senaryo", *NAMES], [
        [s, *[num(case["rows"][c]["mean"]) for c in controls]]
        for s in SCENARIOS
        for case in [compare([r for r in main if r["scenario_id"] == s], controls, PERSON, V1)]
    ]),
    "## Ambulans, fairness ve tamamlanmamış talep", "",
    mdtable(["Denetleyici", "Ambulans s kapalı", "Ambulans s açık", "Kişi s/kişi kapalı", "Kişi s/kişi açık",
             "Adalet müdahalesi/ana koşu", "Tamamlanmamış araç/ana koşu"], [
        [n, *[num(data[k]["mean"]) for data in (priority_summary(records, c, AMBULANCE),
                                               priority_summary(records, c, PERSON)) for k in ("off", "on")],
         *summary_row(values, c, ("scientific.fairness_interventions", "scientific.unfinished_due_vehicles"))]
        for n, c in zip(NAMES, controls)]),
    "Girişte bekleyen ve ağda kalan, zamanı gelmiş araçlar ayrı tutuldu. Bekleme 300 s kesiminde sağdan sansürlüdür. "
    f"Hard guard kümülatif beklemeye üst sınır garantisi vermez. Başarılı nihai koşularda {safety} sinyal güvenliği ihlali "
    f"ve {braking} SUMO acil frenleme uyarısı kaydedildi. Bu iki sayaç ayrı tutuldu.", "",
    "## Kabul ölçütleri ve hedefler", "",
    f"Geliştirme sonrası ayrı doğrulamada aday kabulü **{'evet' if selection['candidate_validation_passed'] else 'hayır'}**. "
    f"Nihai panelde karşılanmayan kriterler **{', '.join(misses) if misses else 'yok'}**. "
    f"Yayımlanan öneri `{check['recommendation']}`. Aday sonucu görüldükten sonra başka ağırlık seçilmedi.", "",
    mdtable(["Araştırma hedefi", "Ölçülen kişi kazanımı", "Hedef alt sınırına erişim"], [
        [f"{name} karşısında ≥ %{target}", num(pct[c][PERSON]["improvement_pct"], sign=True) + "%",
         "Evet" if pct[c][PERSON]["improvement_pct"] >= target else "Hayır"]
        for c, name, target in zip(controls, NAMES, (35, 10, 15))
    ]),
    "## Pilotlar, üç ajan seed’i ve CPU maliyeti", "",
    ]
    elapsed = {r["identity"]: r["wall_seconds"] for r in training}
    trials = selection["pilot_trials"]
    out += [mdtable(["Pilot", "Kişi skoru", "Araç P95", "Duvar süresi (s)", "Geçemediği eşikler"], [
        [name, num(v["person_score"]), num(v["metrics"][P95]), num(elapsed.get(name)),
         ", ".join(v["excluded_for"]) or "—"]
        for name, v in trials.items()
    ]), f"Seçilen eğitim ailesi **{selection['pilot_family']}**, her seed için **{selection['training_budget']}** karar.",
    "", mdtable(["Ajan ve checkpoint", "Kişi skoru", "Araç P95", "Geçen araç", "Kabul"], [
        [name, num(v["person_score"]), num(v["metrics"][P95]), num(v["metrics"][FLOW]),
         "Evet" if v["eligible"] else "Hayır"]
        for name, v in selection["replica_trials"].items()
    ]), f"Kayıtlı eğitim işçi duvar sürelerinin toplamı **{num(sum(elapsed.values()) / 60)} dakika**. "
          "macOS süreç tepe RSS değerleri yerel bayt cinsinden çevre kayıtlarına yazıldı. Paralel yürüyen süreler duvar takvimine "
          "bire bir eklenmez.", "", "## Ablation ve uzun süreli çalışma", ""]
    for group in STAGES[-3:]:
        group_rows = ResultStore(WORK / group).latest()
        ids = tuple(dict.fromkeys(r["controller_id"] for r in group_rows))
        out += [f"### {group}", "", mdtable(["Kontrolcü", "Kişi s", "Giriş dahil s", "Araç P95", "Geçen araç"], [
            [c, *summary_row(t, c, (PERSON, DEMAND, P95, FLOW))]
            for t in [{m: compare(group_rows, ids, m, V1) for m in (PERSON, DEMAND, P95, FLOW)}] for c in ids
        ])]
    out += ["## Deney kayıtları", "", mdtable(["Grup", "Koşu", "Başarılı", "Başarısız", "Koşu duvar süresi toplamı (s)"], [
        [g["group"], str(g["records"]), str(g["statuses"].get("success", 0)), str(g["statuses"].get("failed", 0)),
         num(g["cpu_wall_s"])] for g in groups
    ]), "## Yorum ve sınırlamalar", "",
    "Tek sentetik kavşak, araç doluluğu varsayımları, sonlu bölüm süresi ve sınırlı ajan seed’i genellemeyi sınırlar. "
    "Güvenlik sayaçları bu simülasyondaki gözlemdir. Gerçek şehir uygulaması için akış ve toplu taşıma kalibrasyonu, "
    "çok kavşaklı değerlendirme ve yetkili bir saha güvenlik süreci gerekir.", "",
    "[Ham sonuç](../experiments/published/v2-final-v1/runs.jsonl) · [CSV](../experiments/published/v2-final-v1/results.csv) "
    "· [Kilit ve hash](../experiments/published/v2-final-v1/pretest_lock.json) · [Araştırma kayıtları](../experiments/published/v2-research/experiments.csv) "
    "· [Grafikler](assets/v2-genel-ve-guven-araliklari.svg)", ""]
    Path("docs/v2_final_results.md").write_text("\n".join(out), encoding="utf-8")
    print(check["candidate"], check["candidate_qualified"], len(records), duration)


if __name__ == "__main__":
    main()
