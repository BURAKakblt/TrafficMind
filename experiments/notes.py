"""Generate experiment_notes.md for a group from its stored records."""

from __future__ import annotations

from typing import Any

TABLE_METRICS = (
    ("waiting.mean_vehicle_waiting_s", "Ort. araç bekl. (s)"),
    ("waiting.mean_person_waiting_s", "Ort. insan bekl. (s)"),
    ("waiting.total_person_waiting_s", "Top. insan bekl. (kişi·s)"),
    ("fairness.p95_vehicle_waiting_s", "P95 araç bekl. (s)"),
    ("fairness.max_vehicle_waiting_s", "Maks. araç bekl. (s)"),
    ("queue.mean_queue_vehicles", "Ort. kuyruk (araç)"),
    ("throughput.crossed_vehicles", "Geçen araç"),
    ("throughput.crossed_passengers", "Geçen yolcu"),
    ("demand.not_departed_vehicles", "Giremeyen araç"),
    ("demand.mean_demand_delay_person_s", "Talep bazlı insan gecikmesi (s)"),
)
PAIRED_METRICS = (
    "waiting.mean_vehicle_waiting_s",
    "waiting.mean_person_waiting_s",
    "fairness.p95_vehicle_waiting_s",
    "fairness.max_vehicle_waiting_s",
    "queue.mean_queue_vehicles",
    "throughput.crossed_vehicles",
    "throughput.crossed_passengers",
    "demand.mean_demand_delay_person_s",
    "emissions.co2_g",
)
LIMITATIONS = """\
- Bu grup altyapı doğrulaması ve ön değerlendirme içindir; nihai akademik
  karşılaştırma Sude'nin modelleri entegre edildikten sonra yapılacaktır.
- Seed sayısı azdır; ortalama ve standart sapmalar kesin bir üstünlük kanıtı
  değildir. Sonuçlar tek bir kavşak geometrisi ve sabit sinyal programı
  fazları için geçerlidir.
- Geliş oranları, otobüs oranları ve yolcu sayıları (otomobil 1, otobüs 40,
  ambulans 2) simülasyon varsayımıdır; gerçek şehir ölçümü değildir. 90 s
  bekleme eşiği de bir simülasyon varsayımıdır.
- Bekleme ortalamaları, simülasyon sonunda ağda kalan araçların o ana kadar
  biriken beklemesini içerir (sağdan sansürlü); kısa sürelerde bu etki
  büyüktür. Giriş yapamayan araçların gecikmesi ayrı raporlanır.
- CO₂, SUMO'nun her vType için varsayılan emisyon sınıfıyla yaptığı bir
  tahmindir; otobüsler için kalibre edilmemiştir.
- Ayrıntılı formüller: docs/metrics.md."""


def _fmt(stats: dict[str, Any]) -> str:
    if not stats or stats.get("mean") is None:
        return "–"
    mean = f"{stats['mean']:.1f}"
    return f"{mean} ± {stats['std']:.1f}" if stats.get("std") is not None else mean


def _label(group: dict[str, Any]) -> str:
    return group["controller_id"] + (" + ambulans önceliği" if group["ambulance_priority"] else "")


