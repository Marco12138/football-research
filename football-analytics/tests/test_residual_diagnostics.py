"""Finite-pool review and cross-fitting invariants on small deterministic fixtures."""

import math

import numpy as np
import pytest

from football_analytics.offball_review import allocate, sample_pool, finite_population_interval, review_summary, REVIEWERS
from football_analytics.residual_diagnostics import inner_splits, cross_fit, correction_alignment, fit_independent, predict_independent


def test_folds_exclude_entire_match_period_and_cover_once():
    m, p = np.repeat(["g1", "g2"], 8), np.tile(np.repeat([1, 2], 4), 2)
    for mode, count in (("leave_half_out", 4), ("leave_match_out", 2)):
        folds = inner_splits(m, p, mode)
        assert len(folds) == count
        assert np.all(sum(held.astype(int) for _, _, held in folds) == 1)
        for _, train, held in folds:
            assert not np.any(train & held)
            assert set(zip(m[train], p[train])).isdisjoint(zip(m[held], p[held]))


def test_oof_never_predicts_from_its_own_labels():
    m, p = np.array(["a"]*6+["b"]*6), np.tile([1, 1, 1, 2, 2, 2], 2)
    y = np.arange(12.)

    def fit(train, held, name):
        """A mean-only estimator exposes any accidental admission of held outcomes."""
        return np.full((held.sum(), 1), y[train].mean())

    first = cross_fit(m, p, "leave_half_out", fit, (12, 1))
    y[:3] += 1000
    second = cross_fit(m, p, "leave_half_out", fit, (12, 1))
    np.testing.assert_array_equal(first[:3], second[:3])
    assert not np.array_equal(first[3:], second[3:])


def test_oof_rejects_nonfinite_or_missing_training_blocks():
    with pytest.raises(ValueError):
        inner_splits(np.array(["a"]), np.array([1]), "leave_half_out")
    with pytest.raises(ValueError):
        cross_fit(np.array(["a", "b"]), np.array([1, 1]), "leave_match_out",
                  lambda train, held, name: np.full((1, 1), np.nan), (2, 1))


def test_correction_alignment_uses_displacement_with_explicit_exclusions():
    result = correction_alignment(np.array([[1., 0], [0, 1], [0, 0]]), np.array([[2., 0], [1, 0], [1, 0]]))
    assert result["included"] == 2 and result["excluded"] == 1
    assert result["mean_cosine"] == .5 and result["median_angle_degrees"] == 45
    assert result["median_norm_ratio"] == 1.5
    assert correction_alignment(np.zeros((2, 2)), np.zeros((2, 2)))["status"] == "insufficient"


def test_per_horizon_model_does_not_share_corrections():
    rng = np.random.default_rng(22)
    f = rng.normal(size=(600, 2, 2))
    y = np.stack([f[:, 0], 2*f[:, 1], -f[:, 0]], axis=1)
    g, s, m = np.full(600, "center_back"), np.full(600, "box_defense"), np.tile(["a", "b"], 300)
    model = fit_independent(f, y, g, s, m)
    pred, status = predict_independent(f, g, s, model)
    assert pred.shape == (600, 3, 2) and np.all(status == "state")
    assert np.mean((pred-y)**2) < .01
    assert correction_alignment(pred[:, 0], pred[:, 2])["mean_cosine"] < -.999


@pytest.mark.parametrize("caps,quota,expected", [([0, 2, 10, 4], 8, [0, 1, 5, 2]), ([1, 0], 4, [1, 0]), ([2, 2], 1, [1, 0])])
def test_allocation_capacity_and_stable_ties(caps, quota, expected):
    assert allocate(caps, quota) == expected


def origins():
    """Supply all frozen layers with multiple candidates per six-second block."""
    from football_analytics.defensive_forces_phase2 import DEFENSIVE_STATES
    result = []
    for match in ("sample-game-1", "sample-game-2", "sample-game-3"):
        for i in range(160):
            for j in range(2):
                result.append({"match_id": match, "period": 1, "frame_index": i*150+j, "timestamp": i*6+j*.04,
                               "player_id": f"D{j}", "opponent_id": "A1", "state": DEFENSIVE_STATES[i % 4],
                               "candidate_count": 1 if i % 8 < 4 else 2})
    return result


def test_sampling_is_order_independent_disjoint_and_frozen_quotas():
    first = sample_pool(origins())
    assert first == sample_pool(list(reversed(origins())))
    pool, sample, strata = first
    assert len(pool) == 480 and len(sample) == 60
    assert sum(r["candidate_type"] == "single" for r in sample) == 40
    assert len({(r["match_id"], r["period"], r["start_time"]) for r in sample}) == 60
    assert sum(s["sample_size"] for s in strata) == 60


def test_sampling_shortages_and_duplicate_origins_are_not_hidden():
    pool, selected, strata = sample_pool(origins()[:8])
    assert len(selected) < 60 and any(s["game_type_shortage"] for s in strata)
    with pytest.raises(ValueError, match="Duplicate"):
        sample_pool(origins()+origins()[:1])


def test_hypergeometric_interval_has_exact_small_population_coverage():
    N, n = 20, 5
    for K in range(N+1):
        covered = 0.
        for k in range(max(0, n-N+K), min(n, K)+1):
            lo, hi = finite_population_interval(N, n, k, .05)
            if lo <= K <= hi:
                covered += math.comb(K, k)*math.comb(N-K, n-k)/math.comb(N, n)
        assert covered >= .95-1e-12
    assert finite_population_interval(8, 8, 3, .05) == (3, 3)


def test_reviews_pending_until_both_sets_complete_and_not_pooled_as_2n():
    cases = [{"case_id": str(i), "stratum": "s", "opponent_id": "A"} for i in range(4)]
    strata = [{"stratum": "s", "population_size": 4, "sample_size": 4, "game_type_shortage": 0}]
    records = [{"case_id": c["case_id"], "reviewer_id": who, "relation": "clear", "chosen_opponent_id": "A",
                "possession": "supported"} for c in cases for who in REVIEWERS]
    assert review_summary(cases, strata, records[:-1])["statistics"] is None
    result = review_summary(cases, strata, records)
    assert result["gate"] == "supported_for_next_engineering_step"
    assert result["statistics"]["reviewer_1"]["lower"] == 1
    assert result["cohen_kappa"] is None and result["case_count"] == 4
    records[0]["relation"] = "insufficient"
    assert review_summary(cases, strata, records)["statistics"]["reviewer_1"]["weighted_support"] == .75


def test_review_precision_audit_does_not_invent_reviews_or_relax_threshold():
    """A severely stratified pilot cannot claim a gate it cannot attain even ideally."""
    from football_analytics.review_design import audit_review_design
    audit = audit_review_design([{"population_size": 100, "sample_size": 2, "game_type_shortage": 0}]*24)
    assert audit["best_possible_lower"] < .7
    assert not audit["engineering_gate_reachable"] and not audit["is_human_evaluation"] and not audit["threshold_changed"]
