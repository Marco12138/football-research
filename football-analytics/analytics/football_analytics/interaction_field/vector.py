"""Distance-weighted player-motion vector field."""

from __future__ import annotations

from typing import Any

import numpy as np

from ..config import VectorFieldConfig
from ..tracking.models import TrackingFrame


def compute_motion_vector_field(
    frame: TrackingFrame,
    config: VectorFieldConfig | None = None,
    team_name: str | None = None,
) -> dict[str, Any]:
    """Aggregate nearby player velocities into a two-dimensional vector grid.

    At each grid point, player velocities are averaged using a Gaussian-style
    distance weight. The output is a football player-motion trend, not a
    physical fluid simulation. Velocity units remain metres per second.
    """
    settings = config or VectorFieldConfig()
    settings.validate()
    players = [
        player
        for player in frame.players
        if player.position_valid
        and player.vx is not None
        and player.vy is not None
        and (team_name is None or player.team_name == team_name)
    ]
    if not players:
        return {
            "available": False,
            "reason": "No valid player velocity observations support a vector field.",
            "parameters": settings.to_dict(),
        }
    x_values = np.linspace(0, settings.pitch_length, settings.grid_x)
    y_values = np.linspace(0, settings.pitch_width, settings.grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    weighted_u = np.zeros_like(x_grid, dtype=float)
    weighted_v = np.zeros_like(x_grid, dtype=float)
    total_weight = np.zeros_like(x_grid, dtype=float)
    for player in players:
        distance = np.hypot(x_grid - player.x, y_grid - player.y)
        scaled = np.power(
            distance / settings.influence_radius,
            settings.decay_exponent,
        )
        weight = np.exp(-0.5 * scaled)
        weighted_u += weight * float(player.vx)
        weighted_v += weight * float(player.vy)
        total_weight += weight
    denominator = np.maximum(total_weight, settings.minimum_weight)
    u_field = np.where(
        total_weight >= settings.minimum_weight,
        weighted_u / denominator,
        0.0,
    )
    v_field = np.where(
        total_weight >= settings.minimum_weight,
        weighted_v / denominator,
        0.0,
    )
    magnitude = np.hypot(u_field, v_field)
    return {
        "available": True,
        "grid": {
            "x": np.round(x_values, 3).tolist(),
            "y": np.round(y_values, 3).tolist(),
        },
        "u": np.round(u_field, 3).tolist(),
        "v": np.round(v_field, 3).tolist(),
        "magnitude": np.round(magnitude, 3).tolist(),
        "contributing_player_count": len(players),
        "team_name": team_name,
        "units": "metres_per_second",
        "parameters": settings.to_dict(),
        "limitations": [
            "This is a distance-weighted player-motion aggregation.",
            "It is not a physical fluid vector field.",
        ],
    }
