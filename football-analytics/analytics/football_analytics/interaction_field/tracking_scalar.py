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
    player_calibrations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return versioned team-control fields for one tracking frame."""
    config.validate()
    if config.model_version == "v2":
        return _compute_v2_tracking_fields(
            frame,
            home_team,
            away_team,
            config,
            player_calibrations or {},
        )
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
        "model_name": "Gaussian scalar interaction field v1",
        "limitations": [
            "This is an experimental scalar influence model.",
            "It is not a physical flow field or a validated player rating.",
        ],
    }


def _compute_v2_tracking_fields(
    frame: TrackingFrame,
    home_team: str,
    away_team: str,
    config: InteractionFieldConfig,
    player_calibrations: dict[str, Any],
) -> dict[str, Any]:
    """Use revision-level tracking calibrations in one v2 frame."""
    from .pitch_control import compute_arrival_time_pitch_control

    players: list[dict[str, Any]] = []
    calibrated_count = 0
    for player in frame.players:
        if not player.position_valid or player.team_name not in {
            home_team,
            away_team,
        }:
            continue
        calibration = player_calibrations.get(str(player.player_id))
        if calibration is not None:
            reaction_time = float(calibration.reaction_time)
            effective_speed = float(calibration.effective_speed)
            source = str(calibration.source)
            calibrated_count += 1
        else:
            reaction_time = config.reaction_time
            effective_speed = config.effective_speed
            source = "global_default"
        players.append(
            {
                "id": str(player.player_id),
                "team": player.team_name,
                "x": float(player.x),
                "y": float(player.y),
                "reaction_time": reaction_time,
                "effective_speed": effective_speed,
                "calibration": {"source": source},
            }
        )
    home_count = sum(row["team"] == home_team for row in players)
    away_count = sum(row["team"] == away_team for row in players)
    if not home_count or not away_count:
        return {
            "available": False,
            "reason": "Both mapped teams need valid player positions.",
        }
    field = compute_arrival_time_pitch_control(
        players, home_team, away_team, config
    )
    return {
        "available": True,
        "grid": {
            "x": np.round(field["x"], 3).tolist(),
            "y": np.round(field["y"], 3).tolist(),
        },
        "home_field": np.round(field["home_field"], 3).tolist(),
        "away_field": np.round(field["away_field"], 3).tolist(),
        "advantage_field": np.round(field["advantage_field"], 3).tolist(),
        "home_player_count": home_count,
        "away_player_count": away_count,
        "parameters": config.to_dict(),
        "model_name": "Arrival-time pitch control v2",
        "calibration_source": (
            "tracking" if calibrated_count == len(players) else "mixed_tracking_default"
        ),
        "limitations": [
            "This is an experimental scalar pitch-control estimate.",
            "Each tracking frame is calculated independently.",
            "It is not a physical flow field or a validated player rating.",
        ],
    }


def _normalize_positive(field: np.ndarray) -> np.ndarray:
    """Normalize a non-negative team field for stable browser coloring."""
    maximum = float(np.max(field))
    return field / maximum if maximum > 0 else field
