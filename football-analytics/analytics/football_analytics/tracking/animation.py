"""Chunk-ready animation payloads for continuous and event-snapshot modes."""

from __future__ import annotations

from typing import Any, Iterable

from ..config import InteractionFieldConfig, VectorFieldConfig
from ..interaction_field.tracking_scalar import compute_tracking_scalar_fields
from ..interaction_field.vector import compute_motion_vector_field
from .models import TrackingFrame, TrackingSequence


def split_tracking_frames(
    frames: list[TrackingFrame],
    chunk_duration_seconds: float = 10.0,
) -> list[list[TrackingFrame]]:
    """Split chronological frames by period and bounded time duration."""
    if chunk_duration_seconds <= 0:
        raise ValueError("chunk_duration_seconds must be greater than zero.")
    chunks: list[list[TrackingFrame]] = []
    current: list[TrackingFrame] = []
    chunk_start = 0.0
    current_period: int | None = None
    for frame in frames:
        starts_new_chunk = bool(
            current
            and (
                frame.period != current_period
                or frame.timestamp - chunk_start >= chunk_duration_seconds
            )
        )
        if starts_new_chunk:
            chunks.append(current)
            current = []
        if not current:
            chunk_start = frame.timestamp
            current_period = frame.period
        current.append(frame)
    if current:
        chunks.append(current)
    return chunks


def build_tracking_chunk(
    frames: Iterable[TrackingFrame],
    home_team: str,
    away_team: str,
    scalar_config: InteractionFieldConfig,
    vector_config: VectorFieldConfig,
    vector_enabled: bool,
    player_calibrations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one compact chunk with positions, scalar fields, and motion vectors."""
    payload_frames: list[dict[str, Any]] = []
    for frame in frames:
        scalar = compute_tracking_scalar_fields(
            frame,
            home_team,
            away_team,
            scalar_config,
            player_calibrations,
        )
        vector = (
            compute_motion_vector_field(frame, vector_config)
            if vector_enabled
            else {
                "available": False,
                "reason": "Tracking quality does not support vector output.",
            }
        )
        payload_frames.append(
            {
                **frame.to_dict(),
                "scalar_fields": (
                    {
                        "home": scalar["home_field"],
                        "away": scalar["away_field"],
                        "difference": scalar["advantage_field"],
                    }
                    if scalar.get("available")
                    else None
                ),
                "vector_field": (
                    {
                        "u": vector["u"],
                        "v": vector["v"],
                        "magnitude": vector["magnitude"],
                    }
                    if vector.get("available")
                    else None
                ),
            }
        )
    return {
        "data_mode": "continuous_tracking",
        "frames": payload_frames,
    }


def event_snapshot_chunk(
    frames: list[dict[str, Any]],
) -> dict[str, Any]:
    """Convert legacy StatsBomb animation rows to the unified frame schema."""
    converted = []
    for frame in frames:
        event_player = frame.get("event_player")
        actor_name = (
            event_player.strip()
            if isinstance(event_player, str) and event_player.strip()
            else None
        )
        converted.append(
            {
                "frame_id": frame.get("event_id"),
                "timestamp": frame.get("elapsed_seconds"),
                "period": frame.get("period"),
                "frame_source": "statsbomb_360",
                "is_observed": True,
                "is_interpolated": False,
                "ball": frame.get("ball"),
                "players": [
                    {
                        "player_id": None,
                        "source_point_index": player.get("id"),
                        "player_name": (
                            actor_name
                            if bool(player.get("actor"))
                            else None
                        ),
                        "team_id": None,
                        "team_name": player.get("team"),
                        "x": player.get("x"),
                        "y": player.get("y"),
                        "vx": None,
                        "vy": None,
                        "speed": None,
                        "orientation": None,
                        "identity_source": (
                            "linked_event"
                            if bool(player.get("actor")) and actor_name
                            else "anonymous_statsbomb_360"
                        ),
                        "kinematics_source": None,
                        "is_interpolated": False,
                        "abnormal_speed": False,
                        "position_valid": True,
                        "actor": bool(player.get("actor")),
                        "keeper": bool(player.get("keeper")),
                    }
                    for player in frame.get("players", [])
                ],
                "event": {
                    "event_id": frame.get("event_id"),
                    "event_index": frame.get("event_index"),
                    "event_type": frame.get("event_type"),
                    "team": frame.get("event_team"),
                    "player": frame.get("event_player"),
                    "recipient": frame.get("event_recipient"),
                    "end_location": frame.get("event_end"),
                },
                "scalar_fields": {
                    "home": None,
                    "away": None,
                    "difference": frame.get("advantage_field"),
                },
                "vector_field": None,
            }
        )
    return {"data_mode": "event_snapshot", "frames": converted}
