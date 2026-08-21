"""Evidence-labelled event-to-tracking alignment audits.

The audit never overwrites provider timestamps. It reports the documented
frame alongside a deterministic nearby-frame candidate based on actor-ball
distance and ball acceleration, so downstream models can gate uncertain rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd

from .config import EventTrackingAlignmentConfig
from .defensive_forces import GameArrays


@dataclass(frozen=True)
class AlignmentAudit:
    """Per-event alignment evidence and aggregate quality summary."""

    game_id: str
    rows: list[dict[str, Any]]
    summary: dict[str, Any]
    parameters: dict[str, Any]
    limitations: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible audit payload."""
        return {
            "schema_version": 1,
            "game_id": self.game_id,
            "data_mode": "continuous_tracking",
            "rows": self.rows,
            "summary": self.summary,
            "parameters": self.parameters,
            "limitations": self.limitations,
        }


def audit_metrica_event_alignment(
    game: GameArrays,
    events: pd.DataFrame,
    config: EventTrackingAlignmentConfig | None = None,
) -> AlignmentAudit:
    """Audit synchronized Metrica events against native tracking positions.

    The documented frame remains authoritative. A nearby candidate is selected
    only for quality review: among frames where the event actor is close to the
    ball, the largest finite ball acceleration is preferred; otherwise the
    minimum actor-ball distance is used.
    """
    settings = config or EventTrackingAlignmentConfig()
    settings.validate()
    frame_lookup = {
        (int(period), int(frame)): index
        for index, (period, frame) in enumerate(zip(game.period, game.frame))
    }
    player_lookup = {player_id: index for index, player_id in enumerate(game.player_ids)}
    ball_acceleration = _ball_acceleration_magnitude(game)
    rows: list[dict[str, Any]] = []
    for order, (_, event) in enumerate(events.iterrows(), start=1):
        event_type = str(event.get("Type") or "").strip().upper()
        period = _optional_int(event.get("Period"))
        documented_frame = _optional_int(event.get("Start Frame"))
        actor_label = _text(event.get("From"))
        team = _team_label(event.get("Team"))
        actor_id = _resolve_actor_id(team, actor_label, player_lookup)
        applicable = event_type in settings.on_ball_event_types
        event_id = (
            f"{game.game_id}:{order}:{period}:{documented_frame}:{event_type or 'UNKNOWN'}"
        )
        base = {
            "event_id": event_id,
            "event_order": order,
            "event_type": event_type or None,
            "event_subtype": _text(event.get("Subtype")),
            "team": team,
            "actor_label": actor_label,
            "actor_id": actor_id,
            "period": period,
            "documented_frame": documented_frame,
            "documented_timestamp": _optional_float(event.get("Start Time [s]")),
            "is_matched_applicable": applicable,
        }
        if period is None or documented_frame is None:
            rows.append(_unavailable_row(base, "missing_documented_frame"))
            continue
        documented_index = frame_lookup.get((period, documented_frame))
        if documented_index is None:
            rows.append(_unavailable_row(base, "documented_frame_not_in_tracking"))
            continue
        base["documented_timestamp"] = float(game.timestamp[documented_index])
        if not applicable:
            rows.append({
                **base,
                "alignment_status": "not_applicable",
                "is_matched": None,
                "refined_frame": documented_frame,
                "refined_timestamp": float(game.timestamp[documented_index]),
                "offset_frames": 0,
                "offset_seconds": 0.0,
                "actor_ball_distance_documented": None,
                "minimum_actor_ball_distance": None,
                "ball_acceleration_at_refined": None,
                "reason_codes": ["event_type_not_on_ball"],
            })
            continue
        if actor_id is None:
            rows.append(_unavailable_row(base, "actor_not_resolved"))
            continue
        actor_index = player_lookup[actor_id]
        candidate_indices = _candidate_indices(
            game,
            documented_index,
            settings.search_window_frames,
        )
        distances = np.asarray([
            _point_distance(game.xy[index, actor_index], game.ball[index])
            for index in candidate_indices
        ])
        finite = np.isfinite(distances)
        if not np.any(finite):
            rows.append(_unavailable_row(base, "actor_or_ball_position_missing"))
            continue
        documented_distance = _point_distance(
            game.xy[documented_index, actor_index], game.ball[documented_index]
        )
        close = finite & (
            distances <= settings.acceleration_candidate_distance_metres
        )
        if np.any(close):
            close_indices = candidate_indices[close]
            acceleration = ball_acceleration[close_indices]
            if np.any(np.isfinite(acceleration)):
                finite_acceleration = np.where(
                    np.isfinite(acceleration), acceleration, -np.inf
                )
                refined_index = int(close_indices[int(np.argmax(finite_acceleration))])
                selection_reason = "ball_acceleration_peak_with_actor_close"
            else:
                refined_index = int(close_indices[int(np.argmin(distances[close]))])
                selection_reason = "minimum_actor_ball_distance"
        else:
            finite_indices = candidate_indices[finite]
            refined_index = int(finite_indices[int(np.argmin(distances[finite]))])
            selection_reason = "minimum_actor_ball_distance"
        minimum_distance = float(np.nanmin(distances))
        matched = minimum_distance <= settings.matched_distance_metres
        offset_frames = int(game.frame[refined_index]) - documented_frame
        offset_seconds = float(
            game.timestamp[refined_index] - game.timestamp[documented_index]
        )
        if matched and abs(offset_seconds) <= settings.verified_offset_seconds + 1e-9:
            status = "verified"
        elif matched:
            status = "usable"
        else:
            status = "uncertain"
        reasons = [selection_reason]
        reasons.append("distance_gate_passed" if matched else "distance_gate_failed")
        rows.append({
            **base,
            "alignment_status": status,
            "is_matched": bool(matched),
            "refined_frame": int(game.frame[refined_index]),
            "refined_timestamp": float(game.timestamp[refined_index]),
            "offset_frames": offset_frames,
            "offset_seconds": round(offset_seconds, 6),
            "actor_ball_distance_documented": (
                None if not np.isfinite(documented_distance)
                else round(float(documented_distance), 6)
            ),
            "minimum_actor_ball_distance": round(minimum_distance, 6),
            "ball_acceleration_at_refined": (
                None if not np.isfinite(ball_acceleration[refined_index])
                else round(float(ball_acceleration[refined_index]), 6)
            ),
            "reason_codes": reasons,
        })
    summary = summarize_alignment(rows, settings)
    return AlignmentAudit(
        game_id=game.game_id,
        rows=rows,
        summary=summary,
        parameters=settings.to_dict(),
        limitations=[
            "Provider event frames are preserved; refined frames are audit candidates only.",
            "Metrica sample identities are anonymous and match-local.",
            "Ball acceleration is calculated offline around the event and is not a causal prediction feature.",
            "A distance match supports temporal consistency but does not prove event semantics are correct.",
        ],
    )


