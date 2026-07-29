"""Velocity, speed, and orientation derivation for continuous tracking."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd

from ..config import TrackingConfig
from .models import TrackingPlayer, TrackingSequence


def derive_kinematics(
    sequence: TrackingSequence,
    config: TrackingConfig | None = None,
) -> TrackingSequence:
    """Attach motion estimates without crossing long temporal gaps.

    Position units are metres and timestamp units are seconds, so ``vx``,
    ``vy``, and ``speed`` use metres per second. Interior observations use
    central differences. Segment endpoints use forward or backward differences.
    Orientation is the mathematical angle in degrees from the positive x-axis
    in the supplied coordinate system. Provider-observed velocity components
    are retained and labelled ``observed``.
    """
    settings = config or TrackingConfig()
    settings.validate()
    if sequence.mode != "continuous_tracking":
        sequence.quality["capabilities"]["velocity"] = False
        sequence.quality["capabilities"]["orientation"] = False
        sequence.quality["capabilities"]["vector_field"] = False
        sequence.quality.setdefault("unsupported", []).append(
            {
                "feature": "velocity",
                "reason": "Velocity derivation requires continuous tracking data.",
            }
        )
        return sequence

    observations: dict[
        tuple[int, str],
        list[tuple[int, float, TrackingPlayer]],
    ] = defaultdict(list)
    for frame_index, frame in enumerate(sequence.frames):
        for player in frame.players:
            if player.position_valid:
                observations[(frame.period, player.player_id)].append(
                    (frame_index, frame.timestamp, player)
                )

    for values in observations.values():
        values.sort(key=lambda item: item[1])
        for segment in _split_on_long_gaps(values, settings.max_gap_seconds):
            _derive_segment(segment, settings)

    all_players = [
        player
        for frame in sequence.frames
        for player in frame.players
        if player.position_valid
    ]
    velocity_players = [
        player
        for player in all_players
        if player.vx is not None and player.vy is not None
    ]
    abnormal_count = sum(player.abnormal_speed for player in velocity_players)
    velocity_ratio = (
        len(velocity_players) / len(all_players) if all_players else 0.0
    )
    abnormal_ratio = (
        abnormal_count / len(velocity_players) if velocity_players else 0.0
    )
    vector_enabled = bool(
        velocity_players
        and velocity_ratio >= 0.5
        and abnormal_ratio <= 0.25
    )
    capabilities = sequence.quality.setdefault("capabilities", {})
    capabilities.update(
        {
            "velocity": bool(velocity_players),
            "orientation": bool(
                any(player.orientation is not None for player in velocity_players)
            ),
            "vector_field": vector_enabled,
        }
    )
    unsupported = [
        row
        for row in sequence.quality.get("unsupported", [])
        if row.get("feature") not in {"velocity", "orientation", "vector_field"}
    ]
    if not velocity_players:
        unsupported.append(
            {
                "feature": "velocity",
                "reason": (
                    "No player has two valid positions inside the maximum "
                    "difference interval."
                ),
            }
        )
    if velocity_players and not vector_enabled:
        unsupported.append(
            {
                "feature": "vector_field",
                "reason": (
                    "Velocity coverage is below 50% or more than 25% of "
                    "estimated speeds exceed the configured threshold."
                ),
            }
        )
    sequence.quality["unsupported"] = unsupported
    sequence.quality["kinematics"] = {
        "method": "central difference with forward/backward endpoints",
        "position_smoothing": (
            "centered rolling mean"
            if settings.smoothing_window > 1
            else "disabled"
        ),
        "smoothing_window_frames": settings.smoothing_window,
        "maximum_difference_gap_seconds": settings.max_gap_seconds,
        "speed_threshold_mps": settings.max_speed_mps,
        "velocity_observation_count": len(velocity_players),
        "velocity_coverage_ratio": round(velocity_ratio, 4),
        "abnormal_speed_count": abnormal_count,
        "abnormal_speed_ratio": round(abnormal_ratio, 4),
        "units": {
            "position": "metres",
            "timestamp": "seconds",
            "velocity": "metres_per_second",
            "orientation": "degrees_from_positive_x_axis",
        },
    }
    if abnormal_count:
        sequence.quality.setdefault("warnings", []).append(
            "Speeds above the configured threshold are marked, not removed."
        )
    return sequence


def _split_on_long_gaps(
    values: list[tuple[int, float, TrackingPlayer]],
    max_gap_seconds: float,
) -> list[list[tuple[int, float, TrackingPlayer]]]:
    """Split one player history so smoothing and differencing never cross gaps."""
    segments: list[list[tuple[int, float, TrackingPlayer]]] = []
    current: list[tuple[int, float, TrackingPlayer]] = []
    for value in values:
        if current and value[1] - current[-1][1] > max_gap_seconds:
            segments.append(current)
            current = []
        current.append(value)
    if current:
        segments.append(current)
    return segments


def _derive_segment(
    values: list[tuple[int, float, TrackingPlayer]],
    settings: TrackingConfig,
) -> None:
    """Derive kinematics inside one gap-safe player segment."""
    if not values:
        return
    timestamps = np.asarray([value[1] for value in values], dtype=float)
    x_values = _smooth(
        np.asarray([value[2].x for value in values], dtype=float),
        settings.smoothing_window,
    )
    y_values = _smooth(
        np.asarray([value[2].y for value in values], dtype=float),
        settings.smoothing_window,
    )
    for index, (_, _, player) in enumerate(values):
        if player.vx is not None and player.vy is not None:
            player.kinematics_source = "observed"
            _finish_motion(player, settings)
            continue
        derivative = _difference(index, timestamps, x_values, y_values)
        if derivative is None:
            continue
        vx, vy, source = derivative
        player.vx = vx
        player.vy = vy
        player.kinematics_source = source
        _finish_motion(player, settings)


def _difference(
    index: int,
    timestamps: np.ndarray,
    x_values: np.ndarray,
    y_values: np.ndarray,
) -> tuple[float, float, str] | None:
    """Return central, forward, or backward finite differences."""
    count = len(timestamps)
    if count < 2:
        return None
    if 0 < index < count - 1:
        before = index - 1
        after = index + 1
        source = "central_difference"
    elif index == 0:
        before = 0
        after = 1
        source = "forward_difference"
    else:
        before = count - 2
        after = count - 1
        source = "backward_difference"
    delta_t = float(timestamps[after] - timestamps[before])
    if delta_t <= 0:
        return None
    return (
        float((x_values[after] - x_values[before]) / delta_t),
        float((y_values[after] - y_values[before]) / delta_t),
        source,
    )


def _finish_motion(player: TrackingPlayer, settings: TrackingConfig) -> None:
    """Calculate speed, orientation, and a non-destructive anomaly flag."""
    if player.vx is None or player.vy is None:
        return
    player.speed = float(np.hypot(player.vx, player.vy))
    player.orientation = float(np.degrees(np.arctan2(player.vy, player.vx)))
    player.abnormal_speed = player.speed > settings.max_speed_mps


def _smooth(values: np.ndarray, window: int) -> np.ndarray:
    """Apply a centered rolling mean inside one already gap-safe segment."""
    if window <= 1 or len(values) < 3:
        return values
    return (
        pd.Series(values)
        .rolling(window=window, center=True, min_periods=1)
        .mean()
        .to_numpy(dtype=float)
    )
