"""Advance the V2 study from completed pilots to an immutable final evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from experiments.final_analysis import PERSON
from experiments.final_evaluation import CONTROLLERS, PUBLISHED_ROOT, SCENARIOS, verify_models
from experiments.store import ResultStore, write_rows
from experiments.v2_analysis import CORE, MAX, compare, main_panel, priority_summary, summarize_candidates
from experiments.v2_study import FINAL, PRESSURES, WORK, make_controller, matrix, portable_parameters, run_matrix, study_deadline

GROUP = "v2-final-v1"
PANEL = PUBLISHED_ROOT / GROUP
V1 = "human_centric_dqn"
deadline = study_deadline


def archived(group):
    return ResultStore(WORK / group).latest()


def controller_hash(identity):
    controller = make_controller(identity)
    card = getattr(controller, "card", None)
    base = card.training.get("model_sha256") if card else None
    contract = json.dumps(controller.parameters(), sort_keys=True, ensure_ascii=False)
    return {"model_sha256": base, "config_sha256": hashlib.sha256(contract.encode()).hexdigest(),
            "parameters": portable_parameters(controller.parameters())}


def rank(trials):
    return sorted(trials, key=lambda candidate: (
        trials[candidate]["person_score"] is None, not trials[candidate]["eligible"],
        trials[candidate]["person_score"] if trials[candidate]["person_score"] is not None else float("inf"),
        trials[candidate]["metrics"][MAX] or 0,
    ))


def validation_references():
    group_a = archived("v2-a-screen")
    group_t = archived("v2-a-tune")
    screen_names = tuple(dict.fromkeys(r["controller_id"] for r in group_a if r["controller_id"] not in CONTROLLERS))
    tune_names = tuple(dict.fromkeys(r["controller_id"] for r in group_t if r["controller_id"] not in CONTROLLERS))
    screen = summarize_candidates(group_a, screen_names)
    tuning = summarize_candidates(group_t, tune_names)
    pressures = tuple(dict.fromkeys([
        *(c for c in rank(screen) if c in PRESSURES), *(c for c in rank(tuning) if c in PRESSURES),
    ]))
    hybrids_a = [c for c in rank(screen) if c not in PRESSURES][:3]
    hybrids_t = [c for c in rank(tuning) if c not in PRESSURES][:3]
    controls = tuple(dict.fromkeys((*CONTROLLERS, *pressures, *hybrids_a, *hybrids_t)))
    runs = run_matrix("v2-d-fixed-validation", matrix(controls, range(5000, 5008), variants=True), deadline=deadline())
    return runs, screen, tuning, pressures, tuple(dict.fromkeys((*hybrids_a, *hybrids_t)))


def assemble_research(*, promote=True):
    from dataclasses import replace

    from reinforcement_learning.training.v2_study import RECIPES, STEPS, train_one

    seeds = range(4010, 4013)
    ref = run_matrix("v2-learned-references", matrix(CONTROLLERS, seeds, variants=True), deadline=deadline())
    pilot_records, pilots = [], []
    for recipe in RECIPES.values():
        name = recipe.identity
        records = archived(f"{name}-development")
        if len(records) == 15:
            pilots.append(name)
            pilot_records.extend(records)
    if len(pilots) != len(RECIPES):
        raise ValueError(f"pilot matrix unfinished: {len(pilots)}/{len(RECIPES)}")
    trials = summarize_candidates(ref + pilot_records, pilots)
    winner = rank(trials)[0]
    name = re.fullmatch(r"v2_learned_(.*)_s\d+_t\d+", winner)[1]
    v1_score = summarize_candidates(ref, [V1])[V1]["person_score"]
    if trials[winner]["person_score"] is None:
        raise ValueError("no completed learned pilot")
    if promote and trials[winner]["person_score"] <= 1.05 * v1_score:
        budget = 50400
    else:
        budget = STEPS
    group = "v2-c-multi-seed"
    specs, runs = [], []
    for agent_seed in (7, 21, 42):
        recipe = replace(RECIPES[name], seed=agent_seed, steps=budget)
        candidate = train_one(recipe, deadline())
        specs.append(candidate)
        print(f"{candidate} complete", flush=True)
    auxiliary = ("v2_residual", "v2_pressure_person_flow", "v2_pressure_person_high",
                 "v2_pressure_passenger", "v2_hybrid_person_high")
    runs = run_matrix(group, matrix((*CONTROLLERS, *auxiliary, *specs), range(4016, 4020), variants=True),
                      deadline=deadline())
    candidate_trials = summarize_candidates(runs, specs)
    available = [spec for spec in specs if candidate_trials[spec]["person_score"] is not None]
    med = sorted(candidate_trials[spec]["person_score"] for spec in available)[len(available) // 2]
    plausible = [spec for spec in available if candidate_trials[spec]["eligible"]] or available
    chosen = min(plausible, key=lambda c: abs(candidate_trials[c]["person_score"] - med))
    development = summarize_candidates(runs, (*auxiliary, chosen))
    pressure = next(c for c in rank(development) if c in PRESSURES)
    candidate = next(c for c in rank(development) if c not in PRESSURES)

    fixed_runs, screen, tuning, pressures, hybrid_ids = validation_references()
    validation = fixed_runs + run_matrix("v2-d-learned-validation",
                                        matrix(specs, range(5000, 5008), variants=True), deadline=deadline())
    controls = tuple(dict.fromkeys((*CONTROLLERS, *pressures, *hybrid_ids, *specs)))
    checks = summarize_candidates(validation, controls)
    selection = {
        "group": GROUP, "pilot_trials": trials, "pilot_family": name, "training_budget": budget,
        "replica_trials": candidate_trials, "single_family_representative": chosen,
        "screen": screen, "tuning": tuning, "shared_development": development, "validation": checks,
        "candidate": candidate, "pressure_reference": pressure, "candidate_validation_passed": checks[candidate]["eligible"],
        "pilot_v1_score": v1_score,
    }
    ResultStore(WORK / "release").write_json("selection.json", selection)
    print("V2 frozen research candidate", candidate, "pressure", pressure, "passes", checks[candidate]["eligible"], flush=True)
    return selection


def finalize(selection):
    store = ResultStore(PANEL)
    candidate, pressure = selection["candidate"], selection["pressure_reference"]
    controls = (*CONTROLLERS, pressure, candidate)
    integrity = {"controllers": {c: controller_hash(c) for c in controls},
                 "v1_packages": verify_models(), "final_seed_range": [FINAL.start, FINAL.stop - 1],
                 "candidate": candidate, "pressure_reference": pressure,
                 "candidate_validation_passed": selection["candidate_validation_passed"]}
    protocol = Path("docs/v2_final_experiment_protocol.md")
    integrity["protocol_sha256"] = hashlib.sha256(protocol.read_bytes()).hexdigest()
    freeze = PANEL / "pretest_lock.json"
    if freeze.exists() and json.loads(freeze.read_text()) != integrity:
        raise ValueError("candidate, protocol or weights changed after final lock")
    if not freeze.exists():
        store.write_json(freeze.name, integrity)
        store.write_json("group.json", {"created_at": datetime.now(timezone.utc).isoformat(),
                                       "candidate": candidate, "pressure_reference": pressure})
    store.write_json("selection.json", selection)

    ablation = tuple(dict.fromkeys((
        V1, pressure, candidate, f"v2_nohard_{candidate}", "v2_shield_75", "v2_residual",
        "v2_learned_person_v1_s7_t10080", "v2_learned_mixed_v1_s7_t10080", "v2_learned_mixed_v3_s7_t10080",
        "v2_learned_dynamic_s7_t10080", selection["single_family_representative"],
    )))
    run_matrix("v2-f-ablation", matrix(ablation, range(5030, 5034), variants=True), deadline=deadline())
    for duration in (600, 900):
        run_matrix(f"v2-f-resilience-{duration}", matrix(controls, range(5020, 5024), duration, variants=True),
                   deadline=deadline())
    experiments = run_matrix(GROUP, matrix(controls, FINAL, variants=True, both=True),
                             target=PUBLISHED_ROOT, deadline=deadline())
    after = {"controllers": {c: controller_hash(c) for c in controls}, "v1_packages": verify_models()}
    if after != {k: integrity[k] for k in after}:
        raise ValueError("candidate configuration or weights changed during final panel")
    main = main_panel(experiments)
    final_trials = summarize_candidates(experiments, [candidate])
    earned = bool(selection["candidate_validation_passed"] and final_trials[candidate]["eligible"]
                  and all(r["status"] == "success" for r in experiments))
    store.write_json("verification.json", {**after, "candidate": candidate, "recommendation": candidate if earned else V1,
                      "candidate_qualified": earned, "final_criteria": final_trials})
    summaries = []
    for scenario in (None, *SCENARIOS):
        cases = [r for r in main if scenario is None or r["scenario_id"] == scenario]
        for metric in CORE:
            result = compare(cases, controls, metric, V1)
            summaries.extend({"scenario": scenario or "overall", "metric": metric, "controller": c,
                              **{k: v for k, v in stats.items() if k not in {"seeds", "paired_differences"}}}
                             for c, stats in result["rows"].items())
    write_rows(PANEL / "summary.csv", summaries)
    store.write_json("summary.json", summaries)
    store.write_json("ambulance.json", {c: {m: priority_summary(experiments, c, m) for m in (PERSON, CORE[8])}
                                        for c in controls})
    if candidate.startswith("v2_learned_"):
        target = Path("models/trafficmind_v2") / candidate
        target.mkdir(parents=True, exist_ok=True)
        for filename in ("model.zip", "model_card.json"):
            shutil.copyfile(WORK / "models" / candidate / filename, target / filename)
    return experiments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("references", "qualify", "evaluate", "all", "remaining"))
    args = parser.parse_args()
    if args.command == "remaining":
        from reinforcement_learning.training.v2_study import RECIPES, train_one

        reference_output = WORK / "v2-d-fixed-validation/results.csv"
        while not reference_output.exists():
            if time.time() >= deadline():
                raise TimeoutError("V2 time budget reached while waiting for fixed references")
            time.sleep(15)
        for name in ("per", "pressure_warm", "compact"):
            recipe = RECIPES[name]
            trained = train_one(recipe, deadline())
            run_matrix(f"{trained}-development", matrix((trained,), range(4010, 4013), variants=True), deadline=deadline())
        for recipe in RECIPES.values():
            output = WORK / f"{recipe.identity}-development/results.csv"
            while not output.is_file():
                if time.time() >= deadline():
                    raise TimeoutError(f"V2 time budget reached while waiting for {recipe.identity}")
                time.sleep(15)
        finalize(assemble_research())
        return
    if args.command == "references":
        run_matrix("v2-learned-references", matrix(CONTROLLERS, range(4010, 4013), variants=True), deadline=deadline())
        validation_references()
        return
    if args.command in {"all", "qualify"}:
        selection = assemble_research()
    else:
        selection = json.loads((WORK / "release/selection.json").read_text())
    if args.command in {"all", "evaluate"}:
        finalize(selection)


if __name__ == "__main__":
    main()
