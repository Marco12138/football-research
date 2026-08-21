"""Tests for explicit online and retrospective ball prediction modes."""

from __future__ import annotations

import numpy as np

from football_analytics.defensive_forces import GameArrays
from football_analytics.touch_aware_ball import (
    predict_ball_constant_velocity,
    predict_ball_with_observed_touch_resets,
)


def _game() -> GameArrays:
    timestamps = np.arange(11, dtype=float) / 10.0
    ball = np.column_stack([timestamps * 10, np.zeros_like(timestamps)])
    ball[6:, 1] = np.arange(5) * 4
    return GameArrays(
        game_id="ball-test",
        frame=np.arange(11),
        period=np.ones(11, dtype=int),
        timestamp=timestamps,
        player_ids=["Home-1"],
        teams=["Home"],
        xy=np.zeros((11, 1, 2), dtype=float),
        ball=ball,
        fps=10.0,
    )


def test_no_future_touch_preserves_online_cv() -> None:
    """The touch-conditioned helper must reduce to CV without a future touch."""
    game = _game()
    online = predict_ball_constant_velocity(game, 5, 10)
    conditioned = predict_ball_with_observed_touch_resets(game, 5, 10, [])
    np.testing.assert_allclose(conditioned.position, online.position)
    assert conditioned.mode == "online_causal_cv"


def test_observed_touch_is_explicitly_retrospective() -> None:
    """A reset may change the endpoint only with an explicit retrospective label."""
    result = predict_ball_with_observed_touch_resets(_game(), 5, 10, [6])
    assert result.touch_count == 1
    assert result.last_touch_index == 6
    assert result.mode == "retrospective_observed_touch_conditioned"
