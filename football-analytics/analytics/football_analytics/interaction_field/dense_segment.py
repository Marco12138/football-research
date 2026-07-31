"""Dense, non-interpolated StatsBomb event-snapshot segment playback."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd

from ..config import DenseSegmentConfig, InteractionFieldConfig
from ..domain import MatchInfo
from .model import gaussian_player_influence


EVENT_PRIORITY = {
    "Shot": 0,
    "Pass": 1,
    "Carry": 2,
    "Interception": 3,
    "Ball Recovery": 3,
    "Pressure": 4,
    "Block": 4,
    "Ball Receipt*": 5,
}

STAGE_LABELS = {
    "build_up": "后场出球",
    "pressure": "压迫",
    "recovery": "拦截或球权恢复",
    "progression": "向前推进",
    "final_pass": "最后一传",
    "shot": "射门",
    "goal": "进球",
}


def build_dense_event_segment(
    events: pd.DataFrame,
    raw_events: list[dict[str, Any]],
    three_sixty: dict[str, dict[str, Any]],
    match: MatchInfo,
    field_config: InteractionFieldConfig,
    anchor_event_id: str,
    before_seconds: float = 10.0,
    after_seconds: float = 2.0,
    segment_config: DenseSegmentConfig | None = None,
) -> dict[str, Any]:
    """Build all observed freeze frames around one event without sampling.

    Each frame is an independent provider observation. Anonymous players are
    intentionally left without identifiers, velocities, orientations, or
    cross-frame trajectories.
    """
    field_config.validate()
    segment_config = segment_config or DenseSegmentConfig()
    segment_config.validate()
    _validate_window(before_seconds, after_seconds, segment_config)

    anchor_rows = events.loc[
        events["event_id"].astype(str).eq(str(anchor_event_id))
    ]
    if anchor_rows.empty:
        raise FileNotFoundError(
            f"Event is unavailable in this revision: {anchor_event_id}"
        )
    anchor = anchor_rows.iloc[0]
    anchor_elapsed = float(anchor["elapsed_seconds"])
    period = _optional_int(anchor.get("period"))
    window_start = max(0.0, anchor_elapsed - float(before_seconds))
    window_end = anchor_elapsed + float(after_seconds)
    window_events = events.loc[
        events["elapsed_seconds"].between(
            window_start,
            window_end,
            inclusive="both",
        )
        & events["period"].eq(period)
    ].sort_values(["elapsed_seconds", "index", "event_id"], kind="stable")

    raw_by_id = {
        str(event.get("id")): event
        for event in raw_events
        if event.get("id") is not None
    }
    final_pass_ids = _final_pass_event_ids(window_events)
    event_chain = [
        _event_chain_row(
            event,
            raw_by_id.get(str(event.get("event_id")), {}),
            three_sixty,
            match,
            field_config,
            final_pass_ids,
        )
        for _, event in window_events.iterrows()
    ]
    chain_by_id = {
        str(event["event_id"]): event
        for event in event_chain
    }
    candidates = _frame_candidates(window_events, three_sixty)
    grouped = _deduplicate_candidates(candidates)
    frames = [
        _build_observed_frame(
            group,
            chain_by_id,
            match,
            field_config,
            segment_config,
        )
        for group in grouped
    ]
    frames.sort(
        key=lambda frame: (
            frame["elapsed_seconds"],
            frame["display_priority"],
            frame["event_index"],
            frame["event_id"],
        )
    )
    _attach_frame_gaps(frames)
    replay_event_ids = {
        event_id
        for frame in frames
        for event_id in frame["linked_event_ids"]
    }
    for event in event_chain:
        event["has_replay_frame"] = event["event_id"] in replay_event_ids

    coverage = _coverage_summary(
        frames,
        candidates,
        segment_config,
    )
    limitations = [
        (
            "Frames are discrete StatsBomb event-time observations, not "
            "continuous tracking."
        ),
        (
            "Anonymous players are not linked between snapshots and have no "
            "inferred identity, trajectory, speed, or direction."
        ),
        (
            "Scalar fields are calculated independently for each observed "
            "snapshot and are not interpolated between events."
        ),
        (
            "Ball paths use event start/end coordinates and do not represent "
            "the ball's frame-by-frame flight."
        ),
    ]
    available = bool(frames)
    return {
        "available": available,
        "status": "completed" if available else "insufficient_data",
        "reason": (
            None
            if available
            else (
                "The selected event window has an event chain but no usable "
                "StatsBomb 360 or shot.freeze_frame positions."
            )
        ),
        "anchor_event_id": str(anchor_event_id),
        "anchor_timestamp": _optional_text(anchor.get("timestamp")),
        "anchor_elapsed_seconds": round(anchor_elapsed, 6),
        "window_start": round(window_start, 6),
        "window_end": round(window_end, 6),
        "before_seconds": float(before_seconds),
        "after_seconds": float(after_seconds),
        "data_mode": "dense_event_snapshot",
        "frame_count": len(frames),
        "distinct_timestamp_count": coverage[
            "distinct_timestamp_count"
        ],
        "maximum_gap_seconds": coverage["maximum_gap_seconds"],
        "average_gap_seconds": coverage["average_gap_seconds"],
        "gap_warning_seconds": segment_config.gap_warning_seconds,
        "grid": {
            "x": field_config.grid_x,
            "y": field_config.grid_y,
            "pitch_length": field_config.pitch_length,
            "pitch_width": field_config.pitch_width,
        },
        "teams": {
            "home": match.home_team,
            "away": match.away_team,
        },
        "model_parameters": {
            "scalar_field": field_config.to_dict(),
            "dense_segment": segment_config.to_dict(),
        },
        "frames": frames,
        "event_chain": event_chain,
        "coverage": coverage,
        "limitations": limitations,
    }


def _validate_window(
    before_seconds: float,
    after_seconds: float,
    config: DenseSegmentConfig,
) -> None:
    """Validate bounded non-negative dense-segment context."""
    if before_seconds < 0 or after_seconds < 0:
        raise ValueError("Dense-segment context cannot be negative.")
    if (
        before_seconds > config.maximum_window_seconds
        or after_seconds > config.maximum_window_seconds
    ):
        raise ValueError(
            "Dense-segment before/after context cannot exceed "
            f"{config.maximum_window_seconds:g} seconds."
        )


def _frame_candidates(
    events: pd.DataFrame,
    three_sixty: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Collect every linked observed frame in stable event order."""
    candidates: list[dict[str, Any]] = []
    for _, event in events.iterrows():
        event_id = str(event.get("event_id") or "")
        frame = three_sixty.get(event_id)
        if not frame or not _usable_freeze_frame(frame):
            continue
        candidates.append(
            {
                "event": event,
                "frame": frame,
                "event_id": event_id,
                "source": frame.get("source") or "statsbomb_360",
                "signature": _snapshot_signature(event, frame),
            }
        )
    return candidates


