"""Invariants for additive diagnostics, masks, reproducible cases and reviews."""

import numpy as np
import pytest

from football_analytics.research_diagnostics import (
    direction_metrics, orient, row_hash, paired_block_interval, choose_cases, review_agreement, metadata_goal_sides,
)
from football_analytics.reconstruction_diagnostics import reconstruct, time_audit, reconstruction_score
from football_analytics.defensive_forces import derive_causal_velocities
from football_analytics.strong_kinematic_null import derive_causal_accelerations


def test_mse_and_paired_gain_additivity():
    """Negative direction gains remain negative; vector MSE is not divided by two."""
    b, c = np.array([[3., 1.], [3., 1.]]), np.array([[1., 2.], [1., 2.]])
    result = direction_metrics(b, c)
    assert result["baseline_mse_2d"] == 10
    assert result["baseline_mse_x"]+result["baseline_mse_y"] == result["baseline_mse_2d"]
    assert result["gain_mse_x"]+result["gain_mse_y"] == result["gain_mse_2d"] == 5
    assert result["y_share_of_total_gain"] < 0
    assert result["gain_mse_rate"] != result["gain_rmse_rate"]


def test_zero_denominator_and_failure_rows():
    """Zero gains and insufficient samples are explicit, never silently discarded."""
    result = direction_metrics(np.zeros((2, 2)), np.zeros((2, 2)))
    assert result["contribution_status"] == "zero_denominator"
    assert result["gain_mse_rate"] is None
    assert direction_metrics(np.zeros((0, 2)), np.zeros((0, 2)))["status"] == "insufficient"
    assert reconstruction_score({"status": "insufficient_support", "mode": "causal_prediction"}, None, None, None)["failed"] == 1


def test_rotation_norm_and_sign():
    """Goal-oriented longitudinal and lateral directions form one proper rotation."""
    points = np.array([[3., 4.], [3., 4.]])
    rotated = orient(points, np.array([-1, 1]))
    np.testing.assert_array_equal(rotated[0], [-3, -4])
    np.testing.assert_array_equal(np.linalg.norm(points, axis=1), np.linalg.norm(rotated, axis=1))
    np.testing.assert_array_equal(orient(np.array([[0., 34.]]), np.array([-1]), points=True), [[52.5, 0.]])
    assert np.isnan(orient(points[:1], np.array([np.nan]))).all()


def test_declared_goal_direction_precedence(tmp_path):
    """Explicit metadata needs no full-half position inference."""
    path = tmp_path/"metadata.xml"
    path.write_text('<Root><Score idLocalTeam="a" idVisitingTeam="b"/><Teams><Team id="a"><ProviderParameter><Name>attack_direction_first_half</Name><Value>right_to_left</Value></ProviderParameter></Team></Teams></Root>')
    assert metadata_goal_sides(path, np.array([1, 2])) == {("Home", 1): 105., ("Home", 2): 0.}


def test_row_identity_and_block_integrity():
    """Repeated frame-player rows hash identically; full-frame duplication leaves estimates unchanged."""
    frames = np.arange(6); players = np.zeros(6)
    assert row_hash(frames, players) != row_hash(frames[::-1], players)
    b, c = np.ones((6, 2)), np.zeros((6, 2))
    t, p = frames*10, np.ones(6)
    a = paired_block_interval(b, c, t, p, repeats=200)
    z = paired_block_interval(np.repeat(b, 2, axis=0), np.repeat(c, 2, axis=0), np.repeat(t, 2), np.repeat(p, 2), repeats=200)
    assert a == z


@pytest.mark.parametrize("method", ["linear", "cubic", "smoothing", "causal_local"])
def test_masked_targets_never_enter_fit(method):
    """Changing hidden targets must not alter any reconstruction method."""
    t = np.arange(0, 4.01, .1); xy = np.column_stack((t*t, .5*t))
    mask = (t >= 2) & (t < 2.4)
    a = reconstruct(t, xy, mask, method)
    xy[mask] += 1000
    b = reconstruct(t, xy, mask, method)
    assert a["status"] == b["status"] == "ok"
    np.testing.assert_array_equal(a["position"], b["position"])


def test_causal_reconstruction_future_invariance_and_units():
    """Historical polynomial derivatives stay in metres/second at large absolute times."""
    t = np.arange(0, 4.01, .04); xy = np.column_stack((t*t, 3*t))
    mask = (t >= 2) & (t < 2.4)
    a = reconstruct(t+100000, xy, mask, "causal_local")
    xy[t >= 2.4] += 1e5
    b = reconstruct(t+100000, xy, mask, "causal_local")
    np.testing.assert_allclose(a["velocity"][:, 0], 2*t[mask], atol=1e-7)
    np.testing.assert_allclose(a["acceleration"], np.tile([2, 0], (mask.sum(), 1)), atol=1e-7)
    np.testing.assert_array_equal(a["position"], b["position"])


def test_causal_motion_future_invariance():
    """Both existing and sensitivity preprocessing depend on past observations only."""
    t = np.arange(101)*.04; xy = np.stack((t*t, t), axis=1)[:, None, :]; p = np.ones(101)
    for window in (.2, .4):
        v = derive_causal_velocities(xy, t, p, history_seconds=window)
        a = derive_causal_accelerations(v, t, p)
        changed = xy.copy(); changed[51:] += 100
        v2 = derive_causal_velocities(changed, t, p, history_seconds=window)
        a2 = derive_causal_accelerations(v2, t, p)
        np.testing.assert_allclose(v[:51], v2[:51], equal_nan=True)
        np.testing.assert_allclose(a[:51], a2[:51], equal_nan=True)


def test_bad_times_not_silently_repaired():
    """Repeated and reversed time is reported and rejected for reconstruction."""
    t = np.array([0., .1, .1, .05, .3])
    audit = time_audit(t, np.ones(5))
    assert audit["duplicates"] == audit["unordered"] == 1
    assert reconstruct(t, np.zeros((5, 2)), np.array([0, 0, 1, 0, 0]), "linear")["status"] == "invalid_time_or_mask"


def test_cases_order_stable_quotas_and_no_overlap():
    """Input order does not change selection; extreme cases rank whole-window gains."""
    rows = [{"case_id": str(i), "source": "Metrica", "match_id": str(i%3), "player_id": "p1",
             "period": 1, "start_time": float(i*5), "end_time": float(i*5+4),
             "state": "box_defense", "paired_gain": float(i)} for i in range(20)]
    assert choose_cases(rows) == choose_cases(rows[::-1])
    extreme, _ = choose_cases(rows, extreme=True)
    assert extreme[0]["case_id"] == "19" and extreme[1]["case_id"] == "0"
    assert len({r["case_id"] for r in extreme}) == len(extreme)


def test_review_pending_and_kappa():
    """Never fabricate review evidence or treat agreement as scientific validation."""
    assert review_agreement([])["status"] == "pending"
    rows = [{"case_id": case, "reviewer_id": reviewer, "category": category}
            for case, category in (("c1", "data_identity"), ("c2", "undetermined")) for reviewer in ("r1", "r2")]
    assert review_agreement(rows)["cohen_kappa"] == 1
