"""Tests for the preregistered strong kinematic-null evaluation path."""

from __future__ import annotations

import numpy as np

from football_analytics.causal_context import calibrate_causal_context
from football_analytics.defensive_forces import GameArrays, derive_causal_velocities
from football_analytics.defensive_forces_phase2 import (
    PHASE2_FORCE_NAMES,
    Phase2Samples,
)
from football_analytics.strong_kinematic_null import (
    StrongKinematicSamples,
    derive_causal_accelerations,
    evaluate_strong_model_suite,
    fit_strong_model_suite,
    predict_strong_model_suite,
    relabel_prediction_horizon,
    shifted_correction_permutation,
    thin_by_anchor_frame,
)


def _calibration_game() -> GameArrays:
    frames = 420
    timestamps = np.arange(frames, dtype=float)
    player_ids = [f"Home-{index}" for index in range(11)] + [
        f"Away-{index}" for index in range(11)
    ]
    teams = ["Home"] * 11 + ["Away"] * 11
    xy = np.zeros((frames, 22, 2), dtype=float)
    home_x = np.array([2, 18, 21, 24, 27, 42, 47, 52, 69, 75, 82], dtype=float)
    away_x = 105.0 - home_x
    y = np.linspace(5, 63, 11)
    xy[:, :11, 0] = home_x
    xy[:, 11:, 0] = away_x
    xy[:, :11, 1] = y
    xy[:, 11:, 1] = y[::-1]
    return GameArrays(
        game_id="causal-context-toy",
        frame=np.arange(frames),
        period=np.ones(frames, dtype=int),
        timestamp=timestamps,
        player_ids=player_ids,
        teams=teams,
        xy=xy,
        ball=np.tile(np.array([52.5, 34.0]), (frames, 1)),
        fps=1.0,
    )


def _phase2_samples(n: int = 500) -> StrongKinematicSamples:
    rng = np.random.default_rng(17)
    velocity = rng.normal(0, 1.2, size=(n, 2))
    acceleration = rng.normal(0, 0.8, size=(n, 2))
    phase2_features = rng.normal(0, 0.4, size=(n, len(PHASE2_FORCE_NAMES), 2))
    duration = 1.0
    endpoint_residual = (
        -0.25 * duration * velocity
        + 0.35 * 0.5 * duration**2 * acceleration
        + 0.16 * duration * phase2_features[:, 1]
    )
    positions = rng.uniform([10, 5], [95, 63], size=(n, 2))
    truth = positions + duration * velocity + endpoint_residual
    base = Phase2Samples(
        game_id="train-a+train-b",
        horizon_frames=25,
        duration_seconds=duration,
        velocity_source="causal_history",
        frame_indices=np.arange(n),
        player_indices=np.zeros(n, dtype=int),
        player_ids=np.asarray(["Home-2"] * n, dtype=object),
        groups=np.asarray(["center_back"] * n, dtype=object),
        states=np.asarray(["mid_low_block"] * n, dtype=object),
        possession_sources=np.asarray(["event_rule"] * n, dtype=object),
        positions=positions,
        velocities=velocity,
        true_positions=truth,
        target_dv=endpoint_residual,
        phase1_features=phase2_features.copy(),
        phase2_features=phase2_features,
        ball_features=phase2_features[:, 1],
        nearest_opponent_features=phase2_features[:, 2],
        target_observed=np.ones(n, dtype=bool),
        scene_observed_ratio=np.ones(n),
    )
    return StrongKinematicSamples(base, acceleration)


def test_opening_context_is_future_invariant_and_excludes_calibration() -> None:
    """Changing post-calibration tracking cannot alter role or goal context."""
    game = _calibration_game()
    original = calibrate_causal_context(
        game, role_calibration_seconds=100.0, direction_calibration_seconds=20.0
    )
    changed_xy = game.xy.copy()
    changed_xy[101:] = changed_xy[101:, ::-1]
    changed = GameArrays(**{**game.__dict__, "xy": changed_xy})
    repeated = calibrate_causal_context(
        changed, role_calibration_seconds=100.0, direction_calibration_seconds=20.0
    )
    assert original.groups == repeated.groups
    assert original.goal_sides == repeated.goal_sides
    assert original.eligible_frame_mask.tolist() == repeated.eligible_frame_mask.tolist()
    assert not np.any(original.eligible_frame_mask[:101])
    assert np.all(original.eligible_frame_mask[101:])


