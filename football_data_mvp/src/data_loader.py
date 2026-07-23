"""Data loading utilities for event and optional position data."""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any, Mapping, Sequence

import pandas as pd
import requests

from .config import DEFAULT_CONFIG


EVENT_FIELDS = [
    "match_id",
    "team",
    "player",
    "player_id",
    "event_type",
    "minute",
    "second",
    "location_x",
    "location_y",
    "end_location_x",
    "end_location_y",
    "pass_outcome",
    "pass_type",
    "shot_outcome",
    "possession_id",
]

POSITION_FIELDS = [
    "frame_id",
    "timestamp",
    "player_id",
    "team",
    "x",
    "y",
    "vx",
    "vy",
    "speed",
]


def download_default_statsbomb_events(output_path: str | Path, force: bool = False) -> Path:
    """Download the default StatsBomb events JSON with simple local caching."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        _validate_json(path)
        return path
    response = requests.get(DEFAULT_CONFIG.events_url, timeout=30)
    if response.status_code != 200:
        raise RuntimeError(f"Failed to download StatsBomb events: HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("StatsBomb response was not valid JSON.") from exc
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def download_default_statsbomb_360(output_path: str | Path, force: bool = False) -> Path:
    """Download the pinned StatsBomb 360 JSON with validated local caching.

    The pinned source is intentional: the current StatsBomb ``master`` 360
    file uses event UUIDs that do not match the unchanged event file for this
    match. The original official snapshot preserves a reproducible UUID join.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        payload = _read_json(path)
        _validate_three_sixty_payload(payload, source=str(path))
        return path

    try:
        response = requests.get(DEFAULT_CONFIG.three_sixty_url, timeout=60)
    except requests.RequestException as exc:
        raise RuntimeError(
            "Failed to download StatsBomb 360 data and no valid cache was available."
        ) from exc
    if response.status_code != 200:
        raise RuntimeError(f"Failed to download StatsBomb 360 data: HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("StatsBomb 360 response was not valid JSON.") from exc
    _validate_three_sixty_payload(payload, source=DEFAULT_CONFIG.three_sixty_url)

    temporary_path = path.with_suffix(path.suffix + ".tmp")
    try:
        temporary_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return path


def load_statsbomb_raw_events(path: str | Path) -> list[dict[str, Any]]:
    """Load unflattened StatsBomb event records for event-level joins."""
    payload = _read_json(Path(path))
    if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
        raise RuntimeError(f"StatsBomb events must be a JSON list of objects: {path}")
    return payload


def load_three_sixty(path: str | Path) -> dict[str, dict[str, Any]]:
    """Load StatsBomb 360 records indexed by event UUID."""
    payload = _read_json(Path(path))
    _validate_three_sixty_payload(payload, source=str(path))
    indexed = {record["event_uuid"]: record for record in payload}
    if len(indexed) != len(payload):
        raise RuntimeError(f"StatsBomb 360 data contains duplicate event UUIDs: {path}")
    return indexed


def validate_three_sixty_event_links(
    events: Sequence[Mapping[str, Any]],
    three_sixty: Mapping[str, Mapping[str, Any]],
) -> dict[str, int]:
    """Validate that every 360 event UUID has a matching event record."""
    event_ids = {str(event.get("id")) for event in events if event.get("id")}
    frame_ids = set(three_sixty)
    matched = event_ids & frame_ids
    unmatched = frame_ids - event_ids
    if unmatched:
        raise RuntimeError(
            "StatsBomb event/360 UUID mismatch: "
            f"{len(unmatched)} of {len(frame_ids)} freeze frames are unmatched. "
            "Use the pinned official 360 snapshot configured for this project."
        )
    return {
        "event_count": len(event_ids),
        "three_sixty_count": len(frame_ids),
        "matched_count": len(matched),
    }


def get_event_freeze_frame(
    events: Sequence[Mapping[str, Any]],
    three_sixty: Mapping[str, Mapping[str, Any]],
    event_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return one StatsBomb event and its directly linked 360 freeze-frame."""
    event = next((dict(item) for item in events if item.get("id") == event_id), None)
    if event is None:
        raise KeyError(f"StatsBomb event not found: {event_id}")
    frame = three_sixty.get(event_id)
    if frame is None:
        raise KeyError(f"StatsBomb 360 freeze-frame not found for event: {event_id}")
    return event, dict(frame)


def summarize_selected_pass_360(
    event: Mapping[str, Any],
    freeze_frame: Mapping[str, Any],
    pressure_metrics: Mapping[str, Any] | None = None,
) -> pd.DataFrame:
    """Build a one-row research summary for the selected 360 pass event."""
    if _nested_name(dict(event), "type") != "Pass":
        raise ValueError("The selected StatsBomb event is not a pass.")
    pass_data = event.get("pass") or {}
    locations = freeze_frame.get("freeze_frame") or []
    start = event.get("location") or [None, None]
    end = pass_data.get("end_location") or [None, None]
    teammate_count = sum(bool(player.get("teammate")) for player in locations)
    goalkeeper_count = sum(bool(player.get("keeper")) for player in locations)
    row = {
        "match_id": DEFAULT_CONFIG.match_id,
        "event_id": event.get("id"),
        "index": event.get("index"),
        "period": event.get("period"),
        "minute": event.get("minute"),
        "second": event.get("second"),
        "timestamp": event.get("timestamp"),
        "team": _nested_name(dict(event), "team"),
        "passer": _nested_name(dict(event), "player"),
        "recipient": _nested_name(pass_data, "recipient"),
        "start_x": _list_value(start, 0),
        "start_y": _list_value(start, 1),
        "end_x": _list_value(end, 0),
        "end_y": _list_value(end, 1),
        "pass_outcome": _nested_name(pass_data, "outcome") or "Complete",
        "pass_height": _nested_name(pass_data, "height"),
        "under_pressure": bool(event.get("under_pressure", False)),
        "play_pattern": _nested_name(dict(event), "play_pattern"),
        "visible_players": len(locations),
        "visible_teammates": teammate_count,
        "visible_opponents": len(locations) - teammate_count,
        "visible_goalkeepers": goalkeeper_count,
        "statsbomb_360_commit": DEFAULT_CONFIG.statsbomb_360_commit,
    }
    if pressure_metrics:
        row.update(pressure_metrics)
    return pd.DataFrame([row])


def load_event_data(path: str | Path, provider: str = "auto") -> pd.DataFrame:
    """Load event data from StatsBomb JSON, generic JSON, or CSV.

    Required target fields are listed in EVENT_FIELDS. Missing fields are created
    with None and reported as warnings.
    """
    data_path = Path(path)
    if provider == "auto":
        provider = _infer_provider(data_path)
    if provider == "statsbomb":
        frame = _load_statsbomb_events(data_path)
    elif data_path.suffix.lower() == ".csv":
        frame = pd.read_csv(data_path)
    elif data_path.suffix.lower() == ".json":
        frame = pd.DataFrame(json.loads(data_path.read_text(encoding="utf-8")))
    else:
        raise ValueError(f"Unsupported event data file: {data_path}")
    return ensure_event_schema(frame)


def load_position_data(path: str | Path) -> pd.DataFrame:
    """Load optional position/tracking-like data and fill missing fields."""
    data_path = Path(path)
    if data_path.suffix.lower() == ".csv":
        frame = pd.read_csv(data_path)
    elif data_path.suffix.lower() == ".json":
        frame = pd.DataFrame(json.loads(data_path.read_text(encoding="utf-8")))
    else:
        raise ValueError(f"Unsupported position data file: {data_path}")
    missing = [column for column in POSITION_FIELDS if column not in frame.columns]
    if missing:
        warnings.warn(f"Position data missing fields; filled with None: {missing}", stacklevel=2)
        for column in missing:
            frame[column] = None
    return frame[POSITION_FIELDS]


def ensure_event_schema(frame: pd.DataFrame) -> pd.DataFrame:
    """Ensure all MVP event fields exist in a stable order."""
    output = frame.copy()
    missing = [column for column in EVENT_FIELDS if column not in output.columns]
    if missing:
        warnings.warn(f"Event data missing fields; filled with None: {missing}", stacklevel=2)
        for column in missing:
            output[column] = None
    return output[EVENT_FIELDS]


def _load_statsbomb_events(path: Path) -> pd.DataFrame:
    """Flatten a StatsBomb events JSON file into the MVP schema."""
    events = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for event in events:
        location = _list_or_none(event.get("location"))
        pass_data = event.get("pass") or {}
        pass_end = _list_or_none(pass_data.get("end_location"))
        shot_data = event.get("shot") or {}
        rows.append(
            {
                "match_id": DEFAULT_CONFIG.match_id,
                "team": _nested_name(event, "team"),
                "player": _nested_name(event, "player"),
                "player_id": _nested_id(event, "player"),
                "event_type": _nested_name(event, "type"),
                "minute": event.get("minute"),
                "second": event.get("second"),
                "location_x": _list_value(location, 0),
                "location_y": _list_value(location, 1),
                "end_location_x": _list_value(pass_end, 0),
                "end_location_y": _list_value(pass_end, 1),
                "pass_outcome": _nested_name(pass_data, "outcome"),
                "pass_type": _nested_name(pass_data, "type"),
                "shot_outcome": _nested_name(shot_data, "outcome"),
                "possession_id": event.get("possession"),
            }
        )
    return pd.DataFrame(rows)


def _infer_provider(path: Path) -> str:
    """Infer whether a JSON file looks like StatsBomb events."""
    if path.suffix.lower() != ".json":
        return "generic"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return "generic"
    if isinstance(data, list) and data and isinstance(data[0], dict) and "type" in data[0] and "possession" in data[0]:
        return "statsbomb"
    return "generic"


def _validate_json(path: Path) -> None:
    """Raise if a cached JSON file is invalid."""
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cached file is not valid JSON: {path}") from exc


def _read_json(path: Path) -> Any:
    """Read JSON with a clear error for missing or malformed files."""
    if not path.exists():
        raise FileNotFoundError(f"JSON file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cached file is not valid JSON: {path}") from exc


def _validate_three_sixty_payload(payload: Any, source: str) -> None:
    """Validate the minimum StatsBomb 360 list structure."""
    if not isinstance(payload, list) or not payload:
        raise RuntimeError(f"StatsBomb 360 data must be a non-empty JSON list: {source}")
    for index, record in enumerate(payload):
        if not isinstance(record, dict):
            raise RuntimeError(f"StatsBomb 360 row {index} is not an object: {source}")
        if not isinstance(record.get("event_uuid"), str):
            raise RuntimeError(f"StatsBomb 360 row {index} has no event_uuid: {source}")
        if not isinstance(record.get("freeze_frame"), list):
            raise RuntimeError(f"StatsBomb 360 row {index} has no freeze_frame list: {source}")


def _nested_name(container: dict[str, Any], key: str) -> str | None:
    """Return container[key]['name'] when available."""
    value = container.get(key)
    if isinstance(value, dict):
        return value.get("name")
    return None


def _nested_id(container: dict[str, Any], key: str) -> int | None:
    """Return container[key]['id'] when available."""
    value = container.get(key)
    if isinstance(value, dict):
        return value.get("id")
    return None


def _list_or_none(value: Any) -> list[Any] | None:
    """Return value when it is a list, otherwise None."""
    return value if isinstance(value, list) else None


def _list_value(value: list[Any] | None, index: int) -> Any:
    """Safely read one item from a list-like value."""
    if value is None or len(value) <= index:
        return None
    return value[index]
