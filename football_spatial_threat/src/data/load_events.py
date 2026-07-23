"""Load and flatten StatsBomb event data for the selected match."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


EVENT_COLUMNS = [
    "event_id",
    "index",
    "period",
    "minute",
    "second",
    "timestamp",
    "team",
    "player",
    "event_type",
    "location_x",
    "location_y",
    "pass_end_x",
    "pass_end_y",
    "pass_outcome",
    "pass_type",
    "play_pattern",
    "under_pressure",
]


def load_events(events_path: str | Path) -> pd.DataFrame:
    """Read a StatsBomb events JSON file and return a flattened DataFrame.

    Missing nested fields are represented as None rather than raising errors.
    """
    path = Path(events_path)
    with path.open("r", encoding="utf-8") as file:
        events = json.load(file)
    rows = [_flatten_event(event) for event in events]
    return pd.DataFrame(rows, columns=EVENT_COLUMNS)


def _flatten_event(event: dict[str, Any]) -> dict[str, Any]:
    """Flatten one StatsBomb event into the project event schema."""
    location = _list_or_none(event.get("location"))
    pass_data = event.get("pass") or {}
    pass_end = _list_or_none(pass_data.get("end_location"))
    return {
        "event_id": event.get("id"),
        "index": event.get("index"),
        "period": event.get("period"),
        "minute": event.get("minute"),
        "second": event.get("second"),
        "timestamp": event.get("timestamp"),
        "team": _nested_name(event, "team"),
        "player": _nested_name(event, "player"),
        "event_type": _nested_name(event, "type"),
        "location_x": _list_value(location, 0),
        "location_y": _list_value(location, 1),
        "pass_end_x": _list_value(pass_end, 0),
        "pass_end_y": _list_value(pass_end, 1),
        "pass_outcome": _nested_name(pass_data, "outcome"),
        "pass_type": _nested_name(pass_data, "type"),
        "play_pattern": _nested_name(event, "play_pattern"),
        "under_pressure": event.get("under_pressure", False),
    }


def _nested_name(container: dict[str, Any], key: str) -> str | None:
    """Return container[key]['name'] when present."""
    value = container.get(key)
    if isinstance(value, dict):
        return value.get("name")
    return None


def _list_or_none(value: Any) -> list[Any] | None:
    """Return a list-like value or None."""
    return value if isinstance(value, list) else None


def _list_value(value: list[Any] | None, index: int) -> Any:
    """Safely read one item from a list-like value."""
    if value is None or len(value) <= index:
        return None
    return value[index]