def test_causal_velocity_and_acceleration_ignore_future_positions() -> None:
    """A perturbation after t must not change kinematics estimated at t."""
    time = np.arange(100, dtype=float) / 25.0
    xy = np.zeros((100, 1, 2), dtype=float)
    xy[:, 0, 0] = time**2
    period = np.ones(100, dtype=int)
    velocity = derive_causal_velocities(xy, time, period, history_seconds=0.4)
    acceleration = derive_causal_accelerations(
        velocity, time, period, history_seconds=0.8
    )
    changed = xy.copy()
    changed[61:, 0] += 1000.0
    velocity_changed = derive_causal_velocities(
        changed, time, period, history_seconds=0.4
    )
    acceleration_changed = derive_causal_accelerations(
        velocity_changed, time, period, history_seconds=0.8
    )
    assert np.allclose(velocity[:61], velocity_changed[:61], equal_nan=True)
    assert np.allclose(acceleration[:61], acceleration_changed[:61], equal_nan=True)


def test_general_kinematic_nests_cv_and_shrunk_ca() -> None:
    """Learned motion history must clear CV before interaction gets credit."""
    samples = _phase2_samples()
    suite = fit_strong_model_suite(samples, min_state_samples=50)
    rows = {row["model"]: row for row in evaluate_strong_model_suite(samples, suite)}
    assert rows["general_kinematic"]["position_rmse"] < rows["constant_velocity"]["position_rmse"]
    assert rows["phase2_interaction"]["position_rmse"] < rows["general_kinematic"]["position_rmse"]
    coefficients = suite["kinematic_models"]["general_kinematic"]["group_coefficients"]["center_back"]
    assert np.allclose(coefficients, [-0.25, 0.35], atol=0.03)


def test_raw_ca_is_exact_unshrunk_acceleration_special_case() -> None:
    """Raw CA must add exactly h-squared over two times past acceleration."""
    samples = _phase2_samples(80)
    predictions = predict_strong_model_suite(samples, fit_strong_model_suite(samples))
    expected = (
        samples.phase2.positions
        + samples.phase2.velocities
        + 0.5 * samples.accelerations
    )
    assert np.allclose(predictions["raw_ca"], expected)


def test_horizon_relabel_keeps_anchor_features_and_changes_only_truth() -> None:
    """Horizon scaling must compare a common set of causal anchor features."""
    samples = _phase2_samples(40)
    game_positions = np.zeros((80, 1, 2), dtype=float)
    game_positions[:, 0, 0] = np.arange(80) / 10.0
    phase2 = samples.phase2
    phase2 = Phase2Samples(
        **{
            **phase2.__dict__,
            "frame_indices": np.arange(40),
            "player_indices": np.zeros(40, dtype=int),
        }
    )
    source = StrongKinematicSamples(phase2, samples.accelerations)
    relabelled = relabel_prediction_horizon(
        source,
        game_positions=game_positions,
        game_periods=np.ones(80, dtype=int),
        fps=10.0,
        horizon_seconds=0.4,
    )
    assert relabelled.phase2.horizon_frames == 4
    assert np.array_equal(
        relabelled.phase2.phase2_features, source.phase2.phase2_features
    )
    assert np.allclose(
        relabelled.phase2.true_positions[:, 0], (np.arange(40) + 4) / 10.0
    )


def test_thinning_and_permutation_are_deterministic_without_row_interpolation() -> None:
    """Anchor thinning and the exploratory null must not synthesize rows."""
    samples = _phase2_samples(90)
    thinned = thin_by_anchor_frame(samples, 5)
    assert thinned.size == 18
    suite = fit_strong_model_suite(samples)
    predictions = predict_strong_model_suite(samples, suite)
    kwargs = {
        "periods_by_frame": np.ones(100, dtype=int),
        "timestamps_by_frame": np.arange(100, dtype=float),
        "replicates": 20,
        "minimum_shift_seconds": 5.0,
        "seed": 41,
    }
    first = shifted_correction_permutation(
        samples,
        predictions["general_kinematic"],
        predictions["phase2_interaction"],
        **kwargs,
    )
    second = shifted_correction_permutation(
        samples,
        predictions["general_kinematic"],
        predictions["phase2_interaction"],
        **kwargs,
    )
    assert first == second
    assert first["strict_protocol_compliant"] is False