def _deduplicate_candidates(
    candidates: list[dict[str, Any]],
) -> list[list[dict[str, Any]]]:
    """Group identical time-and-position snapshots without losing event IDs."""
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        groups[candidate["signature"]].append(candidate)
    return sorted(
        groups.values(),
        key=lambda group: (
            float(group[0]["event"].get("elapsed_seconds") or 0),
            min(
                _event_priority(candidate["event"])
                for candidate in group
            ),
            min(
                _optional_int(candidate["event"].get("index")) or 0
                for candidate in group
            ),
        ),
    )


def _snapshot_signature(
    event: pd.Series,
    frame: dict[str, Any],
) -> tuple[Any, ...]:
    """Return the deterministic time and unordered position-set signature."""
    locations = sorted(
        (
            round(float(player["location"][0]), 3),
            round(float(player["location"][1]), 3),
        )
        for player in frame.get("freeze_frame", [])
        if _has_xy(player.get("location"))
    )
    return (
        _optional_int(event.get("period")),
        round(float(event.get("elapsed_seconds") or 0), 6),
        tuple(locations),
    )


def _build_observed_frame(
    group: list[dict[str, Any]],
    chain_by_id: dict[str, dict[str, Any]],
    match: MatchInfo,
    field_config: InteractionFieldConfig,
    segment_config: DenseSegmentConfig,
) -> dict[str, Any]:
    """Convert one deduplicated provider snapshot into an API frame."""
    primary = min(
        group,
        key=lambda candidate: (
            _event_priority(candidate["event"]),
            _optional_int(candidate["event"].get("index")) or 0,
            candidate["event_id"],
        ),
    )
    event = primary["event"]
    event_id = primary["event_id"]
    event_team = _optional_text(event.get("team")) or "Unknown team"
    mirror = event_team == match.away_team
    players = _players_from_snapshot(
        primary["frame"],
        event,
        event_team,
        match,
        field_config,
        mirror,
    )
    scalar_field = _scalar_field_for_players(
        players,
        match,
        field_config,
    )
    chain_event = chain_by_id[event_id]
    linked_ids = sorted(
        {candidate["event_id"] for candidate in group},
        key=lambda linked_id: (
            chain_by_id[linked_id]["event_index"],
            linked_id,
        ),
    )
    visible_area = _visible_area_points(
        primary["frame"].get("visible_area"),
        field_config,
        mirror,
    )
    quality_notes: list[str] = []
    if len(players) < segment_config.minimum_visible_players:
        quality_notes.append(
            f"Only {len(players)} visible players; spatial coverage is limited."
        )
    return {
        "frame_id": event_id,
        "event_id": event_id,
        "linked_event_ids": linked_ids,
        "timestamp": round(float(event["elapsed_seconds"]), 6),
        "source_timestamp": _optional_text(event.get("timestamp")),
        "elapsed_seconds": round(float(event["elapsed_seconds"]), 6),
        "period": _optional_int(event.get("period")),
        "event_index": _optional_int(event.get("index")),
        "display_priority": _event_priority(event),
        "event_type": chain_event["event_type"],
        "team": chain_event["team"],
        "player": chain_event["player"],
        "frame_source": primary["source"],
        "is_observed": True,
        "is_interpolated": False,
        "players": players,
        "ball": chain_event["start_location"],
        "visible_area": visible_area,
        "scalar_field": scalar_field,
        "gap_from_previous_seconds": None,
        "visible_player_count": len(players),
        "anonymous_player_count": sum(
            not bool(player.get("player_name"))
            for player in players
        ),
        "quality_notes": quality_notes,
        "event": {
            "event_id": event_id,
            "linked_event_ids": linked_ids,
            "event_index": chain_event["event_index"],
            "event_type": chain_event["event_type"],
            "team": chain_event["team"],
            "player": chain_event["player"],
            "recipient": chain_event["recipient"],
            "start_location": chain_event["start_location"],
            "end_location": chain_event["end_location"],
            "outcome": chain_event["outcome"],
            "shot_outcome": chain_event["shot_outcome"],
            "xg": chain_event["xg"],
            "possession_id": chain_event["possession_id"],
            "phase": chain_event["stage_label"],
        },
    }


