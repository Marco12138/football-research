"""Versioned player-interaction fields for event-time positions."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from ..config import InteractionFieldConfig
from ..domain import MatchInfo


def gaussian_player_influence(
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    x: float,
    y: float,
    config: InteractionFieldConfig,
    vx: float | None = None,
    vy: float | None = None,
    direction_x: float | None = None,
    direction_y: float | None = None,
) -> np.ndarray:
    """Calculate one player's isotropic or direction-aware scalar influence."""
    config.validate()
    speed = (
        float(np.hypot(vx, vy))
        if vx is not None and vy is not None
        else 0.0
    )
    speed_scale = 1 + config.speed_weight * min(speed / config.max_speed, 1.0)
    sigma_perpendicular = config.influence_radius * speed_scale

    heading = _unit_heading(vx, vy, direction_x, direction_y)
    if heading is None:
        distance_sq = (x_grid - x) ** 2 + (y_grid - y) ** 2
        radial = distance_sq / max(sigma_perpendicular**2, config.epsilon)
    else:
        hx, hy = heading
        dx = x_grid - x
        dy = y_grid - y
        parallel = dx * hx + dy * hy
        perpendicular = -dx * hy + dy * hx
        sigma_parallel = sigma_perpendicular * (1 + config.direction_weight)
        radial = (
            parallel**2 / max(sigma_parallel**2, config.epsilon)
            + perpendicular**2 / max(sigma_perpendicular**2, config.epsilon)
        )

    powered = np.power(np.maximum(radial, 0.0), config.decay_exponent / 2)
    return np.exp(-0.5 * powered)


