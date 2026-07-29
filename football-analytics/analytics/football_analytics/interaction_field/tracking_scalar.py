"""Scalar player-influence fields for one continuous-tracking frame."""

from __future__ import annotations

from typing import Any

import numpy as np

from ..config import InteractionFieldConfig
from ..tracking.models import TrackingFrame
from .model import gaussian_player_influence


def compute_tracking_scalar_fields(
    frame: TrackingFrame,
    home_team: str,
    away_team: str,
    config: InteractionFieldConfig,
) -> dict[str, Any]:
    """Return home, away, and normalized advantage scalar grids."""
    config.validate()
    x_values = np.linspace(0, config.pitch_length, config.grid_x)
    y_values = np.linspace(0, config.pitch_width, config.grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    home_field = np.zeros_like(x_grid, dtype=float)
    away_field = np.zeros_like(x_grid, dtype=float)
    home_count = 0
    away_count = 0
    for player in frame.players:
        if not player.position_valid:
            continue
        influence = gaussian_player_influence(
            x_grid,
            y_grid,
            player.x,
            player.y,
            config,
            vx=player.vx,
            vy=player.vy,
        )
        if player.team_name == home_team:
            home_field += influence
            home_count += 1
        elif player.team_name == away_team:
            away_field += influence
            away_count += 1
    if not home_count or not away_count:
        return {
            "available": False,
            "reason": "Both mapped teams need valid player positions.",
        }
    advantage = (home_field - away_field) / (
        home_field + away_field + config.epsilon
    )
    return {
        "available": True,
        "grid": {
            "x": np.round(x_values, 3).tolist(),
            "y": np.round(y_values, 3).tolist(),
        },
        "home_field": np.round(_normalize_positive(home_field), 3).tolist(),
        "away_field": np.round(_normalize_positive(away_field), 3).tolist(),
        "advantage_field": np.round(
            np.clip(advantage, -1, 1), 3
        ).tolist(),
        "home_player_count": home_count,
        "away_player_count": away_count,
        "parameters": config.to_dict(),
        "limitations": [
            "This is an experimental scalar influence model.",
            "It is not a physical flow field or a validated player rating.",
        ],
    }


def _normalize_positive(field: np.ndarray) -> np.ndarray:
    """Normalize a non-negative team field for stable browser coloring."""
    maximum = float(np.max(field))
    return field / maximum if maximum > 0 else field