def render(group_info: dict[str, Any], records: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    succeeded = [r for r in records if r["status"] == "success"]
    first = succeeded[0] if succeeded else (records[0] if records else {})
    environment = first.get("environment", {})
    git = environment.get("git", {})
    lines = [
        f"# Deney notları – {group_info['group_id']}",
        "",
        "> Bu dosya `experiments.run_experiments` tarafından kayıtlı sonuçlardan otomatik üretilir.",
        "> Altyapı doğrulaması ve ön değerlendirmedir; tek seed'li veya az seed'li sonuçlar genel başarı kanıtı değildir.",
        "",
        "## Çalıştırma",
        "",
        f"- Grup oluşturma: {group_info.get('created_at')}",
        f"- Kayıtlı deney: {len(records)} (başarılı {len(succeeded)}, başarısız {len(records) - len(succeeded)})",
        "- Komutlar:",
        *[f"  - `{inv['command']}` ({inv['at']})" for inv in group_info.get("invocations", [])],
        "",
        "## Parametreler",
        "",
        f"- Senaryolar: {', '.join(sorted({r['scenario_id'] for r in records}))}",
        f"- Controller'lar: {', '.join(sorted({r['controller_id'] for r in records}))}",
        f"- Seed'ler: {', '.join(map(str, sorted({r['seed'] for r in records})))}",
        f"- Süre: {', '.join(f'{d:g} s' for d in sorted({r['duration_s'] for r in records}))}",
        f"- Ambulans önceliği: {', '.join(sorted({'açık' if r['ambulance_priority'] else 'kapalı' for r in records}))}",
        f"- Yolcu varsayımları: {first.get('passenger_assumptions')}",
        f"- Bekleme eşiği: {(first.get('metrics_config') or {}).get('waiting_threshold_s')} s (simülasyon varsayımı)",
    ]
    controller_params = {r["controller_id"]: r.get("controller_parameters") for r in succeeded}
    lines += [f"- `{cid}` parametreleri: `{params}`" for cid, params in sorted(controller_params.items())]
    lines += [
        "",
        "## Ortam",
        "",
        f"- Python {environment.get('python')}, {environment.get('sumo')}",
        f"- Platform: {environment.get('platform')}",
        f"- Git commit: `{git.get('commit')}`, çalışma ağacı temiz: {None if git.get('dirty') is None else not git.get('dirty')}",
        "",
        "## Trafik talebi tutarlılığı",
        "",
    ]
    consistency = summary["demand_consistency"]
    good = [c for c in consistency if c["consistent"] is True]
    bad = [c for c in consistency if c["consistent"] is False]
    unknown = [c for c in consistency if c["consistent"] is None]
    lines.append(
        f"- {len(good)}/{len(consistency)} senaryo-seed çiftinde tüm koşular aynı "
        "fingerprint ve rota dosyası hash'ini kullandı."
    )
    lines += [f"  - Tutarsız: {c['scenario_id']} seed {c['seed']}: {c['fingerprints']}" for c in bad]
    lines += [f"  - Belirlenemedi (talep üretilemedi): {c['scenario_id']} seed {c['seed']}" for c in unknown]

    lines += ["", "## Sonuçlar (ortalama ± standart sapma, başarılı koşular)", ""]
    for scenario in sorted({g["scenario_id"] for g in summary["groups"]}):
        groups = [g for g in summary["groups"] if g["scenario_id"] == scenario]
        lines += [f"### {scenario}", "", "| Controller | n | " + " | ".join(label for _, label in TABLE_METRICS) + " |",
                  "|---|---|" + "---|" * len(TABLE_METRICS)]
        for group in groups:
            cells = [_fmt(group["metrics"].get(path, {})) for path, _ in TABLE_METRICS]
            lines.append(f"| {_label(group)} | {group['n_success']} | " + " | ".join(cells) + " |")
        lines.append("")

    reference = summary["reference_controller"]
    lines += [f"## `{reference}` referansına göre eşleştirilmiş fark (aynı seed)", "",
              "Pozitif iyileşme her metrikte daha iyi anlamına gelir (bekleme için daha düşük, "
              "geçen araç için daha yüksek). `iyi/kötü/eşit` seed sayılarıdır.", "",
              "| Senaryo | Controller | Metrik | Ort. iyileşme % | iyi/kötü/eşit |", "|---|---|---|---|---|"]
    for pair in summary["paired"]:
        if pair["metric"] in PAIRED_METRICS:
            improvement = "–" if pair["mean_improvement_pct"] is None else f"{pair['mean_improvement_pct']:+.1f}"
            lines.append(
                f"| {pair['scenario_id']} | {pair['controller_id']}{' + amb' if pair['ambulance_priority'] else ''} "
                f"| {pair['metric']} | {improvement} | {pair['better']}/{pair['worse']}/{pair['ties']} |"
            )

    lines += ["", "## Araç bekleme süresi ile insan bekleme süresi", ""]
    lines += _vehicle_vs_person(summary)

    lines += ["", "## Başarısız deneyler", ""]
    lines += [f"- `{f['experiment_id']}`: {f['type']}: {f['message']}" for f in summary["failed"]] or ["- Yok."]
    lines += ["", "## Sınırlamalar", "", LIMITATIONS, ""]
    return "\n".join(lines)


def _vehicle_vs_person(summary: dict[str, Any]) -> list[str]:
    pairs = {
        (p["scenario_id"], p["controller_id"], p["ambulance_priority"], p["metric"]): p for p in summary["paired"]
    }
    lines = ["| Senaryo | Controller | Araç bekl. iyileşme % | İnsan bekl. iyileşme % | Fark (puan) |",
             "|---|---|---|---|---|"]
    for (scenario, controller, priority, metric), vehicle in sorted(pairs.items(), key=str):
        if metric != "waiting.mean_vehicle_waiting_s":
            continue
        person = pairs.get((scenario, controller, priority, "waiting.mean_person_waiting_s"))
        v, p = vehicle["mean_improvement_pct"], person and person["mean_improvement_pct"]
        gap = "–" if v is None or p is None else f"{p - v:+.1f}"
        fmt = lambda x: "–" if x is None else f"{x:+.1f}"
        lines.append(f"| {scenario} | {controller}{' + amb' if priority else ''} | {fmt(v)} | {fmt(p)} | {gap} |")
    lines.append("")
    lines.append("Negatif fark, algoritmanın insanlar için araçlara göre daha az iyileşme sağladığını gösterir "
                 "(ör. otobüs yolcularının daha uzun beklemesi).")
    return lines