def summarize_alignment(
    rows: list[Mapping[str, Any]],
    config: EventTrackingAlignmentConfig,
) -> dict[str, Any]:
    """Aggregate deterministic quality counts without hiding failed events."""
    applicable = [row for row in rows if row.get("is_matched_applicable")]
    matched = [row for row in applicable if row.get("is_matched") is True]
    distances = [
        float(row["minimum_actor_ball_distance"])
        for row in applicable
        if row.get("minimum_actor_ball_distance") is not None
    ]
    offsets = [
        abs(float(row["offset_seconds"]))
        for row in applicable
        if row.get("offset_seconds") is not None
    ]
    match_rate = len(matched) / len(applicable) if applicable else None
    by_status: dict[str, int] = {}
    by_type: dict[str, dict[str, Any]] = {}
    for row in rows:
        status = str(row.get("alignment_status") or "unknown")
        by_status[status] = by_status.get(status, 0) + 1
        event_type = str(row.get("event_type") or "UNKNOWN")
        bucket = by_type.setdefault(
            event_type, {"event_count": 0, "applicable_count": 0, "matched_count": 0}
        )
        bucket["event_count"] += 1
        if row.get("is_matched_applicable"):
            bucket["applicable_count"] += 1
            if row.get("is_matched") is True:
                bucket["matched_count"] += 1
    for bucket in by_type.values():
        count = int(bucket["applicable_count"])
        bucket["match_rate"] = (
            float(bucket["matched_count"] / count) if count else None
        )
    return {
        "event_count": len(rows),
        "applicable_event_count": len(applicable),
        "matched_event_count": len(matched),
        "match_rate": match_rate,
        "quality_gate_passed": (
            match_rate is not None and match_rate >= config.minimum_match_rate
        ),
        "status_counts": by_status,
        "median_minimum_distance_metres": (
            None if not distances else float(np.median(distances))
        ),
        "p95_absolute_offset_seconds": (
            None if not offsets else float(np.quantile(offsets, 0.95))
        ),
        "by_event_type": by_type,
    }


