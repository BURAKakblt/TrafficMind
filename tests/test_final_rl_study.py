from dataclasses import replace

import pytest

from reinforcement_learning.training.final_study import (
    FINAL_STEPS, HOLDOUT_START, PROBE_START, SEEDS, improvement, ranked_cases, representative, steady,
)


def measurements(score=15.0, p95=45.0, maximum=83.0, violations=0):
    return [
        {"policy_seed": seed, "score": score, "p95_s": p95, "max_s": maximum, "violations": violations}
        for seed in SEEDS
    ]


def test_decision_requires_a_paired_improvement_and_respects_each_seed():
    reference = measurements()
    assert improvement(measurements(p95=44), reference)
    assert not improvement(measurements(), reference)
    assert not improvement(measurements(p95=44, maximum=84), reference)
    proposed = measurements(score=14.5, p95=44)
    proposed[1]["score"] = 15.31
    assert not improvement(proposed, reference)
    proposed[1]["score"] = 14.9
    proposed[1]["violations"] = 1
    assert not improvement(proposed, reference)
    with pytest.raises(ValueError, match="all three seeds"):
        improvement(proposed[:-1], reference)


def test_representative_uses_median_and_excludes_failed_tolerances():
    rows = measurements()
    rows[0]["score"], rows[1]["score"], rows[2]["score"] = 14, 16, 15
    assert representative(rows)["policy_seed"] == 42
    rows[2]["violations"] = 1
    assert representative(rows)["policy_seed"] == 7
    for row in rows:
        row["violations"] = 1
    assert representative(rows) is None


def test_new_panels_are_disjoint_from_prior_and_reserved_traffic_seeds():
    config = steady(FINAL_STEPS, 510)
    validation = [{seed for _, seed in replace(config, validation_seed_start=start).validation_cases()}
                  for start in (510, PROBE_START, 560, HOLDOUT_START)]
    assert all(len(panel) == 15 for panel in validation)
    pilot = set(range(500, 505))
    panels = [pilot, *validation, set(range(42, 47))]
    assert sum(map(len, panels)) == len(set.union(*panels))
    training = {config.episode_case(index)[1] for index in range(1667)}
    assert training == set(range(1000, 2000))
    assert not training & set.union(*panels)


def test_rank_rejects_missing_or_changed_validation_demand():
    baseline = [{"scenario": "balanced_traffic", "traffic_seed": 510, "demand_fingerprint": "same"}]
    with pytest.raises(RuntimeError, match="demand mismatch"):
        ranked_cases([], baseline, "standard_dqn")
    with pytest.raises(RuntimeError, match="demand mismatch"):
        ranked_cases([{**baseline[0], "demand_fingerprint": "different"}], baseline, "standard_dqn")
