"""Ball trajectory diagnostics with explicit future-touch information bounds."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .config import TrajectoryBaselineConfig
from .defensive_forces import GameArrays
from .trajectory_baseline import fit_centered_kinematics


@dataclass(frozen=True)
class BallPrediction:
    """One raw ball endpoint prediction with its information-set label."""

    position: np.ndarray
    mode: str
    touch_count: int
    last_touch_index: int | None


def predict_ball_constant_velocity(
    game: GameArrays,
    start_index: int,
    target_index: int,
    config: TrajectoryBaselineConfig | None = None,
) -> BallPrediction:
    """Predict the ball using history available at the forecast origin only."""
    settings = config or TrajectoryBaselineConfig()
    anchor, velocity = _causal_ball_state(game, start_index, settings)
    duration = float(game.timestamp[target_index] - game.timestamp[start_index])
    return BallPrediction(
        position=anchor + velocity * duration,
        mode="online_causal_cv",
        touch_count=0,
        last_touch_index=None,
    )


def predict_ball_with_observed_touch_resets(
    game: GameArrays,
    start_index: int,
    target_index: int,
    observed_touch_indices: Sequence[int],
    config: TrajectoryBaselineConfig | None = None,
) -> BallPrediction:
    """Return a retrospective endpoint conditional on observed future touches.

    The method deliberately uses touch observations inside the prediction
    window. It is an explanatory upper-bound diagnostic and must never be
    presented as an online forecast.
    """
    settings = config or TrajectoryBaselineConfig()
    touches = sorted({
        int(index) for index in observed_touch_indices
        if start_index < int(index) <= target_index
        and game.period[int(index)] == game.period[start_index]
    })
    if not touches:
        return predict_ball_constant_velocity(
            game, start_index, target_index, settings
        )
    last_touch = touches[-1]
    anchor, velocity = _causal_ball_state(game, last_touch, settings)
    duration = float(game.timestamp[target_index] - game.timestamp[last_touch])
    return BallPrediction(
        position=anchor + velocity * duration,
        mode="retrospective_observed_touch_conditioned",
        touch_count=len(touches),
        last_touch_index=last_touch,
    )


def _causal_ball_state(
    game: GameArrays,
    index: int,
    config: TrajectoryBaselineConfig,
) -> tuple[np.ndarray, np.ndarray]:
    """Estimate ball state from native timestamps no later than one index."""
    anchor = game.ball[index]
    if not np.all(np.isfinite(anchor)):
        raise ValueError("Ball position is unavailable at the requested anchor")
    start = int(np.searchsorted(
        game.timestamp,
        game.timestamp[index] - config.cv_history_seconds - 1e-9,
        side="left",
    ))
    same_period = game.period[start : index + 1] == game.period[index]
    times = game.timestamp[start : index + 1][same_period]
    positions = game.ball[start : index + 1][same_period]
    try:
        fit = fit_centered_kinematics(
            times,
            positions,
            degree=1,
            max_speed=config.ball_max_speed,
            max_acceleration=config.ball_max_acceleration,
        )
        velocity = fit.velocity
    except ValueError:
        velocity = np.zeros(2, dtype=float)
    return anchor.copy(), velocity