def _players_from_snapshot(
    frame: dict[str, Any],
    event: pd.Series,
    event_team: str,
    match: MatchInfo,
    config: InteractionFieldConfig,
    mirror: bool,
) -> list[dict[str, Any]]:
    """Return independent player points without cross-frame identity mapping."""
    players: list[dict[str, Any]] = []
    actor_name = _optional_text(event.get("player"))
    actor_id = _optional_identifier(event.get("player_id"))
    for source_index, player in enumerate(frame.get("freeze_frame", [])):
        location = player.get("location")
        if not _has_xy(location):
            continue
        x_value = float(location[0])
        y_value = float(location[1])
        if mirror:
            x_value = config.pitch_length - x_value
            y_value = config.pitch_width - y_value
        teammate = bool(player.get("teammate"))
        team_name = (
            event_team
            if teammate
            else _opponent_team(event_team, match)
        )
        actor = bool(player.get("actor"))
        players.append(
            {
                "player_id": actor_id if actor else None,
                "source_point_index": source_index,
                "player_name": actor_name if actor else None,
                "team_id": (
                    _optional_identifier(event.get("team_id"))
                    if actor
                    else None
                ),
                "team_name": team_name,
                "x": round(x_value, 3),
                "y": round(y_value, 3),
                "vx": None,
                "vy": None,
                "speed": None,
                "orientation": None,
                "identity_source": (
                    "linked_event_actor"
                    if actor and actor_name
                    else "anonymous_statsbomb_freeze_frame"
                ),
                "kinematics_source": None,
                "is_interpolated": False,
                "abnormal_speed": False,
                "position_valid": True,
                "actor": actor,
                "keeper": bool(player.get("keeper")),
            }
        )
    return players