def _ball_acceleration_magnitude(game: GameArrays) -> np.ndarray:
    """Estimate offline ball acceleration without bridging periods or gaps."""
    velocity = np.full_like(game.ball, np.nan, dtype=float)
    acceleration = np.full_like(game.ball, np.nan, dtype=float)
    for period_value in np.unique(game.period):
        indices = np.flatnonzero(game.period == period_value)
        for local in range(1, len(indices) - 1):
            left, center, right = indices[local - 1 : local + 2]
            if not np.all(np.isfinite(game.ball[[left, center, right]])):
                continue
            dt = float(game.timestamp[right] - game.timestamp[left])
            if dt > 0:
                velocity[center] = (game.ball[right] - game.ball[left]) / dt
        for local in range(1, len(indices) - 1):
            left, center, right = indices[local - 1 : local + 2]
            if not np.all(np.isfinite(velocity[[left, center, right]])):
                continue
            dt = float(game.timestamp[right] - game.timestamp[left])
            if dt > 0:
                acceleration[center] = (velocity[right] - velocity[left]) / dt
    return np.linalg.norm(acceleration, axis=1)


def _candidate_indices(
    game: GameArrays,
    documented_index: int,
    radius: int,
) -> np.ndarray:
    """Return a same-period frame window around one documented event."""
    start = max(0, documented_index - radius)
    end = min(len(game.frame), documented_index + radius + 1)
    candidates = np.arange(start, end, dtype=int)
    return candidates[game.period[candidates] == game.period[documented_index]]


def _resolve_actor_id(
    team: str | None,
    actor: str | None,
    player_lookup: Mapping[str, int],
) -> str | None:
    """Resolve anonymous Metrica event labels to match-local tracking IDs."""
    if not team or not actor:
        return None
    candidates = [f"{team}-{actor}"]
    if actor.lower().startswith("player"):
        suffix = actor[len("Player") :]
        if suffix:
            candidates.append(f"{team}-{suffix}")
    for candidate in candidates:
        if candidate in player_lookup:
            return candidate
    return None


def _unavailable_row(base: Mapping[str, Any], reason: str) -> dict[str, Any]:
    """Return a complete unavailable record with explicit null evidence."""
    return {
        **base,
        "alignment_status": "unavailable",
        "is_matched": None,
        "refined_frame": None,
        "refined_timestamp": None,
        "offset_frames": None,
        "offset_seconds": None,
        "actor_ball_distance_documented": None,
        "minimum_actor_ball_distance": None,
        "ball_acceleration_at_refined": None,
        "reason_codes": [reason],
    }


def _point_distance(first: np.ndarray, second: np.ndarray) -> float:
    """Return Euclidean distance or NaN when either point is unavailable."""
    if not np.all(np.isfinite(first)) or not np.all(np.isfinite(second)):
        return float("nan")
    return float(np.linalg.norm(np.asarray(first) - np.asarray(second)))


def _team_label(value: Any) -> str | None:
    """Normalize provider team text to Home/Away labels."""
    text = _text(value)
    if not text:
        return None
    lowered = text.lower()
    if lowered == "home":
        return "Home"
    if lowered == "away":
        return "Away"
    return text


def _text(value: Any) -> str | None:
    """Return stripped text while treating pandas missing values as null."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _optional_int(value: Any) -> int | None:
    """Return an integer or None for invalid provider values."""
    try:
        if value is None or pd.isna(value):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _optional_float(value: Any) -> float | None:
    """Return a finite float or None for invalid provider values."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None
