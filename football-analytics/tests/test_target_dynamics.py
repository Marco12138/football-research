"""Guard causal target dynamics, fair intercept fitting and immutable comparisons."""

from dataclasses import replace

import numpy as np
import pytest
from scipy.linalg import expm

from football_analytics.target_dynamics import (
    TargetDynamicsConfig, transition, frozen_prediction, equal_match_weights,
    fit_cell, fit_target_model, predict_target_model, scene_anchors,
)
from football_analytics.kinematic_closeout import fit_intercept_null, predict_intercept_null, fit_closeout
from football_analytics.strong_kinematic_null import fit_strong_model_suite, predict_strong_model_suite
from football_analytics.defensive_forces_phase2 import SCALE_CANDIDATES
from test_strong_kinematic_null import _phase2_samples


@pytest.mark.parametrize("gamma,kappa", [(0, 0), (.2, 0), (2, 1), (4, .2), (.2, 1), (0, 1)])
def test_exact_transition_matches_matrix_exponential(gamma, kappa):
    """All damping regimes preserve units and match the continuous ODE."""
    h = np.array([0., .04, 1., 2., 3.])
    c, d = transition(h, gamma, kappa)
    expected = np.array([expm(np.array([[0., 1.], [-kappa, -gamma]])*t)[0] for t in h])
    np.testing.assert_allclose(c, expected[:, 0], atol=1e-10)
    np.testing.assert_allclose(d, expected[:, 1], atol=1e-10)


def test_cv_limit_and_no_boundary_clipping():
    """The model preserves initial velocity and raw out-of-bounds predictions."""
    prediction = frozen_prediction(np.array([[104., 20.]]), np.array([[10., 2.]]), np.array([[50., 40.]]), np.array([0., 1., 3.]), 0., 0.)
    np.testing.assert_allclose(prediction, [[[104, 20], [114, 22], [134, 26]]])


def test_reject_invalid_dynamics():
    """Negative time and nonfinite parameters cannot masquerade as valid results."""
    for h, g, k in [(-1, 1, 1), (1, -1, 1), (1, 1, np.nan)]:
        with pytest.raises(ValueError):
            transition(h, g, k)


def test_equal_match_loss_not_row_weighting():
    """A longer training match cannot dominate the target objective by row count."""
    weights = equal_match_weights(np.array(["a"]*2+["b"]*8))
    assert weights[:2].sum() == pytest.approx(.5)
    assert weights[2:].sum() == pytest.approx(.5)


def test_known_target_parameter_recovery_and_repeatability():
    """A nondegenerate synthetic example recovers shared multi-horizon parameters."""
    rng = np.random.default_rng(5)
    position, velocity = rng.normal(0, 10, (100, 2)), rng.normal(0, 2, (100, 2))
    anchors = rng.normal(0, 12, (100, 3, 2))
    target = np.einsum("nkc,k->nc", anchors, [.2, .3, .5])
    truth = frozen_prediction(position, velocity, target, np.array([1, 2, 3]), .6, .12)
    args = (position, velocity, anchors, truth, np.array(["a"]*50+["b"]*50), (0, 1, 2), TargetDynamicsConfig())
    a, b = fit_cell(*args), fit_cell(*args)
    assert a == b
    assert a["status"] == "ok"
    assert a["gamma"] == pytest.approx(.6, abs=1e-3)
    assert a["kappa"] == pytest.approx(.12, abs=1e-3)
    np.testing.assert_allclose(a["weights"], [.2, .3, .5], atol=1e-3)


def test_missing_cells_explicit_fallback_and_future_free_api():
    """No target labels enter prediction; unsupported groups remain visibly unavailable."""
    rng = np.random.default_rng(9)
    n = 40
    pos, vel, anchors = rng.normal(size=(n, 2)), rng.normal(size=(n, 2)), rng.normal(size=(n, 3, 2))
    truth = frozen_prediction(pos, vel, anchors[:, 0], np.array([1, 2, 3]), .5, .1)
    groups, states = np.full(n, "center_back"), np.full(n, "mid_low_block")
    model = fit_target_model(pos, vel, anchors, truth, groups, states, np.full(n, "training-only"), "region")
    before, status = predict_target_model(pos, vel, anchors, groups, states, model)
    truth[:] = 1e6
    after, _ = predict_target_model(pos, vel, anchors, groups, states, model)
    np.testing.assert_array_equal(before, after)
    assert set(status) == {"group_fallback"}
    missing, status = predict_target_model(pos, vel, anchors, np.full(n, "forward"), states, model)
    assert np.isnan(missing).all() and set(status) == {"unavailable"}


def test_joint_intercept_trained_without_holdout_and_correct_sign():
    """Directional drift is learned in training, not from other folds' test residuals."""
    train, test = _phase2_samples(700), _phase2_samples(80)
    signs = np.where(np.arange(train.size)%2, -1., 1.)
    train = replace(train, phase2=replace(train.phase2, true_positions=train.phase2.positions+train.phase2.velocities+signs[:, None]*[.2, -.1]))
    fitted = fit_intercept_null(train, signs)
    test_signs = np.ones(test.size)
    predicted = predict_intercept_null(test, test_signs, fitted)
    np.testing.assert_allclose(predicted-test.phase2.positions-test.phase2.velocities, np.tile([.2, -.1], (test.size, 1)), atol=1e-9)
    changed = replace(test, phase2=replace(test.phase2, true_positions=np.full_like(test.phase2.true_positions, 1e6)))
    np.testing.assert_array_equal(predict_intercept_null(changed, test_signs, fitted), predicted)


def test_legacy_A_unchanged_and_D_not_E():
    """The additive closeout exactly preserves A and names the new intercept E."""
    train, test = _phase2_samples(600), _phase2_samples(80)
    old = predict_strong_model_suite(test, fit_strong_model_suite(train))
    output = fit_closeout(train, np.ones(train.size), test, np.ones(test.size))
    np.testing.assert_allclose(output["comparisons"]["A"][0], old["general_kinematic"], atol=1e-12)
    np.testing.assert_allclose(output["comparisons"]["A"][1], old["phase2_interaction"], atol=1e-12)
    assert set(output["comparisons"]) == set("ABCDE")


def test_scene_anchors_use_only_supplied_frame_and_exclude_redundant_protection():
    """The target interface has no access to future frames or anonymous matching."""
    anchors = scene_anchors(np.array([20., 30.]), np.array([1., 0.]), "center_back",
                            np.array([[20., 30.], [25., 35.]]), np.array([[30., 30.], [40., 20.]]),
                            np.array([35., 25.]), 0., SCALE_CANDIDATES[2])
    assert anchors.shape == (3, 2)
    np.testing.assert_array_equal(anchors[1], [35, 25])
