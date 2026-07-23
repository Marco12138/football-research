"""Interpretable geometric pressure metrics for StatsBomb 360 pass events."""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import pandas as pd

from .config import DEFAULT_CONFIG, ProjectConfig
from .data_loader import get_event_freeze_frame


def calculate_nearest_defender_metrics(
    event: Mapping[str, Any],
    freeze_frame: Mapping[str, Any],
    config: ProjectConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Calculate the passer-to-nearest-opponent distance at the event moment.

    StatsBomb coordinates are retained as raw pitch units. A second distance is
    estimated in metres by scaling the x and y axes from 120 x 80 to 105 x 68.
    The pressure band is a transparent project heuristic, not a StatsBomb label.
    """
    players = freeze_frame.get("freeze_frame") or []
    actors = [player for player in players if player.get("actor")]
    opponents = [
        player
        for player in players
        if not player.get("teammate") and _has_xy(player.get("location"))
    ]
    if len(actors) != 1 or not _has_xy(actors[0].get("location")):
        raise ValueError("A 360 pressure calculation requires exactly one located actor.")
    if not opponents:
        raise ValueError("A 360 pressure calculation requires at least one visible opponent.")

    passer_x, passer_y = actors[0]["location"][:2]
    candidates = []
    for opponent in opponents:
        opponent_x, opponent_y = opponent["location"][:2]
        delta_x = opponent_x - passer_x
        delta_y = opponent_y - passer_y
        distance_units = math.hypot(delta_x, delta_y)
        distance_m = math.hypot(
            delta_x * config.physical_pitch_length_m / config.pitch_length,
            delta_y * config.physical_pitch_width_m / config.pitch_width,
        )
        candidates.append((distance_m, distance_units, opponent_x, opponent_y))

    distance_m, distance_units, defender_x, defender_y = min(
        candidates, key=lambda candidate: candidate[0]
    )
    pressure_band, pressure_label_zh = _pressure_band(distance_m, config)
    return {
        "passer_x": float(passer_x),
        "passer_y": float(passer_y),
        "nearest_defender_x": float(defender_x),
        "nearest_defender_y": float(defender_y),
        "nearest_defender_distance_units": round(float(distance_units), 3),
        "nearest_defender_distance_m": round(float(distance_m), 3),
        "distance_pressure_band": pressure_band,
        "distance_pressure_label_zh": pressure_label_zh,
        "statsbomb_under_pressure": bool(event.get("under_pressure", False)),
    }


def build_pass_pressure_comparison(
    events: Sequence[Mapping[str, Any]],
    three_sixty: Mapping[str, Mapping[str, Any]],
    event_ids: Sequence[str],
    config: ProjectConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Build a reproducible comparison table for selected completed passes."""
    rows = []
    for order, event_id in enumerate(event_ids, start=1):
        event, frame = get_event_freeze_frame(events, three_sixty, event_id)
        pass_data = event.get("pass") or {}
        if _nested_name(event, "type") != "Pass":
            raise ValueError(f"Comparison event is not a pass: {event_id}")
        if pass_data.get("outcome"):
            raise ValueError(f"Comparison pass is not complete: {event_id}")
        if _nested_name(event, "team") != config.team_for_plots:
            raise ValueError(f"Comparison pass is not by {config.team_for_plots}: {event_id}")

        metrics = calculate_nearest_defender_metrics(event, frame, config=config)
        start = event.get("location") or [None, None]
        end = pass_data.get("end_location") or [None, None]
        players = frame.get("freeze_frame") or []
        teammate_count = sum(bool(player.get("teammate")) for player in players)
        row = {
            "comparison_order": order,
            "event_id": event_id,
            "minute": event.get("minute"),
            "second": event.get("second"),
            "timestamp": event.get("timestamp"),
            "passer": _nested_name(event, "player"),
            "recipient": _nested_name(pass_data, "recipient"),
            "start_x": _xy_value(start, 0),
            "start_y": _xy_value(start, 1),
            "end_x": _xy_value(end, 0),
            "end_y": _xy_value(end, 1),
            "x_progression": round(float(end[0] - start[0]), 1),
            "pass_height": _nested_name(pass_data, "height"),
            "pass_outcome": "Complete",
            "box_entry": _is_box_entry(start, end),
            "visible_players": len(players),
            "visible_teammates": teammate_count,
            "visible_opponents": len(players) - teammate_count,
            **metrics,
        }
        rows.append(row)
    return pd.DataFrame(rows)


def _pressure_band(distance_m: float, config: ProjectConfig) -> tuple[str, str]:
    """Classify geometric pressure using configurable metre thresholds."""
    if distance_m < config.pressure_high_max_m:
        return "high", "近距离高压"
    if distance_m < config.pressure_medium_max_m:
        return "medium", "中距离压力"
    return "low", "远距离低压"


def _is_box_entry(start: Sequence[Any], end: Sequence[Any]) -> bool:
    """Return whether a pass enters the StatsBomb penalty-area rectangle."""
    if len(start) < 2 or len(end) < 2:
        return False
    start_in_box = start[0] >= 102 and 18 <= start[1] <= 62
    end_in_box = end[0] >= 102 and 18 <= end[1] <= 62
    return bool(end_in_box and not start_in_box)


def _has_xy(value: Any) -> bool:
    """Return whether a value contains at least two numeric coordinates."""
    return (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )


def _nested_name(container: Mapping[str, Any], key: str) -> str | None:
    """Return a nested StatsBomb name value."""
    value = container.get(key)
    return value.get("name") if isinstance(value, Mapping) else None


def _xy_value(value: Sequence[Any], index: int) -> Any:
    """Read one coordinate without raising on short values."""
    return value[index] if len(value) > index else None
