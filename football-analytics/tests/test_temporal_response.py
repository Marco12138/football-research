"""Deterministic shared-response fitting and causal origin-only pairing checks."""

import numpy as np
import pytest

from football_analytics.temporal_response import (
    time_response, damped_acceleration_response, fit_temporal_cell,
    fit_temporal_model, predict_temporal_model, select_offball_pair,
)


def test_time_units_and_damped_solution() -> None:
    """Distinguish h/h², retain the drag time factor, and reject invalid input."""
    np.testing.assert_array_equal(time_response([1, 2, 3], "linear"), [1, 2, 3])
    np.testing.assert_array_equal(time_response([1, 2, 3], "quadratic"), [.5, 2, 4.5])
    np.testing.assert_allclose(damped_acceleration_response([1, 2], 2), 2*(np.array([1, 2])-2*(1-np.exp(-np.array([1, 2])/2))))
    assert damped_acceleration_response([0], 1)[0] == 0
    with pytest.raises(ValueError):
        time_response([np.nan], "linear")
    with pytest.raises(ValueError):
        damped_acceleration_response([1], 0)


def test_shared_fit_recovers_quadratic_and_is_deterministic() -> None:
    """Known multi-horizon corrections distinguish temporal forms on the same rows."""
    rng = np.random.default_rng(2)
    f = rng.normal(size=(100, 2, 2)); coef = np.array([.3, -.2])
    y = np.einsum("nkc,k->nc", f, coef)[:, None]*time_response([1, 2, 3], "quadratic")[None, :, None]
    m = np.array(["train-a"]*40+["train-b"]*60)
    fit = fit_temporal_cell(f, y, m, [1, 2, 3], "quadratic", .000001)
    np.testing.assert_allclose(fit["coefficients"], coef, atol=1e-7)
    assert fit == fit_temporal_cell(f, y, m, [1, 2, 3], "quadratic", .000001)
    assert fit_temporal_cell(f, y, m, [1, 2, 3], "linear", .000001)["weighted_residual_mse_m2"] > .01


def test_constant_feature_scaling_and_training_isolation() -> None:
    """Train-only scaling removes arbitrary feature units, not temporal shape differences."""
    rng = np.random.default_rng(4)
    f = rng.normal(size=(40, 2, 2)); y = rng.normal(size=(40, 3, 2)); m = np.array(["a"]*20+["b"]*20)
    a = fit_temporal_cell(f, y, m, [1, 2, 3], "linear")
    b = fit_temporal_cell(f*2, y, m, [1, 2, 3], "linear")
    np.testing.assert_allclose(a["coefficients"], np.array(b["coefficients"])*2)
    assert a["matches"] == ["a", "b"]


def test_origin_thresholds_fallback_and_zero_nesting() -> None:
    """Repeated horizons do not manufacture sufficient origins; zero fit is exactly K."""
    f = np.ones((40, 2, 2)); y = np.zeros((40, 3, 2))
    g = np.array(["center_back"]*40); s = np.array(["box_defense"]*40); m = np.array(["a"]*40)
    model = fit_temporal_model(f, y, g, s, m, "quadratic")
    assert model["cells"]["center_back|box_defense"]["status"] == "insufficient"
    correction, status = predict_temporal_model(f, g, s, model)
    assert np.all(correction == 0) and np.all(status == "group_fallback")
    _, missing = predict_temporal_model(f, np.array(["unknown"]*40), s, model)
    assert np.all(missing == "zero_fallback")


def test_pair_thresholds_ties_and_nonfinite_coordinates() -> None:
    """Use both finite coordinates and a stable identity tie-break, never future persistence."""
    p, b = np.array([50, 34]), np.array([0, 0])
    others = np.array([[51, 34], [49, 34], [50, np.nan], [55, 34]])
    result = select_offball_pair(p, b, others, ["z", "a", "b", "c"])
    assert result["selected_index"] == 1 and result["candidate_count"] == 2
    assert select_offball_pair(p, p, others, ["z", "a", "b", "c"])["reason"] == "defender_near_ball"
    assert select_offball_pair(p, b, others[-1:], ["c"])["reason"] == "no_eligible_nearby_opponent"


def test_pair_origin_future_invariance() -> None:
    """Perturb every later coordinate without changing a current pairing."""
    trajectory = np.tile(np.array([[40., 40.], [42., 40.]]), (4, 1, 1))
    before = select_offball_pair(trajectory[0, 0], np.zeros(2), trajectory[0, 1:], ["opp"])
    trajectory[1:] = np.nan
    assert before == select_offball_pair(trajectory[0, 0], np.zeros(2), trajectory[0, 1:], ["opp"])
