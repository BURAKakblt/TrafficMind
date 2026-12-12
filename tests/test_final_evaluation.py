import csv
import json
from collections import Counter
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from experiments.final_analysis import PERSON, analyze, cohort_key, describe, improvement, priority_analysis
from experiments.final_evaluation import CONTROLLERS, GROUP, MODEL_HASHES, PANEL, SCENARIOS, matrix, verify_models
from experiments.store import ResultStore


def test_frozen_matrix_and_release():
    specs = matrix()
    assert len({s.experiment_id for s in specs}) == len(specs) == 120
    assert {s.seed for s in specs} == set(range(42, 47))
    assert all(s.duration_s == 300 for s in specs)
    assert Counter(s.scenario_id for s in specs) == {
        **dict.fromkeys(SCENARIOS[:-1], 20), SCENARIOS[-1]: 40,
    }
    assert all(s.scenario_id == SCENARIOS[-1] for s in specs if s.ambulance_priority)
    assert verify_models() == MODEL_HASHES
    assert json.loads((PANEL / "model_hashes.json").read_text()) == {
        "before": MODEL_HASHES, "after": MODEL_HASHES,
    }


def test_statistics_and_zero_reference():
    stat = describe([1, 2, 3, 4, 5])
    assert stat["n"] == 5 and stat["mean"] == stat["median"] == 3
    assert stat["sd"] == pytest.approx(1.58113883)
    assert stat["ci95"] == pytest.approx([1.037, 4.963], abs=0.0005)
    assert describe([])["mean"] is None
    assert describe([7])["ci95"] is None
    assert improvement(0, 3, False) is None
    assert improvement(20, 15, False) == 25
    assert improvement(20, 15, True) == -25


def test_published_demands_and_pair_rejection():
    records = ResultStore(PANEL).latest()
    assert len(records) == 120
    keys = Counter(map(cohort_key, records))
    assert None not in keys
    assert len(keys) == 30 and set(keys.values()) == {4}
    assert all(row.get("model_sha256") == MODEL_HASHES.get(row["controller_id"]) for row in records)
    for field in ("route_file_sha256", "demand_fingerprint", "seed", "duration_s"):
        rows = deepcopy([r for r in records if r["scenario_id"] == SCENARIOS[0] and r["seed"] == 42])
        rows[0][field] = None if field.endswith(("sha256", "fingerprint")) else 100
        assert analyze(rows)["cohorts"] == 0
    assert analyze(records, scenario=SCENARIOS[0], priority="on")["cohorts"] == 0
    assert analyze(records)["cohorts"] == 25
    assert all(item["candidate_minus_reference"]["n"] == 5
               for item in priority_analysis(records, PERSON).values())


def test_dashboard_filters_and_exports():
    with TestClient(app) as client:
        api = f"/api/experiments/{GROUP}"
        study = client.get(f"{api}/scientific")
        assert study.status_code == 200
        assert study.json()["totals"] == {"completed": 120, "attempted": 120, "seeds": 5, "scenarios": 5}
        grouped = client.get(f"{api}/scientific", params={
            "scenario_id": SCENARIOS[0], "seed": 44, "reference": CONTROLLERS[2],
            "metric": "waiting.mean_vehicle_waiting_s",
        }).json()
        assert grouped["cohorts"] == 1
        assert grouped["stats"][CONTROLLERS[0]]["n"] == 1
        assert grouped["stats"][CONTROLLERS[0]]["ci95"] is None
        assert CONTROLLERS[2] not in grouped["vs_reference"]
        assert client.get(f"{api}/scientific?metric=invalid").status_code == 422
        assert client.get(f"{api}/download/invalid.json").status_code == 404
        rows = client.get(f"{api}/download/results.json").json()
        csv_response = client.get(f"{api}/download/results.csv")
        table = list(csv.DictReader(csv_response.text.splitlines()))
        assert {r["experiment_id"] for r in rows} == {r["experiment_id"] for r in table}
        matches = [r for r in rows if r["scenario_id"] == SCENARIOS[0] and r["seed"] == 44]
        for row in matches:
            assert grouped["stats"][row["controller_id"]]["mean"] == row["metrics"]["waiting"]["mean_vehicle_waiting_s"]
