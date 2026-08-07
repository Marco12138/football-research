"""Tests for the phase-1 defensive gravity/repulsion force model."""

from __future__ import annotations

import numpy as np
import pytest

from football_analytics.defensive_forces import (
    FORCE_NAMES,
    GameArrays,
    build_samples,
    fit_ridge,
    force_features,
    infer_possession,
    rollout_positions,
    PITCH_WIDTH,
    PITCH_LENGTH,
)


def _toy_game(n: int = 200) -> GameArrays:
    """Small synthetic 4v4 game with an observed ball."""
    rng = np.random.default_rng(7)
    frame = np.arange(n)
    period = np.ones(n, dtype=int)
    timestamp = frame / 25.0
    p = 8
    xy = rng.uniform([10, 10], [100, 60], size=(n, p, 2))
    # smooth paths so velocities are derivable
    for k in range(p):
        xy[:, k, 0] = np.convolve(xy[:, k, 0], np.ones(15) / 15, mode="same")
        xy[:, k, 1] = np.convolve(xy[:, k, 1], np.ones(15) / 15, mode="same")
    player_ids = [f"Home-{i+1}" for i in range(4)] + [f"Away-{i+1}" for i in range(4)]
    teams = ["Home"] * 4 + ["Away"] * 4
    ball = xy[:, 0].copy() + rng.normal(0, 0.5, size=(n, 2))  # near Home-1
    return GameArrays(
        game_id="toy",
        frame=frame,
        period=period,
        timestamp=timestamp,
        player_ids=player_ids,
        teams=teams,
        xy=xy,
        ball=ball,
    )


def test_infer_possession_nearest_team_and_hold():
    game = _toy_game()
    possession = infer_possession(game)
    assert (possession == "Home").mean() > 0.8  # ball glued to Home-1
    # ball gap shorter than hold window keeps possession
    game.ball[50:80] = np.nan
    possession2 = infer_possession(game)
    assert possession2[60] == "Home"
    # long gap clears possession
    game.ball[50:150] = np.nan
    possession3 = infer_possession(game)
    assert possession3[120] is None


def test_force_features_direction_and_decay():
    pos = np.array([50.0, 40.0])
    vel = np.array([1.0, 0.0])
    teammates = np.array([[50.0, 40.0], [52.0, 40.0]])  # self + nearby mate
    opponents = np.array([[60.0, 40.0], [70.0, 70.0]])
    ball = np.array([80.0, 40.0])
    feats = force_features(pos, vel, teammates, opponents, ball)
    assert feats.shape == (2 * len(FORCE_NAMES),)
    block = feats.reshape(len(FORCE_NAMES), 2)
    # damping opposes velocity
    assert block[0, 0] < 0 and abs(block[0, 1]) < 1e-9
    # ball attraction points toward +x
    assert block[1, 0] > 0 and abs(block[1, 1]) < 1e-6
    # nearest opponent attraction points toward +x
    assert block[2, 0] > 0
    # teammate repulsion points away (-x)
    assert block[3, 0] < 0
    # decay: a far ball contributes less than a near ball
    near = force_features(pos, vel, teammates, opponents, np.array([51.0, 40.0]))
    assert near.reshape(len(FORCE_NAMES), 2)[1, 0] > block[1, 0]


def test_force_features_missing_context_returns_none():
    assert force_features(
        np.array([np.nan, 1.0]),
        np.array([0.0, 0.0]),
        np.zeros((2, 2)),
        np.zeros((2, 2)),
        np.zeros(2),
    ) is None


def test_fit_ridge_recovers_known_coefficient():
    rng = np.random.default_rng(3)
    n = 2000
    X = np.zeros((n, 2 * len(FORCE_NAMES)))
    X[:, :] = rng.normal(0, 1, size=X.shape)
    true_coef = np.array([0.3, -0.2, 0.1, 0.05, -0.1, 0.2])
    block = X.reshape(n, len(FORCE_NAMES), 2)
    y = (block * true_coef[None, :, None]).sum(axis=1)
    coef = fit_ridge(X, y, alpha=1e-6)
    assert np.allclose(coef, true_coef, atol=0.02)


def test_build_samples_only_defending_outfield():
    game = _toy_game()
    groups = {pid: "midfielder" for pid in game.player_ids}
    possession = np.array(["Home"] * game.frame.shape[0], dtype=object)
    samples = build_samples(game, groups, possession, env_lag=20, step=10)
    players = set(samples["midfielder"]["player"].tolist())
    assert players and all(pid.startswith("Away") for pid in players)


def test_rollout_dead_reckoning_baseline_shape():
    game = _toy_game(n=300)
    groups = {pid: "midfielder" for pid in game.player_ids}
    possession = np.array(["Home"] * game.frame.shape[0], dtype=object)
    coefficients = {"midfielder": np.zeros(len(FORCE_NAMES))}
    caps = {"midfielder": 1000.0}  # no clamping; isolate coefficient effect
    summary = rollout_positions(
        game, groups, possession, coefficients, caps, env_lag=20, step=50
    )
    result = summary["midfielder"]
    assert result["samples"] > 0
    # zero coefficients collapse the model onto dead reckoning
    assert result["rmse_model"] == pytest.approx(
        result["rmse_dead_reckoning"], rel=1e-6
    )