def compute_interaction_field(
    events: pd.DataFrame,
    three_sixty: dict[str, dict[str, Any]],
    match: MatchInfo,
    config: InteractionFieldConfig,
) -> dict[str, Any]:
    """Aggregate linked StatsBomb 360 frames into home, away, and advantage grids."""
    config.validate()
    linked = events.loc[events["event_id"].isin(three_sixty)].copy()
    if linked.empty:
        return {
            "available": False,
            "reason": "No selected events have a matching player-position frame.",
            "parameters": config.to_dict(),
        }

    priority = linked["event_type"].eq("Shot") | (
        linked["event_type"].eq("Pass")
        & linked["pass_type"].isin(["Corner", "Free Kick"])
    )
    selected = _sample_frames(
        linked,
        config.max_frames,
        priority_mask=priority,
    )
    x_values = np.linspace(0, config.pitch_length, config.grid_x)
    y_values = np.linspace(0, config.pitch_width, config.grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    home_total = np.zeros_like(x_grid, dtype=float)
    away_total = np.zeros_like(x_grid, dtype=float)
    valid_frames = 0
    speed_observations = 0
    direction_observations = 0
    position_prior_observations = 0
    global_default_observations = 0

    for _, event in selected.iterrows():
        frame = three_sixty[str(event["event_id"])]
        event_team = str(event["team"])
        mirror = event_team == match.away_team
        home_frame = np.zeros_like(x_grid, dtype=float)
        away_frame = np.zeros_like(x_grid, dtype=float)
        located_players = 0
        frame_players: list[dict[str, Any]] = []

        for player in frame.get("freeze_frame", []):
            location = player.get("location")
            if not _has_xy(location):
                continue
            px, py = float(location[0]), float(location[1])
            vx = _optional_float(player.get("vx"))
            vy = _optional_float(player.get("vy"))
            direction_x = _optional_float(player.get("direction_x"))
            direction_y = _optional_float(player.get("direction_y"))
            if vx is not None and vy is not None:
                speed_observations += 1
            if direction_x is not None and direction_y is not None:
                direction_observations += 1

            if mirror:
                px, py = config.pitch_length - px, config.pitch_width - py
                vx = -vx if vx is not None else None
                vy = -vy if vy is not None else None
                direction_x = -direction_x if direction_x is not None else None
                direction_y = -direction_y if direction_y is not None else None

            player_team = (
                event_team
                if bool(player.get("teammate"))
                else _opponent_team(event_team, match)
            )
            if config.model_version == "v1":
                influence = gaussian_player_influence(
                    x_grid,
                    y_grid,
                    px,
                    py,
                    config,
                    vx=vx,
                    vy=vy,
                    direction_x=direction_x,
                    direction_y=direction_y,
                )
                if player_team == match.home_team:
                    home_frame += influence
                elif player_team == match.away_team:
                    away_frame += influence
            else:
                calibration_source = (
                    "position_prior" if bool(player.get("keeper")) else "global_default"
                )
                position_prior_observations += int(
                    calibration_source == "position_prior"
                )
                global_default_observations += int(
                    calibration_source == "global_default"
                )
                frame_players.append(
                    {
                        "id": len(frame_players),
                        "team": player_team,
                        "x": px,
                        "y": py,
                        "reaction_time": (
                            0.5 if calibration_source == "position_prior"
                            else config.reaction_time
                        ),
                        "effective_speed": (
                            5.0 if calibration_source == "position_prior"
                            else config.effective_speed
                        ),
                        "calibration": {"source": calibration_source},
                    }
                )
            located_players += 1

        if located_players:
            if config.model_version == "v2":
                control = _arrival_time_fields(
                    frame_players, match, config
                )
                home_frame = control["home_field"]
                away_frame = control["away_field"]
            home_total += home_frame
            away_total += away_frame
            valid_frames += 1

    if not valid_frames:
        return {
            "available": False,
            "reason": "Matching frames contain no usable player coordinates.",
            "parameters": config.to_dict(),
        }

    home_field = home_total / valid_frames
    away_field = away_total / valid_frames
    advantage = (
        home_field - away_field
        if config.model_version == "v2"
        else (home_field - away_field)
        / (home_field + away_field + config.epsilon)
    )
    return {
        "available": True,
        "model_name": (
            "Arrival-time pitch control v2"
            if config.model_version == "v2"
            else "Gaussian scalar interaction field v1"
        ),
        "frame_count_available": int(len(linked)),
        "frame_count_used": int(valid_frames),
        "aggregation": (
            "Arithmetic mean of deterministic event-time freeze-frame fields; "
            f"maximum {config.max_frames} frames."
        ),
        "coordinate_orientation": (
            f"{match.home_team} attacks left to right; away-team event frames "
            "are rotated 180 degrees."
        ),
        "parameters": config.to_dict(),
        "data_support": {
            "speed_observations": speed_observations,
            "direction_observations": direction_observations,
            "speed_effect_active": bool(speed_observations and config.speed_weight),
            "direction_effect_active": bool(
                direction_observations and config.direction_weight
            ),
            "calibration_source": (
                "position_prior_and_global_default"
                if config.model_version == "v2"
                else None
            ),
            "position_prior_observations": position_prior_observations,
            "global_default_observations": global_default_observations,
        },
        "x": np.round(x_values, 4).tolist(),
        "y": np.round(y_values, 4).tolist(),
        "home_field": np.round(home_field, 5).tolist(),
        "away_field": np.round(away_field, 5).tolist(),
        "advantage_field": np.round(np.clip(advantage, -1, 1), 5).tolist(),
        "summary": {
            "home_advantage_area_rate": round(float(np.mean(advantage > 0.1)), 4),
            "away_advantage_area_rate": round(float(np.mean(advantage < -0.1)), 4),
            "contested_area_rate": round(float(np.mean(np.abs(advantage) <= 0.1)), 4),
            "mean_advantage": round(float(np.mean(advantage)), 4),
        },
        "limitations": [
            "This is a scalar influence model, not a physical fluid-flow field.",
            "StatsBomb 360 is an event-time visible-area snapshot, not continuous tracking.",
            (
                "Anonymous 360 players use global arrival-time defaults; observed goalkeepers use the goalkeeper position prior."
                if config.model_version == "v2"
                else "Speed and orientation weights have no effect when those observations are absent."
            ),
            "The model has not been calibrated as a professional player-evaluation standard.",
        ],
    }


def compute_interaction_animation(
    events: pd.DataFrame,
    three_sixty: dict[str, dict[str, Any]],
    match: MatchInfo,
    config: InteractionFieldConfig,
) -> dict[str, Any]:
    """Build chronological event-snapshot fields for browser playback.

    StatsBomb 360 contains event-time freeze frames rather than continuous
    tracking.  The payload therefore preserves observed snapshots and does not
    interpolate unobserved player trajectories.
    """
    config.validate()
    linked = events.loc[events["event_id"].isin(three_sixty)].copy()
    if linked.empty:
        return {
            "available": False,
            "reason": "No selected events have a matching player-position frame.",
            "frames": [],
        }

    priority = linked["event_type"].eq("Shot") | (
        linked["event_type"].eq("Pass")
        & linked["pass_type"].isin(["Corner", "Free Kick"])
    )
    selected = _sample_frames(
        linked,
        config.max_frames,
        priority_mask=priority,
    )
    animation_grid_x = min(config.grid_x, 60)
    animation_grid_y = min(config.grid_y, 40)
    x_values = np.linspace(0, config.pitch_length, animation_grid_x)
    y_values = np.linspace(0, config.pitch_width, animation_grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    frames: list[dict[str, Any]] = []
    dropped_frames = 0

    for _, event in selected.iterrows():
        event_id = str(event["event_id"])
        frame = three_sixty[event_id]
        event_team = str(event["team"])
        mirror = event_team == match.away_team
        home_field = np.zeros_like(x_grid, dtype=float)
        away_field = np.zeros_like(x_grid, dtype=float)
        players: list[dict[str, Any]] = []

        for player_index, player in enumerate(frame.get("freeze_frame", [])):
            location = player.get("location")
            if not _has_xy(location):
                continue
            px, py = float(location[0]), float(location[1])
            vx = _optional_float(player.get("vx"))
            vy = _optional_float(player.get("vy"))
            direction_x = _optional_float(player.get("direction_x"))
            direction_y = _optional_float(player.get("direction_y"))
            if mirror:
                px, py = config.pitch_length - px, config.pitch_width - py
                vx = -vx if vx is not None else None
                vy = -vy if vy is not None else None
                direction_x = -direction_x if direction_x is not None else None
                direction_y = -direction_y if direction_y is not None else None

            player_team = (
                event_team
                if bool(player.get("teammate"))
                else _opponent_team(event_team, match)
            )
            players.append(
                {
                    "id": player_index,
                    "team": player_team,
                    "x": round(px, 3),
                    "y": round(py, 3),
                    "actor": bool(player.get("actor")),
                    "keeper": bool(player.get("keeper")),
                }
            )
            if config.model_version == "v1":
                influence = gaussian_player_influence(
                    x_grid,
                    y_grid,
                    px,
                    py,
                    config,
                    vx=vx,
                    vy=vy,
                    direction_x=direction_x,
                    direction_y=direction_y,
                )
                if player_team == match.home_team:
                    home_field += influence
                elif player_team == match.away_team:
                    away_field += influence

        if not players:
            dropped_frames += 1
            continue

        if config.model_version == "v2":
            control = _arrival_time_fields(
                players,
                match,
                replace(
                    config,
                    grid_x=animation_grid_x,
                    grid_y=animation_grid_y,
                ),
            )
            home_field = control["home_field"]
            away_field = control["away_field"]
            advantage = control["advantage_field"]
        else:
            advantage = (home_field - away_field) / (
                home_field + away_field + config.epsilon
            )
        ball_x = _optional_float(event.get("location_x"))
        ball_y = _optional_float(event.get("location_y"))
        end_x = _optional_float(event.get("end_location_x"))
        end_y = _optional_float(event.get("end_location_y"))
        if mirror and ball_x is not None and ball_y is not None:
            ball_x = config.pitch_length - ball_x
            ball_y = config.pitch_width - ball_y
        if mirror and end_x is not None and end_y is not None:
            end_x = config.pitch_length - end_x
            end_y = config.pitch_width - end_y
        frames.append(
            {
                "event_id": event_id,
                "event_index": _optional_int(event.get("index")),
                "elapsed_seconds": round(
                    float(event.get("elapsed_seconds") or 0), 3
                ),
                "period": _optional_int(event.get("period")),
                "event_type": _optional_text(event.get("event_type")),
                "event_team": event_team,
                "event_player": _optional_text(event.get("player")),
                "event_recipient": _optional_text(
                    event.get("pass_recipient")
                ),
                "event_end": (
                    {"x": round(end_x, 3), "y": round(end_y, 3)}
                    if end_x is not None and end_y is not None
                    else None
                ),
                "ball": (
                    {"x": round(ball_x, 3), "y": round(ball_y, 3)}
                    if ball_x is not None and ball_y is not None
                    else None
                ),
                "players": players,
                "advantage_field": np.round(
                    np.clip(advantage, -1, 1), 4
                ).tolist(),
            }
        )

    if not frames:
        return {
            "available": False,
            "reason": "Matching frames contain no usable player coordinates.",
            "frames": [],
        }
    return {
        "available": True,
        "model_name": (
            "Arrival-time pitch control v2"
            if config.model_version == "v2"
            else "Gaussian scalar interaction field v1"
        ),
        "playback_mode": "Observed event-time snapshots; no trajectory interpolation.",
        "frame_count_available": int(len(linked)),
        "frame_count_used": len(frames),
        "dropped_frame_count": dropped_frames,
        "grid": {
            "x": animation_grid_x,
            "y": animation_grid_y,
            "pitch_length": config.pitch_length,
            "pitch_width": config.pitch_width,
        },
        "teams": {
            "home": match.home_team,
            "away": match.away_team,
        },
        "parameters": config.to_dict(),
        "frames": frames,
        "limitations": [
            "Playback advances through observed StatsBomb 360 event snapshots.",
            "Player motion between snapshots is unknown and is not interpolated.",
            "Only players inside the provider's visible area appear in each frame.",
            (
                "Anonymous 360 players use global arrival-time defaults; observed goalkeepers use the goalkeeper position prior."
                if config.model_version == "v2"
                else "v1 uses Gaussian influence with the configured radius and decay."
            ),
            "The color layer is a scalar influence difference, not a velocity vector field.",
        ],
    }


def _arrival_time_fields(
    players: list[dict[str, Any]],
    match: MatchInfo,
    config: InteractionFieldConfig,
) -> dict[str, Any]:
    """Compute v2 fields with explicit defaults for anonymous 360 players."""
    from .pitch_control import compute_arrival_time_pitch_control

    calibrated = []
    for player in players:
        keeper = bool(player.get("keeper"))
        calibrated.append(
            {
                **player,
                "reaction_time": player.get(
                    "reaction_time", 0.5 if keeper else config.reaction_time
                ),
                "effective_speed": player.get(
                    "effective_speed", 5.0 if keeper else config.effective_speed
                ),
                "calibration": player.get(
                    "calibration",
                    {
                        "source": "position_prior" if keeper else "global_default"
                    },
                ),
            }
        )
    return compute_arrival_time_pitch_control(
        calibrated, match.home_team, match.away_team, config
    )


def _sample_frames(
    events: pd.DataFrame,
    max_frames: int,
    priority_mask: pd.Series | None = None,
) -> pd.DataFrame:
    """Sample deterministically while retaining coach-facing key events."""
    if len(events) <= max_frames:
        return events
    if priority_mask is None:
        positions = np.linspace(0, len(events) - 1, max_frames, dtype=int)
        return events.iloc[np.unique(positions)].copy()

    aligned_priority = priority_mask.reindex(events.index, fill_value=False)
    priority_positions = np.flatnonzero(aligned_priority.to_numpy())
    if len(priority_positions) >= max_frames:
        keep = np.linspace(
            0,
            len(priority_positions) - 1,
            max_frames,
            dtype=int,
        )
        return events.iloc[priority_positions[np.unique(keep)]].copy()

    remaining = max_frames - len(priority_positions)
    ordinary_positions = np.flatnonzero(~aligned_priority.to_numpy())
    sampled_ordinary = ordinary_positions[
        np.unique(
            np.linspace(
                0,
                len(ordinary_positions) - 1,
                remaining,
                dtype=int,
            )
        )
    ]
    selected_positions = np.sort(
        np.unique(np.concatenate([priority_positions, sampled_ordinary]))
    )
    return events.iloc[selected_positions].copy()


def _unit_heading(
    vx: float | None,
    vy: float | None,
    direction_x: float | None,
    direction_y: float | None,
) -> tuple[float, float] | None:
    """Return a normalized heading from velocity or explicit direction."""
    candidates = ((direction_x, direction_y), (vx, vy))
    for x_value, y_value in candidates:
        if x_value is None or y_value is None:
            continue
        length = float(np.hypot(x_value, y_value))
        if length > 1e-9:
            return float(x_value / length), float(y_value / length)
    return None


def _opponent_team(event_team: str, match: MatchInfo) -> str:
    """Map an event actor's team to the opposing match team."""
    return match.away_team if event_team == match.home_team else match.home_team


def _has_xy(value: Any) -> bool:
    """Return whether a position contains two numeric coordinates."""
    return (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )


def _optional_float(value: Any) -> float | None:
    """Convert optional provider values to floats."""
    try:
        return (
            float(value)
            if value is not None and not pd.isna(value)
            else None
        )
    except (TypeError, ValueError):
        return None


def _optional_int(value: Any) -> int | None:
    """Convert optional provider values to integers."""
    try:
        return int(value) if value is not None and not pd.isna(value) else None
    except (TypeError, ValueError):
        return None


def _optional_text(value: Any) -> str | None:
    """Convert optional provider values to non-empty strings."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None
