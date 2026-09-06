"""Leakage-safe role and goal-direction context for tracking experiments.

Anonymous Metrica roles are inferred only from an opening calibration window.
Provider roster roles are accepted as metadata, while the defended goal is
still inferred from an opening segment. Evaluation frames used to construct
either quantity are explicitly excluded from downstream samples.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np

from .defensive_forces import (
    DISPLAY_PITCH_LENGTH,
    DISPLAY_PITCH_WIDTH,
    PITCH_LENGTH,
    PITCH_WIDTH,
    GameArrays,
)
from .interaction_field.position_inference import _infer_team_groups


@dataclass(frozen=True)
class CausalContextCalibration:
    """Role, goal-side, eligibility, and provenance for one complete match."""

    groups: dict[str, str]
    goal_sides: dict[tuple[str, int], float]
    eligible_frame_mask: np.ndarray
    provenance: dict[str, Any]


def calibrate_causal_context(
    game: GameArrays,
    *,
    provider_groups: Mapping[str, str] | None = None,
    role_calibration_seconds: float = 300.0,
    direction_calibration_seconds: float = 30.0,
) -> CausalContextCalibration:
    """Calibrate tactical context without reading an evaluated frame's future.

    When provider positions are unavailable, broad anonymous roles are inferred
    from period-one observations in the first ``role_calibration_seconds``.
    Goal direction is inferred from the identified goalkeeper during the first
    ``direction_calibration_seconds`` and switched deterministically by period.
    All opening frames consulted by calibration are excluded from evaluation.
    """
    if role_calibration_seconds <= 0 or direction_calibration_seconds <= 0:
        raise ValueError("Calibration windows must be positive.")
    if len(game.frame) == 0:
        raise ValueError("Cannot calibrate an empty tracking match.")
    first_period = int(np.min(game.period))
    period_mask = game.period == first_period
    period_times = game.timestamp[period_mask]
    if not period_times.size or np.any(~np.isfinite(period_times)):
        raise ValueError("Opening-period timestamps are unavailable.")
    start_time = float(np.min(period_times))

    supplied = {
        str(player_id): str(group)
        for player_id, group in (provider_groups or {}).items()
        if str(player_id) in game.player_ids
    }
    role_source = "provider_roster" if supplied else "opening_tracking_geometry"
    if supplied:
        groups = supplied
        role_cutoff = direction_calibration_seconds
    else:
        role_cutoff = role_calibration_seconds
        calibration_mask = period_mask & (
            game.timestamp <= start_time + role_calibration_seconds + 1e-9
        )
        groups = _groups_from_mask(game, calibration_mask)

    direction_mask = period_mask & (
        game.timestamp <= start_time + direction_calibration_seconds + 1e-9
    )
    first_period_goal_sides = _opening_goal_sides(game, groups, direction_mask)
    periods = sorted(int(value) for value in np.unique(game.period))
    goal_sides: dict[tuple[str, int], float] = {}
    for team, first_goal in first_period_goal_sides.items():
        for period in periods:
            switches = max(0, period - first_period)
            goal_sides[(team, period)] = (
                first_goal if switches % 2 == 0 else PITCH_LENGTH - first_goal
            )

    calibration_end = start_time + max(role_cutoff, direction_calibration_seconds)
    eligible = np.ones(len(game.frame), dtype=bool)
    eligible[period_mask & (game.timestamp <= calibration_end + 1e-9)] = False
    missing_teams = sorted(set(game.teams) - set(first_period_goal_sides))
    provenance = {
        "role_source": role_source,
        "role_calibration_seconds": 0.0 if supplied else role_calibration_seconds,
        "direction_source": "opening_goalkeeper_geometry",
        "direction_calibration_seconds": direction_calibration_seconds,
        "calibration_period": first_period,
        "calibration_end_timestamp": calibration_end,
        "evaluated_frames_exclude_calibration": True,
        "calibrated_player_count": len(groups),
        "roster_player_count": len(game.player_ids),
        "missing_role_player_ids": sorted(set(game.player_ids) - set(groups)),
        "missing_goal_side_teams": missing_teams,
        "future_frames_used": 0,
    }
    return CausalContextCalibration(groups, goal_sides, eligible, provenance)


def _groups_from_mask(game: GameArrays, mask: np.ndarray) -> dict[str, str]:
    """Infer broad groups using only observations selected by ``mask``."""
    observations: dict[str, list[tuple[int, float, float]]] = {}
    selected = np.flatnonzero(mask)
    for player_index, player_id in enumerate(game.player_ids):
        points: list[tuple[int, float, float]] = []
        for frame_index in selected:
            x, y = game.xy[frame_index, player_index]
            if np.isfinite(x) and np.isfinite(y):
                points.append(
                    (
                        int(game.period[frame_index]),
                        float(x) * DISPLAY_PITCH_LENGTH / PITCH_LENGTH,
                        float(y) * DISPLAY_PITCH_WIDTH / PITCH_WIDTH,
                    )
                )
        if points:
            observations[player_id] = points
    groups: dict[str, str] = {}
    for team in sorted(set(game.teams)):
        members = [
            player_id
            for player_id, player_team in zip(game.player_ids, game.teams)
            if player_team == team and player_id in observations
        ]
        if members:
            groups.update(_infer_team_groups(members, observations))
    return groups


def _opening_goal_sides(
    game: GameArrays,
    groups: Mapping[str, str],
    mask: np.ndarray,
) -> dict[str, float]:
    """Infer period-one defended goals from opening goalkeeper positions."""
    output: dict[str, float] = {}
    for team in sorted(set(game.teams)):
        keeper_indices = [
            index
            for index, (player_id, player_team) in enumerate(
                zip(game.player_ids, game.teams)
            )
            if player_team == team and groups.get(player_id) == "goalkeeper"
        ]
        if not keeper_indices:
            continue
        values = game.xy[mask, keeper_indices[0], 0]
        values = values[np.isfinite(values)]
        if values.size:
            output[team] = (
                0.0 if float(np.median(values)) < PITCH_LENGTH / 2 else PITCH_LENGTH
            )
    return output
