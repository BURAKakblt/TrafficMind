"""End-to-end checks for the shipped V2 archive, without opening TraCI."""

import json
from hashlib import sha256

from fastapi.testclient import TestClient

from backend.main import app
from experiments.final_analysis import PERSON, cohort_key
from experiments.final_evaluation import verify_models
from experiments.store import ResultStore
from experiments.v2_release import PANEL, controller_hash
from experiments.v2_study import FINAL


def test_v2_archive_full_and_immutable():
    lock = json.loads((PANEL / "pretest_lock.json").read_text())
    after = json.loads((PANEL / "verification.json").read_text())
    assert lock["v1_packages"] == after["v1_packages"] == verify_models()
    assert lock["controllers"] == after["controllers"]
    assert lock["final_seed_range"] == [FINAL.start, FINAL.stop - 1]
    assert lock["protocol_sha256"] == sha256((PANEL.parents[2] / "docs/v2_final_experiment_protocol.md").read_bytes()).hexdigest()
    records = ResultStore(PANEL).latest()
    keys = {}
    for row in records:
        keys.setdefault(cohort_key(row), set()).add(row["controller_id"])
    assert len(keys) == 120 and None not in keys
    assert len(records) == 720 and all(ids == set(lock["controllers"]) for ids in keys.values())
    assert all(row["metrics"]["scientific"]["signal_safety_violations"] == 0 for row in records)
    assert controller_hash(lock["candidate"]) == lock["controllers"][lock["candidate"]]


def test_v2_api_two_versions_exports_and_filters():
    with TestClient(app) as client:
        groups = client.get("/api/experiments").json()["groups"]
        assert {group["group_id"] for group in groups} >= {"v2-final-v1", "s10-final-v1"}
        url = "/api/experiments/v2-final-v1"
        panel = client.get(f"{url}/v2").json()
        assert panel["attempted"] == panel["successful"] == 600
        assert panel["measured_cohorts"] == 100
        filtered = client.get(f"{url}/v2", params={"scenario_id": "public_transport_heavy", "seed": 6000}).json()
        assert filtered["measured_cohorts"] == 1
        for row in ResultStore(PANEL).latest():
            if row["scenario_id"] == "public_transport_heavy" and row["seed"] == 6000:
                assert filtered["rows"][row["controller_id"]]["mean"] == row["metrics"]["waiting"][PERSON.split(".")[1]]
        assert client.get(f"{url}/v2?scenario_id=public_transport_heavy&priority=on").json()["measured_cohorts"] == 0
        assert client.get(f"{url}/v2?metric=not_a_metric").status_code == 422
        assert client.get(f"{url}/download/unknown.json").status_code == 404
        assert len(client.get(f"{url}/download/runs.jsonl").text.splitlines()) == 720
