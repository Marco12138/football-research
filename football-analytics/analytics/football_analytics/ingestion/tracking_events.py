"""Normalize synchronized tracking-provider events into the common event schema."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from ..domain import MatchInfo
from ..providers.coordinates import (
    centered_metric_to_pitch,
    normalized_unit_to_pitch,
    orient_left_to_right,
)
from ..tracking.models import TrackingFrame, TrackingSequence
from .statsbomb import EVENT_COLUMNS


TRACKING_EVENT_EXTRA_COLUMNS = [
    "position_source",
    "provider_event_type",
    "provider_event_subtype",
    "provider_frame_id",
    "provider_fully_extrapolated",
    "provider_player_observed",
    "provider_recipient_observed",
    "tracking_location_x",
    "tracking_location_y",
    "tracking_end_location_x",
    "tracking_end_location_y",
]


@dataclass(frozen=True)
class TrackingEventMapping:
    """A normalized event table plus explicit provider and clip evidence."""

    events: pd.DataFrame
    total_provider_event_rows: int
    selected_provider_event_rows: int
    located_event_rows: int
    tracking_position_fallback_rows: int
    limitations: list[str]

    def quality(self) -> dict[str, Any]:
        """Return JSON-compatible mapping quality counters."""
        return {
            "event_rows": self.total_provider_event_rows,
            "selected_event_rows": self.selected_provider_event_rows,
            "located_event_rows": self.located_event_rows,
            "tracking_position_fallback_rows": self.tracking_position_fallback_rows,
        }


def standardize_tracking_events(
    provider_id: str,
    native_events: pd.DataFrame,
    sequence: TrackingSequence,
    match: MatchInfo,
    *,
    pitch_length_metres: float = 105.0,
    pitch_width_metres: float = 68.0,
) -> TrackingEventMapping:
    """Map provider events synchronized to loaded tracking frames.

    Only events whose documented start frame is present in ``sequence`` are
    retained. Missing actor coordinates may be filled from that same observed
    tracking frame, and those rows are explicitly labelled
    ``position_source='tracking_frame'``.
    """
    if provider_id == "skillcorner":
        rows = _standardize_skillcorner(
            native_events,
            sequence,
            match,
            pitch_length_metres,
            pitch_width_metres,
        )
        limitations = [
            "SkillCorner dynamic-event semantics are mapped transparently; provider-native event types remain available in provider_event_type.",
            "A Shot is created only when player_possession.end_type explicitly equals shot.",
            "Provider xG is unavailable in this open dynamic-event table.",
        ]
    elif provider_id == "metrica":
        rows = _standardize_metrica(native_events, sequence, match)
        limitations = [
            "Metrica event identities are anonymous provider labels.",
            "Only events synchronized to tracking frames in the loaded clip are included.",
        ]
    else:
        raise ValueError(f"Unsupported tracking event provider: {provider_id}")

    columns = EVENT_COLUMNS + TRACKING_EVENT_EXTRA_COLUMNS
    events = pd.DataFrame(rows)
    for column in columns:
        if column not in events:
            events[column] = None
    events = events[columns]
    if not events.empty:
        events = events.sort_values(
            ["period", "elapsed_seconds", "index", "event_id"],
            kind="stable",
        ).reset_index(drop=True)
        events["index"] = np.arange(1, len(events) + 1)
    located = int(
        events[["location_x", "location_y"]].notna().all(axis=1).sum()
    )
    tracking_fallback = int(events["position_source"].eq("tracking_frame").sum())
    return TrackingEventMapping(
        events=events,
        total_provider_event_rows=int(len(native_events)),
        selected_provider_event_rows=int(len(events)),
        located_event_rows=located,
        tracking_position_fallback_rows=tracking_fallback,
        limitations=limitations,
    )


def _standardize_skillcorner(
    native: pd.DataFrame,
    sequence: TrackingSequence,
    match: MatchInfo,
    pitch_length: float,
    pitch_width: float,
) -> list[dict[str, Any]]:
    """Normalize SkillCorner dynamic events inside the loaded frame window."""
    frame_lookup = _frame_lookup(sequence)
    team_aliases = _team_aliases(sequence, match)
    output: list[dict[str, Any]] = []
    for native_order, (_, row) in enumerate(native.iterrows(), start=1):
        period = _optional_int(row.get("period"))
        frame_id = _frame_id(row.get("frame_start"))
        frame = _find_frame(frame_lookup, period, frame_id)
        if frame is None:
            continue
        provider_type = _text(row.get("event_type"))
        provider_subtype = _text(row.get("event_subtype"))
        end_type = (_text(row.get("end_type")) or "").lower()
        event_type = _skillcorner_event_type(provider_type, provider_subtype, end_type)
        team_id = _identifier(row.get("team_id"))
        team = team_aliases.get(team_id) or _text(row.get("team_shortname"))
        player_id = _identifier(row.get("player_id"))
        player = _text(row.get("player_name"))
        recipient_id = _identifier(row.get("player_targeted_id"))
        recipient_name = _text(row.get("player_targeted_name"))
        attacks_left_to_right = (
            (_text(row.get("attacking_side")) or "left_to_right").lower()
            == "left_to_right"
        )
        start_global = _skillcorner_global_point(
            row.get("x_start"),
            row.get("y_start"),
            pitch_length,
            pitch_width,
        )
        position_source = "provider_event" if start_global else None
        if start_global is None:
            tracked = _tracked_player_point(frame, player_id, player)
            if tracked is not None:
                start_global = tracked
                position_source = "tracking_frame"
        start = (
            orient_left_to_right(*start_global, attacks_left_to_right)
            if start_global
            else None
        )
        pass_end_x = (
            row.get("player_targeted_x_pass")
            if event_type == "Pass"
            else row.get("x_end")
        )
        pass_end_y = (
            row.get("player_targeted_y_pass")
            if event_type == "Pass"
            else row.get("y_end")
        )
        end_global = _skillcorner_global_point(
            pass_end_x,
            pass_end_y,
            pitch_length,
            pitch_width,
        )
        if end_global is None and event_type == "Pass":
            end_global = _skillcorner_global_point(
                row.get("x_end"),
                row.get("y_end"),
                pitch_length,
                pitch_width,
            )
        end = (
            orient_left_to_right(*end_global, attacks_left_to_right)
            if end_global
            else None
        )
        elapsed = float(frame.timestamp)
        pass_outcome = _skillcorner_pass_outcome(row.get("pass_outcome"))
        is_goal = _truthy(row.get("lead_to_goal")) and event_type == "Shot"
        output.append(
            {
                "event_id": _text(row.get("event_id")) or f"skillcorner-{native_order}",
                "index": _optional_int(row.get("index")) or native_order,
                "match_id": match.match_id,
                "period": frame.period,
                "minute": int(elapsed // 60),
                "second": round(elapsed % 60, 4),
                "elapsed_seconds": round(elapsed, 4),
                "timestamp": _timestamp_text(elapsed),
                "team": team,
                "team_id": team_id,
                "player": player,
                "player_id": player_id,
                "event_type": event_type,
                "location_x": start[0] if start else None,
                "location_y": start[1] if start else None,
                "end_location_x": end[0] if end else None,
                "end_location_y": end[1] if end else None,
                "pass_recipient": recipient_name,
                "pass_recipient_id": recipient_id,
                "pass_outcome": pass_outcome if event_type == "Pass" else None,
                "pass_type": None,
                "pass_height": (
                    "High Pass" if event_type == "Pass" and _truthy(row.get("high_pass")) else None
                ),
                "dribble_outcome": None,
                "shot_outcome": "Goal" if is_goal else ("Unknown" if event_type == "Shot" else None),
                "shot_type": None,
                "shot_xg": None,
                "possession_id": _optional_int(row.get("phase_index")),
                "play_pattern": _text(row.get("team_in_possession_phase_type")),
                "under_pressure": (
                    True
                    if provider_type == "on_ball_engagement"
                    and provider_subtype in {"pressing", "pressure", "counter_press", "recovery_press"}
                    else None
                ),
                "position_source": position_source,
                "provider_event_type": provider_type,
                "provider_event_subtype": provider_subtype or end_type or None,
                "provider_frame_id": frame_id,
                "provider_fully_extrapolated": _optional_bool(row.get("fully_extrapolated")),
                "provider_player_observed": _tracked_player_observed(
                    frame, player_id, player
                ),
                "provider_recipient_observed": _tracked_player_observed(
                    frame, recipient_id, recipient_name
                ),
                "tracking_location_x": start_global[0] if start_global else None,
                "tracking_location_y": start_global[1] if start_global else None,
                "tracking_end_location_x": end_global[0] if end_global else None,
                "tracking_end_location_y": end_global[1] if end_global else None,
            }
        )
    return output


def _standardize_metrica(
    native: pd.DataFrame,
    sequence: TrackingSequence,
    match: MatchInfo,
) -> list[dict[str, Any]]:
    """Normalize synchronized Metrica sample events without real-name claims."""
    frame_lookup = _frame_lookup(sequence)
    output: list[dict[str, Any]] = []
    for native_order, (_, row) in enumerate(native.iterrows(), start=1):
        period = _optional_int(row.get("Period"))
        frame_id = _frame_id(row.get("Start Frame"))
        frame = _find_frame(frame_lookup, period, frame_id)
        if frame is None:
            continue
        native_type = _text(row.get("Type")) or "Unknown"
        event_type = _metrica_event_type(native_type)
        team = _text(row.get("Team"))
        player_label = _text(row.get("From"))
        player_id = f"{team}-{player_label}" if team and player_label else None
        start = _metrica_point(row.get("Start X"), row.get("Start Y"))
        position_source = "provider_event" if start else None
        if start is None:
            tracked = _tracked_player_point(frame, player_id, None)
            if tracked is not None:
                start = tracked
                position_source = "tracking_frame"
        end = _metrica_point(row.get("End X"), row.get("End Y"))
        elapsed = float(frame.timestamp)
        output.append(
            {
                "event_id": f"metrica-{native_order - 1}",
                "index": native_order,
                "match_id": match.match_id,
                "period": frame.period,
                "minute": int(elapsed // 60),
                "second": round(elapsed % 60, 4),
                "elapsed_seconds": round(elapsed, 4),
                "timestamp": _timestamp_text(elapsed),
                "team": team,
                "player": player_label,
                "player_id": player_id,
                "event_type": event_type,
                "location_x": start[0] if start else None,
                "location_y": start[1] if start else None,
                "end_location_x": end[0] if end else None,
                "end_location_y": end[1] if end else None,
                "pass_recipient": _text(row.get("To")),
                "pass_outcome": None if event_type == "Pass" else None,
                "shot_outcome": _text(row.get("Subtype")) if event_type == "Shot" else None,
                "position_source": position_source,
                "provider_event_type": native_type,
                "provider_event_subtype": _text(row.get("Subtype")),
                "provider_frame_id": frame_id,
                "provider_fully_extrapolated": None,
                "provider_player_observed": None,
                "provider_recipient_observed": None,
                "tracking_location_x": start[0] if start else None,
                "tracking_location_y": start[1] if start else None,
                "tracking_end_location_x": end[0] if end else None,
                "tracking_end_location_y": end[1] if end else None,
            }
        )
    return output


def _frame_lookup(
    sequence: TrackingSequence,
) -> dict[tuple[int, str], TrackingFrame]:
    """Index observed sequence frames by period and provider frame ID."""
    return {
        (int(frame.period), str(frame.frame_id)): frame
        for frame in sequence.frames
        if frame.is_observed
    }


def _find_frame(
    lookup: dict[tuple[int, str], TrackingFrame],
    period: int | None,
    frame_id: str | None,
) -> TrackingFrame | None:
    """Find one exact synchronized frame without temporal interpolation."""
    if frame_id is None:
        return None
    if period is not None:
        return lookup.get((period, frame_id))
    matches = [frame for (key_period, key_id), frame in lookup.items() if key_id == frame_id]
    return matches[0] if len(matches) == 1 else None


def _team_aliases(sequence: TrackingSequence, match: MatchInfo) -> dict[str, str]:
    """Map provider team IDs observed in tracking to canonical match names."""
    aliases: dict[str, str] = {}
    for frame in sequence.frames[:20]:
        for player in frame.players:
            if player.team_id and player.team_name:
                aliases[str(player.team_id)] = str(player.team_name)
    return aliases


def _tracked_player_point(
    frame: TrackingFrame,
    player_id: str | None,
    player_name: str | None,
) -> tuple[float, float] | None:
    """Return an exact same-frame actor position using stable provider identity."""
    candidates = [
        player
        for player in frame.players
        if player.position_valid
        and (
            (player_id is not None and str(player.player_id) == str(player_id))
            or (
                player_id is None
                and player_name is not None
                and player.player_name == player_name
            )
        )
    ]
    if len(candidates) != 1:
        return None
    return float(candidates[0].x), float(candidates[0].y)


def _tracked_player_observed(
    frame: TrackingFrame,
    player_id: str | None,
    player_name: str | None,
) -> bool | None:
    """Return provider detection status for one exact same-frame player."""
    candidates = [
        player
        for player in frame.players
        if (
            (player_id is not None and str(player.player_id) == str(player_id))
            or (
                player_id is None
                and player_name is not None
                and player.player_name == player_name
            )
        )
    ]
    if len(candidates) != 1:
        return None
    extrapolated = candidates[0].is_provider_extrapolated
    return None if extrapolated is None else not extrapolated


def _skillcorner_event_type(
    native_type: str | None,
    subtype: str | None,
    end_type: str,
) -> str:
    """Map documented SkillCorner event semantics to display types."""
    if native_type == "player_possession" and end_type == "shot":
        return "Shot"
    if native_type == "player_possession" and end_type == "pass":
        return "Pass"
    if native_type == "player_possession":
        return "Player Possession"
    if native_type == "on_ball_engagement":
        return "Pressure" if subtype else "On-ball Engagement"
    if native_type == "off_ball_run":
        return "Off-ball Run"
    if native_type == "passing_option":
        return "Passing Option"
    return native_type.replace("_", " ").title() if native_type else "Unknown"


def _metrica_event_type(value: str) -> str:
    """Return a common title for documented Metrica event labels."""
    lowered = value.strip().lower()
    if "pass" in lowered:
        return "Pass"
    if "shot" in lowered:
        return "Shot"
    if "challenge" in lowered:
        return "Pressure"
    return value.strip().title()


def _skillcorner_global_point(
    x: Any,
    y: Any,
    pitch_length: float,
    pitch_width: float,
) -> tuple[float, float] | None:
    """Normalize a finite centred-metric point in the global tracking frame."""
    x_value = _number(x)
    y_value = _number(y)
    if x_value is None or y_value is None:
        return None
    return centered_metric_to_pitch(x_value, y_value, pitch_length, pitch_width)


def _metrica_point(x: Any, y: Any) -> tuple[float, float] | None:
    """Normalize a finite Metrica unit-coordinate event point."""
    x_value = _number(x)
    y_value = _number(y)
    if x_value is None or y_value is None:
        return None
    return normalized_unit_to_pitch(x_value, y_value)


def _skillcorner_pass_outcome(value: Any) -> str | None:
    """Convert successful SkillCorner passes to common empty-outcome semantics."""
    text = (_text(value) or "").lower()
    if text == "successful":
        return None
    if text == "unsuccessful":
        return "Incomplete"
    if text == "offside":
        return "Pass Offside"
    return _text(value)


def _timestamp_text(seconds: float) -> str:
    """Format period-local seconds while retaining tenths or finer precision."""
    minute = int(seconds // 60)
    second = seconds % 60
    return f"00:{minute:02d}:{second:06.3f}"


def _frame_id(value: Any) -> str | None:
    """Return a stable integer-like provider frame ID."""
    number = _number(value)
    return str(int(number)) if number is not None else None


def _number(value: Any) -> float | None:
    """Return a finite float or None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _optional_int(value: Any) -> int | None:
    """Return an optional integer."""
    number = _number(value)
    return int(number) if number is not None else None


def _optional_bool(value: Any) -> bool | None:
    """Return an optional boolean without treating NaN as true."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return _truthy(value)


def _truthy(value: Any) -> bool:
    """Interpret documented boolean-like provider values."""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes"}


def _text(value: Any) -> str | None:
    """Return stripped text while excluding pandas missing values."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _identifier(value: Any) -> str | None:
    """Return stable text for integer-like provider identifiers."""
    number = _number(value)
    if number is not None and float(number).is_integer():
        return str(int(number))
    return _text(value)