def _scalar_field_for_players(
    players: list[dict[str, Any]],
    match: MatchInfo,
    config: InteractionFieldConfig,
) -> dict[str, Any] | None:
    """Calculate one independent scalar field from one observed snapshot."""
    if not players:
        return None
    x_values = np.linspace(0, config.pitch_length, config.grid_x)
    y_values = np.linspace(0, config.pitch_width, config.grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    home_field = np.zeros_like(x_grid, dtype=float)
    away_field = np.zeros_like(x_grid, dtype=float)
    for player in players:
        influence = gaussian_player_influence(
            x_grid,
            y_grid,
            float(player["x"]),
            float(player["y"]),
            config,
        )
        if player["team_name"] == match.home_team:
            home_field += influence
        elif player["team_name"] == match.away_team:
            away_field += influence
    difference = (home_field - away_field) / (
        home_field + away_field + config.epsilon
    )
    return {
        "home": np.round(home_field, 4).tolist(),
        "away": np.round(away_field, 4).tolist(),
        "difference": np.round(
            np.clip(difference, -1, 1),
            4,
        ).tolist(),
    }


def _event_chain_row(
    event: pd.Series,
    raw_event: dict[str, Any],
    three_sixty: dict[str, dict[str, Any]],
    match: MatchInfo,
    field_config: InteractionFieldConfig,
    final_pass_ids: set[str],
) -> dict[str, Any]:
    """Build one complete, evidence-labelled event-chain record."""
    event_id = str(event.get("event_id") or "")
    raw_pass = _nested_dict(raw_event, "pass")
    raw_carry = _nested_dict(raw_event, "carry")
    raw_shot = _nested_dict(raw_event, "shot")
    start = _xy(raw_event.get("location")) or _series_xy(
        event,
        "location_x",
        "location_y",
    )
    end = (
        _xy(raw_pass.get("end_location"))
        or _xy(raw_carry.get("end_location"))
        or _xy(raw_shot.get("end_location"))
        or _series_xy(event, "end_location_x", "end_location_y")
    )
    event_team = _optional_text(event.get("team"))
    mirror = event_team == match.away_team
    display_start = _display_point(start, mirror, field_config)
    display_end = _display_point(end, mirror, field_config)
    frame = three_sixty.get(event_id)
    frame_source = (
        frame.get("source") or "statsbomb_360"
        if frame
        else None
    )
    stage = _event_stage(event, final_pass_ids)
    outcome = (
        _nested_name(raw_pass, "outcome")
        or _nested_name(raw_shot, "outcome")
        or _nested_name(_nested_dict(raw_event, "dribble"), "outcome")
    )
    return {
        "event_id": event_id,
        "event_index": _optional_int(event.get("index")),
        "timestamp": _optional_text(event.get("timestamp")),
        "elapsed_seconds": round(float(event["elapsed_seconds"]), 6),
        "period": _optional_int(event.get("period")),
        "event_type": _optional_text(event.get("event_type")),
        "team": event_team,
        "player": _optional_text(event.get("player")),
        "recipient": _optional_text(event.get("pass_recipient")),
        "start_location": display_start,
        "end_location": display_end,
        "source_start_location": start,
        "source_end_location": end,
        "outcome": outcome,
        "shot_outcome": _optional_text(event.get("shot_outcome")),
        "xg": _optional_float(event.get("shot_xg")),
        "possession_id": _optional_identifier(event.get("possession_id")),
        "under_pressure": bool(event.get("under_pressure", False)),
        "has_snapshot": bool(frame and _usable_freeze_frame(frame)),
        "has_360_snapshot": frame_source == "statsbomb_360",
        "frame_source": frame_source,
        "stage": stage,
        "stage_label": STAGE_LABELS.get(stage),
        "display_priority": _event_priority(event),
        "has_replay_frame": False,
    }


def _event_stage(
    event: pd.Series,
    final_pass_ids: set[str],
) -> str | None:
    """Assign only deterministic, evidence-supported tactical stages."""
    event_id = str(event.get("event_id") or "")
    event_type = _optional_text(event.get("event_type"))
    if event_type == "Shot":
        return "goal" if event.get("shot_outcome") == "Goal" else "shot"
    if event_type == "Pressure":
        return "pressure"
    if event_type in {"Interception", "Ball Recovery"}:
        return "recovery"
    if event_type == "Pass":
        if event_id in final_pass_ids:
            return "final_pass"
        start_x = _optional_float(event.get("location_x"))
        end_x = _optional_float(event.get("end_location_x"))
        if start_x is None or end_x is None:
            return None
        if start_x < 40 and end_x > start_x:
            return "build_up"
        if end_x - start_x >= 10 or (start_x < 80 <= end_x):
            return "progression"
    if event_type == "Carry":
        start_x = _optional_float(event.get("location_x"))
        end_x = _optional_float(event.get("end_location_x"))
        if (
            start_x is not None
            and end_x is not None
            and end_x - start_x >= 5
        ):
            return "progression"
    return None


def _final_pass_event_ids(events: pd.DataFrame) -> set[str]:
    """Find the last same-team pass before each shot in the same possession."""
    final_passes: set[str] = set()
    shots = events.loc[events["event_type"].eq("Shot")]
    for _, shot in shots.iterrows():
        possession = shot.get("possession_id")
        shot_index = _optional_int(shot.get("index"))
        if possession is None or pd.isna(possession) or shot_index is None:
            continue
        passes = events.loc[
            events["event_type"].eq("Pass")
            & events["team"].eq(shot.get("team"))
            & events["possession_id"].eq(possession)
            & events["index"].lt(shot_index)
        ]
        if not passes.empty:
            event_id = passes.sort_values("index", kind="stable").iloc[-1].get(
                "event_id"
            )
            if event_id:
                final_passes.add(str(event_id))
    return final_passes


def _attach_frame_gaps(frames: list[dict[str, Any]]) -> None:
    """Attach exact adjacent observation gaps without creating extra frames."""
    previous: float | None = None
    for frame in frames:
        current = float(frame["elapsed_seconds"])
        frame["gap_from_previous_seconds"] = (
            None
            if previous is None
            else round(current - previous, 6)
        )
        previous = current


def _coverage_summary(
    frames: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    config: DenseSegmentConfig,
) -> dict[str, Any]:
    """Summarize snapshot coverage and explicit identity limitations."""
    gaps = [
        float(frame["gap_from_previous_seconds"])
        for frame in frames
        if frame["gap_from_previous_seconds"] is not None
    ]
    visible_counts = [
        int(frame["visible_player_count"])
        for frame in frames
    ]
    source_counts = {
        "statsbomb_360": sum(
            frame["frame_source"] == "statsbomb_360"
            for frame in frames
        ),
        "shot_freeze_frame": sum(
            frame["frame_source"] == "embedded_shot_freeze_frame"
            for frame in frames
        ),
    }
    named_actor_frames = sum(
        any(player.get("player_name") for player in frame["players"])
        for frame in frames
    )
    return {
        "observed_snapshot_count": len(frames),
        "distinct_timestamp_count": len(
            {frame["elapsed_seconds"] for frame in frames}
        ),
        "candidate_snapshot_count": len(candidates),
        "deduplicated_snapshot_count": len(candidates) - len(frames),
        "maximum_gap_seconds": round(max(gaps), 6) if gaps else None,
        "average_gap_seconds": (
            round(sum(gaps) / len(gaps), 6)
            if gaps
            else None
        ),
        "large_gap_count": sum(
            gap > config.gap_warning_seconds for gap in gaps
        ),
        "visible_player_count_min": min(visible_counts)
        if visible_counts
        else None,
        "visible_player_count_max": max(visible_counts)
        if visible_counts
        else None,
        "named_actor_frame_count": named_actor_frames,
        "actor_name_coverage_rate": (
            round(named_actor_frames / len(frames), 4)
            if frames
            else None
        ),
        "anonymous_player_observation_count": sum(
            int(frame["anonymous_player_count"])
            for frame in frames
        ),
        # A unique anonymous-player count would require forbidden identity
        # matching between independent provider snapshots.
        "anonymous_player_count": sum(
            int(frame["anonymous_player_count"])
            for frame in frames
        ),
        "stable_anonymous_player_count_available": False,
        "statsbomb_360_frame_count": source_counts["statsbomb_360"],
        "shot_freeze_frame_fallback_count": source_counts[
            "shot_freeze_frame"
        ],
        "continuous_tracking": False,
        "interpolated_frame_count": 0,
        "anonymous_trajectories_created": False,
    }


def _event_priority(event: pd.Series) -> int:
    """Return stable display priority without removing lower-priority events."""
    event_type = _optional_text(event.get("event_type"))
    return EVENT_PRIORITY.get(event_type or "", 6)


def _visible_area_points(
    value: Any,
    config: InteractionFieldConfig,
    mirror: bool,
) -> list[dict[str, float]] | None:
    """Normalize a provider visible-area polygon into display coordinates."""
    points: list[tuple[float, float]] = []
    if isinstance(value, list) and value:
        if all(isinstance(item, (int, float)) for item in value):
            points = [
                (float(value[index]), float(value[index + 1]))
                for index in range(0, len(value) - 1, 2)
            ]
        else:
            points = [
                (float(item[0]), float(item[1]))
                for item in value
                if _has_xy(item)
            ]
    if not points:
        return None
    if mirror:
        points = [
            (
                config.pitch_length - point[0],
                config.pitch_width - point[1],
            )
            for point in points
        ]
    return [
        {"x": round(point[0], 3), "y": round(point[1], 3)}
        for point in points
    ]


def _display_point(
    point: dict[str, float] | None,
    mirror: bool,
    config: InteractionFieldConfig,
) -> dict[str, float] | None:
    """Rotate away-team event coordinates into the established home view."""
    if point is None:
        return None
    if not mirror:
        return dict(point)
    return {
        "x": round(config.pitch_length - point["x"], 3),
        "y": round(config.pitch_width - point["y"], 3),
    }


def _xy(value: Any) -> dict[str, float] | None:
    """Return the first two numeric coordinates as an x/y object."""
    if not _has_xy(value):
        return None
    return {
        "x": round(float(value[0]), 3),
        "y": round(float(value[1]), 3),
    }


def _series_xy(
    event: pd.Series,
    x_key: str,
    y_key: str,
) -> dict[str, float] | None:
    """Read optional x/y values from one flattened event row."""
    x_value = _optional_float(event.get(x_key))
    y_value = _optional_float(event.get(y_key))
    if x_value is None or y_value is None:
        return None
    return {"x": round(x_value, 3), "y": round(y_value, 3)}


def _nested_dict(container: dict[str, Any], key: str) -> dict[str, Any]:
    """Return a nested provider object or an empty dictionary."""
    value = container.get(key)
    return value if isinstance(value, dict) else {}


def _nested_name(container: dict[str, Any], key: str) -> str | None:
    """Return a nested provider name."""
    value = container.get(key)
    return value.get("name") if isinstance(value, dict) else None


def _usable_freeze_frame(frame: dict[str, Any]) -> bool:
    """Return whether a frame has at least one numeric player location."""
    return any(
        _has_xy(player.get("location"))
        for player in frame.get("freeze_frame", [])
        if isinstance(player, dict)
    )


def _has_xy(value: Any) -> bool:
    """Return whether a list contains two numeric coordinates."""
    return (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )


def _opponent_team(event_team: str, match: MatchInfo) -> str:
    """Return the opposing team for one event actor."""
    return (
        match.away_team
        if event_team == match.home_team
        else match.home_team
    )


def _optional_float(value: Any) -> float | None:
    """Return one finite float or None."""
    try:
        return (
            float(value)
            if value is not None and not pd.isna(value)
            else None
        )
    except (TypeError, ValueError):
        return None


def _optional_int(value: Any) -> int | None:
    """Return one integer or None."""
    try:
        return int(value) if value is not None and not pd.isna(value) else None
    except (TypeError, ValueError):
        return None


def _optional_identifier(value: Any) -> int | str | None:
    """Preserve an available integer-like or string identifier."""
    if value is None or pd.isna(value):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        text = str(value).strip()
        return text or None


def _optional_text(value: Any) -> str | None:
    """Return one non-empty string or None."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None
