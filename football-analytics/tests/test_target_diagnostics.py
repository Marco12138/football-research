"""Guard diagnostic isolation, exact dynamics and legal parameter profiles."""

from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from football_analytics.target_dynamics import TargetDynamicsConfig, fit_cell, frozen_prediction, transition
from football_analytics.target_diagnostics import (
    fit_diagnostic_cell, simplex_grid, weight_displacement, constant_target_step, geometry_bins,
)


def inputs():
    """Build identified synthetic geometry unrelated to any held-out real outcomes."""
    rng = np.random.default_rng(16)
    x, v, a = rng.normal(30, 8, (100, 2)), rng.normal(0, 2, (100, 2)), rng.normal(35, 20, (100, 3, 2))
    y = frozen_prediction(x, v, np.einsum("nkc,k->nc", a, [.5, .3, .2]), np.array([1, 2, 3]), .4, .2)
    return x, v, a, y, np.array(["a"]*50+["b"]*50)


def test_simplex_profiles_feasible_deterministic():
    """The fixed grid includes boundary and interior points without illegal perturbations."""
    grid = simplex_grid()
    assert len(grid) == 15
    np.testing.assert_array_equal(grid, simplex_grid())
    assert np.all(grid >= 0)
    np.testing.assert_allclose(grid.sum(axis=1), 1)
    for vertex in np.eye(3):
        assert np.any(np.all(grid == vertex, axis=1))


def test_diagnostic_default_reproduces_original_fit():
    """Adding loss options does not change the original algorithm or scalar objective."""
    x, v, a, y, m = inputs()
    old = fit_cell(x, v, a, y, m, (0, 1, 2), TargetDynamicsConfig())
    new = fit_diagnostic_cell(x, v, a, y, m, TargetDynamicsConfig())
    np.testing.assert_allclose(new["weights"], old["weights"], atol=1e-6)
    assert new["gamma"] == pytest.approx(old["gamma"], abs=1e-6)


def test_fixed_weight_profile_does_not_optimize_weights():
    """Only damping and stiffness are optimized at each legal profile point."""
    fit = fit_diagnostic_cell(*inputs(), TargetDynamicsConfig(), fixed_weights=np.array([1, 0, 0]))
    assert fit["status"] == "ok" and fit["weights"] == [1, 0, 0]


@pytest.mark.parametrize("weights", [[.5, .5, .5], [-.1, .5, .6], [1, 0]])
def test_reject_illegal_profile(weights):
    """A profile cannot leave the simplex silently."""
    with pytest.raises(ValueError):
        fit_diagnostic_cell(*inputs(), TargetDynamicsConfig(), fixed_weights=np.array(weights))


def test_single_horizon_and_normalized_loss():
    """Separate fitting accepts one horizon; normalization remains explicit and positive."""
    x, v, a, y, m = inputs()
    fit = fit_diagnostic_cell(x, v, a, y[:, 1:2], m, replace(TargetDynamicsConfig(), horizons=(2.,)), np.array([.5]))
    assert fit["status"] == "ok" and fit["horizon_weights"] == [.5]
    with pytest.raises(ValueError):
        fit_diagnostic_cell(x, v, a, y, m, TargetDynamicsConfig(), np.array([1, 0, 1]))


def test_exact_weight_effect_and_zero_stiffness():
    """Sensitivities include damping and horizon, and vanish exactly at kappa zero."""
    x, v, a, _, _ = inputs()
    predicted = [frozen_prediction(x, v, a[:, i], np.array([1, 2, 3]), .4, .017) for i in range(3)]
    measured = np.stack([np.linalg.norm(p-predicted[0], axis=2) for p in predicted], axis=2)
    np.testing.assert_allclose(weight_displacement(.4, .017, a), measured, atol=1e-12)
    np.testing.assert_allclose(weight_displacement(.4, 0, a), 0)


def test_native_step_matches_frozen_closed_form():
    """Repeated exact 25Hz steps preserve both position and velocity without clipping."""
    x, v, a, _, _ = inputs()
    original_x, original_v = x.copy(), v.copy()
    for _ in range(75):
        x, v = constant_target_step(x, v, a[:, 0], .04, .4, .2)
    exact = frozen_prediction(original_x, original_v, a[:, 0], np.array([3]), .4, .2)[:, 0]
    np.testing.assert_allclose(x, exact, atol=1e-11)


def test_geometry_boundary_assignment():
    """Bins are t0 measurements, not claims about marking or cooperation."""
    b = geometry_bins(np.array([0, 1, 3]), np.array([4.9, 5, 15]), np.array([19.9, 20, 40]))
    for values in b.values():
        np.testing.assert_array_equal(values, [0, 1, 2])


def test_empty_metric_retains_named_baseline_and_failure():
    """Keep empty scene rows and allow a machine-readable baseline label."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
    from run_target_diagnostics import metric
    sample = SimpleNamespace(phase2=SimpleNamespace(frame_indices=np.array([0]), player_indices=np.array([0])))
    output = metric(SimpleNamespace(match_id="test"), sample, np.zeros((1, 2)), np.zeros((1, 2)),
                    np.zeros((1, 2)), np.array([False]), baseline="K_gs,b")
    assert output["status"] == "insufficient" and output["sample_count"] == 0
    assert output["baseline"] == "K_gs,b"


def test_environment_never_uses_future_target_defender():
    """The offline arm changes external context, not future truth of the target player."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
    from run_target_diagnostics import environment_predictions
    xy = np.tile(np.array([[20., 30.], [24., 34.], [28., 36.]]), (76, 1, 1))
    game = SimpleNamespace(xy=xy, ball=np.tile([27., 35.], (76, 1)), fps=25,
                           timestamp=np.arange(76)/25, period=np.ones(76), teams=["a", "a", "b"])
    p = SimpleNamespace(frame_indices=np.array([0]), player_indices=np.array([0]),
                        groups=np.array(["center_back"]), states=np.array(["mid_low_block"]),
                        positions=xy[0, :1].copy(), velocities=np.array([[1., 0.]]))
    data = {"sample": SimpleNamespace(phase2=p, size=1), "anchors": np.array([[[20., 32.], [27., 35.], [28., 36.]]]),
            "opponent_slots": np.array([2])}
    model = {"cells": {"center_back|mid_low_block": {"status": "ok", "gamma": .4, "kappa": .017, "weights": [.5, .3, .2]}}}
    loaded = SimpleNamespace(game=game)
    before = environment_predictions(loaded, data, model)
    xy[1:, 0] = 1e6
    after = environment_predictions(loaded, data, model)
    for a, b in zip(before, after):
        np.testing.assert_array_equal(a, b)
    game.ball[30] = np.nan
    _, _, _, valid = environment_predictions(loaded, data, model)
    assert not valid[0]
