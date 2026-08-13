"""Phase-2 metre-space, possession, gating, and metric tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from football_analytics.defensive_forces import (
    PITCH_LENGTH,
    PITCH_WIDTH,
    GameArrays,
    derive_velocities,
)
from football_analytics.defensive_forces_phase2 import (
    PHASE2_FORCE_NAMES,
    Phase2Samples,
    fit_model_suite,
    evaluate_model_suite,
    infer_possession_event_first,
    phase2_force_features,
    pitch_control_grid,
    to_display_point,
)
from football_analytics.defensive_sequence import choose_key_shot, list_shot_anchors


def _game(n: int = 80) -> GameArrays:
    frame = np.arange(n)
    xy = np.full((n, 4, 2), np.nan)
    xy[:, 0] = [30.0, 30.0]
    xy[:, 1] = [35.0, 36.0]
    xy[:, 2] = [60.0, 30.0]
    xy[:, 3] = [65.0, 36.0]
    ball = np.full((n, 2), [30.5, 30.0])
    return GameArrays(
        game_id="toy",
        frame=frame,
        period=np.ones(n, dtype=int),
        timestamp=frame / 25.0,
        player_ids=["Home-1", "Home-2", "Away-1", "Away-2"],
        teams=["Home", "Home", "Away", "Away"],
        xy=xy,
        ball=ball,
    )


def test_metrica_metric_and_display_coordinates_are_separate() -> None:
    """Display scaling must not alter metre-space speed or force distance."""
    assert PITCH_LENGTH == 105.0
    assert PITCH_WIDTH == 68.0
    assert to_display_point([105.0, 68.0]) == [120.0, 80.0]
    xy = np.zeros((30, 1, 2), dtype=float)
    xy[:, 0, 0] = np.arange(30) * 0.4
    velocity = derive_velocities(xy, window=1)
    assert np.isclose(velocity[10, 0, 0], 10.0)
    ten_hz = derive_velocities(xy, window=1, fps=10.0)
    assert np.isclose(ten_hz[10, 0, 0], 4.0)
    result = phase2_force_features(
        np.array([20.0, 34.0]),
        np.zeros(2),
        "center_back",
        np.array([[20.0, 34.0], [22.0, 34.0]]),
        np.array([[30.0, 34.0], [40.0, 40.0], [50.0, 20.0]]),
        np.array([30.0, 34.0]),
        0.0,
    )
    assert result is not None
    assert result[0].shape == (len(PHASE2_FORCE_NAMES), 2)


def test_event_possession_wins_and_distance_is_labelled_fallback() -> None:
    game = _game()
    events = pd.DataFrame(
        [
            {
                "Team": "Away",
                "Type": "PASS",
                "Period": 1,
                "Start Frame": 10,
                "End Frame": 20,
            }
        ]
    )
    result = infer_possession_event_first(game, events, fallback_radius_metres=1.0)
    assert result.team[15] == "Away"
    assert result.source[15] == "event_rule"
    assert result.team[5] == "Home"
    assert result.source[5] == "distance_fallback"
    assert result.audit["event_distance_disagreement_frames"] > 0


def test_state_model_records_explicit_small_sample_fallback() -> None:
    n = 120
    rng = np.random.default_rng(4)
    groups = np.array(["center_back"] * n, dtype=object)
    states = np.array(["high_press"] * 10 + ["mid_low_block"] * 110, dtype=object)
    features = rng.normal(size=(n, len(PHASE2_FORCE_NAMES), 2))
    samples = Phase2Samples(
        game_id="game-a+game-b",
        horizon_frames=10,
        frame_indices=np.arange(n),
        player_indices=np.zeros(n, dtype=int),
        player_ids=np.array(["p"] * n, dtype=object),
        groups=groups,
        states=states,
        possession_sources=np.array(["event_rule"] * n, dtype=object),
        positions=np.zeros((n, 2)),
        velocities=np.zeros((n, 2)),
        true_positions=np.ones((n, 2)),
        target_dv=rng.normal(size=(n, 2)),
        phase1_features=features.copy(),
        phase2_features=features,
        ball_features=features[:, 1],
        nearest_opponent_features=features[:, 2],
    )
    suite = fit_model_suite(samples, min_state_samples=50)
    fallbacks = suite["phase2"]["fallbacks"]
    assert any(
        item["state"] == "high_press"
        and item["fallback"] == "position_group_model"
        for item in fallbacks
    )


def test_model_suite_keeps_all_required_baselines() -> None:
    """Evaluation must compare Phase 2 with stationary and learned baselines."""
    n = 300
    rng = np.random.default_rng(7)
    features = rng.normal(size=(n, len(PHASE2_FORCE_NAMES), 2))
    samples = Phase2Samples(
        game_id="training-a+training-b",
        horizon_frames=25,
        frame_indices=np.arange(n),
        player_indices=np.zeros(n, dtype=int),
        player_ids=np.array(["p"] * n, dtype=object),
        groups=np.array(["center_back"] * n, dtype=object),
        states=np.array(["mid_low_block"] * n, dtype=object),
        possession_sources=np.array(["event_rule"] * n, dtype=object),
        positions=np.zeros((n, 2)),
        velocities=np.full((n, 2), 0.25),
        true_positions=np.full((n, 2), 0.3),
        target_dv=np.full((n, 2), 0.05),
        phase1_features=features.copy(),
        phase2_features=features,
        ball_features=features[:, 1],
        nearest_opponent_features=features[:, 2],
    )
    rows = evaluate_model_suite(samples, fit_model_suite(samples))
    models = {row["model"] for row in rows if row["scope"] == "overall"}
    assert models == {
        "stationary",
        "constant_velocity",
        "ball_attraction",
        "nearest_opponent",
        "phase1",
        "phase2",
    }


def test_tracking_pitch_control_is_normalized_per_cell() -> None:
    """Observed player probabilities must sum to one at every grid cell."""
    control = pitch_control_grid(
        [
            {"team": "Home", "x_m": 20.0, "y_m": 30.0},
            {"team": "Away", "x_m": 80.0, "y_m": 40.0},
        ]
    )
    home = np.asarray(control["home"])
    away = np.asarray(control["away"])
    assert home.shape == (34, 52)
    assert np.max(np.abs(home + away - 1.0)) < 1e-6


def test_explicit_metrica_shot_anchor_is_stable() -> None:
    """An explicit frame selects that shot while the index remains time ordered."""
    events = pd.DataFrame(
        [
            {"Type": "SHOT", "Subtype": "ON TARGET-GOAL", "Period": 2, "Start Frame": 50, "Start Time [s]": 2.0, "Team": "Home", "From": "P9"},
            {"Type": "SHOT", "Subtype": "SAVED", "Period": 1, "Start Frame": 20, "Start Time [s]": 0.8, "Team": "Away", "From": "P2"},
        ]
    )
    assert int(choose_key_shot(events, 20)["Start Frame"]) == 20
    anchors = list_shot_anchors(events)
    assert [row["anchor_frame"] for row in anchors] == [20, 50]
    assert anchors[1]["is_goal"] is True
