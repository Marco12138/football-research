"""Data loading and normalization helpers."""

from __future__ import annotations

import json
import ast
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from .config import AnalysisConfig, REQUIRED_COLUMNS


COLUMN_ALIASES = {
    "team.name": "team",
    "team_name": "team",
    "player.name": "player",
    "player_name": "player",
    "type": "event_type",
    "type.name": "event_type",
    "type_name": "event_type",
    "eventName": "event_type",
    "subEventName": "pass_type",
    "pass.type.name": "pass_type",
    "pass_subtype": "pass_type",
    "pass_cross": "is_cross_tag",
    "pass.cross": "is_cross_tag",
    "pass.height.name": "pass_height",
    "pass_height.name": "pass_height",
    "pass.outcome.name": "pass_outcome",
    "pass_outcome.name": "pass_outcome",
    "shot.outcome.name": "shot_outcome",
    "shot_outcome.name": "shot_outcome",
    "possession": "possession_id",
    "x": "location_x",
    "y": "location_y",
    "end_x": "end_location_x",
    "end_y": "end_location_y",
}


def load_events(path: str | Path, config: AnalysisConfig, provider: str = "auto") -> pd.DataFrame:
    """Load event data from CSV, JSON, or JSONL and normalize core fields."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    if path.suffix.lower() == ".csv":
        events = pd.read_csv(path, low_memory=False)
    elif path.suffix.lower() in {".jsonl", ".ndjson"}:
        events = pd.read_json(path, lines=True)
    elif path.suffix.lower() == ".json":
        events = _read_json_events(path)
    else:
        raise ValueError("Supported input formats are .csv, .json, .jsonl, and .ndjson")

    events = normalize_events(events, config=config, provider=provider)
    return events


def normalize_events(events: pd.DataFrame, config: AnalysisConfig, provider: str = "auto") -> pd.DataFrame:
    """Normalize column names, coordinates, timestamps, and optional fields."""
    events = events.copy()
    events = _flatten_common_nested_columns(events)
    events = events.rename(columns={k: v for k, v in COLUMN_ALIASES.items() if k in events.columns})
    events = _extract_location_columns(events)

    for column in REQUIRED_COLUMNS:
        if column not in events.columns:
            events[column] = np.nan

    if "is_cross_tag" not in events.columns:
        events["is_cross_tag"] = False

    events["period"] = pd.to_numeric(events["period"], errors="coerce").fillna(1).astype(int)
    events["minute"] = pd.to_numeric(events["minute"], errors="coerce").fillna(0).astype(int)
    events["second"] = pd.to_numeric(events["second"], errors="coerce").fillna(0).astype(int)

    for column in ["location_x", "location_y", "end_location_x", "end_location_y"]:
        events[column] = pd.to_numeric(events[column], errors="coerce")

    events = _normalize_coordinates(events, config=config, provider=provider)
    events["elapsed_seconds"] = events["minute"] * 60 + events["second"]
    events["event_type"] = events["event_type"].fillna("").astype(str)
    events["pass_type"] = events["pass_type"].fillna("").astype(str)
    events["pass_height"] = events["pass_height"].fillna("").astype(str)
    events["pass_outcome"] = events["pass_outcome"].fillna("").astype(str)
    events["shot_outcome"] = events["shot_outcome"].fillna("").astype(str)
    events["team"] = events["team"].fillna("Unknown").astype(str)
    events["player"] = events["player"].fillna("Unknown").astype(str)

    return events.sort_values(["match_id", "period", "elapsed_seconds"]).reset_index(drop=True)


def validate_required_columns(events: pd.DataFrame, required_columns: Iterable[str] = REQUIRED_COLUMNS) -> list[str]:
    """Return required columns that are absent from the dataframe."""
    return [column for column in required_columns if column not in events.columns]


def make_sample_events() -> pd.DataFrame:
    """Create a tiny synthetic dataset that exercises the full pipeline."""
    rows = [
        _event(1, "Argentina", "Di Maria", 1, 12, 4, "Pass", "Cross", "High Pass", "", 101, 8, 110, 42, "", 11),
        _event(1, "Argentina", "Messi", 1, 12, 9, "Shot", "", "", "", 112, 41, 120, 40, "Goal", 11),
        _event(1, "France", "Mbappe", 1, 23, 10, "Pass", "", "Low Pass", "Incomplete", 98, 74, 106, 56, "", 20),
        _event(1, "France", "Griezmann", 1, 23, 14, "Shot", "", "", "", 108, 55, 120, 38, "Saved", 20),
        _event(1, "Argentina", "Molina", 1, 36, 30, "Pass", "", "Ground Pass", "", 88, 5, 104, 28, "", 32),
        _event(1, "Argentina", "Alvarez", 1, 36, 39, "Shot", "", "", "", 108, 29, 120, 42, "Off T", 32),
        _event(1, "France", "Kounde", 2, 58, 2, "Pass", "Cross", "High Pass", "Incomplete", 96, 76, 113, 33, "", 44),
        _event(1, "Argentina", "Otamendi", 2, 58, 6, "Clearance", "", "", "", 111, 34, 85, 45, "", 45),
        _event(1, "France", "Theo Hernandez", 2, 72, 20, "Pass", "Cross", "Ground Pass", "", 100, 7, 115, 51, "", 50),
        _event(1, "France", "Giroud", 2, 72, 28, "Shot", "", "", "", 115, 51, 120, 40, "Blocked", 50),
        _event(1, "Argentina", "Tagliafico", 2, 84, 15, "Pass", "", "", "", 97, 73, 105, 63, "", 61),
        _event(1, "Argentina", "Lautaro", 2, 84, 35, "Shot", "", "", "", 111, 50, 120, 40, "Saved", 61),
    ]
    return pd.DataFrame(rows)


def save_sample_events(path: str | Path) -> Path:
    """Write sample events to disk and return the output path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sample = make_sample_events()
    sample.to_csv(path, index=False)
    return path


def _event(
    match_id: int,
    team: str,
    player: str,
    period: int,
    minute: int,
    second: int,
    event_type: str,
    pass_type: str,
    pass_height: str,
    pass_outcome: str,
    location_x: float,
    location_y: float,
    end_location_x: float,
    end_location_y: float,
    shot_outcome: str,
    possession_id: int,
) -> dict:
    """Build a normalized sample event row."""
    return {
        "match_id": match_id,
        "team": team,
        "player": player,
        "period": period,
        "minute": minute,
        "second": second,
        "event_type": event_type,
        "pass_type": pass_type,
        "pass_height": pass_height,
        "pass_outcome": pass_outcome,
        "location_x": location_x,
        "location_y": location_y,
        "end_location_x": end_location_x,
        "end_location_y": end_location_y,
        "shot_outcome": shot_outcome,
        "possession_id": possession_id,
    }


def _read_json_events(path: Path) -> pd.DataFrame:
    """Read event data from flexible JSON layouts."""
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, list):
        return pd.json_normalize(data)
    if isinstance(data, dict) and "events" in data:
        return pd.json_normalize(data["events"])
    return pd.json_normalize(data)


def _flatten_common_nested_columns(events: pd.DataFrame) -> pd.DataFrame:
    """Flatten common StatsBomb-style dict columns when present."""
    events = events.copy()
    for column in ["team", "player", "type", "pass_type", "pass_height", "pass_outcome", "shot_outcome"]:
        if column in events.columns and events[column].map(lambda value: isinstance(value, dict)).any():
            events[column] = events[column].map(lambda value: value.get("name") if isinstance(value, dict) else value)
    return events


def _extract_location_columns(events: pd.DataFrame) -> pd.DataFrame:
    """Extract x/y coordinates from list-like location columns."""
    events = events.copy()
    if "location" in events.columns and _should_extract(events, "location_x", "location_y"):
        events["location_x"] = events["location"].map(lambda value: _list_item(value, 0))
        events["location_y"] = events["location"].map(lambda value: _list_item(value, 1))
    if "end_location" in events.columns and _should_extract(events, "end_location_x", "end_location_y"):
        events["end_location_x"] = events["end_location"].map(lambda value: _list_item(value, 0))
        events["end_location_y"] = events["end_location"].map(lambda value: _list_item(value, 1))
    if "pass.end_location" in events.columns and _should_extract(events, "end_location_x", "end_location_y"):
        events["end_location_x"] = events["pass.end_location"].map(lambda value: _list_item(value, 0))
        events["end_location_y"] = events["pass.end_location"].map(lambda value: _list_item(value, 1))
    return events


def _should_extract(events: pd.DataFrame, x_column: str, y_column: str) -> bool:
    """Return True when coordinate columns are absent or effectively empty."""
    if x_column not in events.columns or y_column not in events.columns:
        return True
    return events[[x_column, y_column]].notna().sum().sum() == 0


def _list_item(value: object, index: int) -> float:
    """Return an item from a list-like value, including CSV stringified lists."""
    parsed = value
    if isinstance(value, str) and value.startswith("[") and value.endswith("]"):
        try:
            parsed = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return np.nan
    if isinstance(parsed, list) and len(parsed) > index:
        return parsed[index]
    return np.nan


def _normalize_coordinates(events: pd.DataFrame, config: AnalysisConfig, provider: str) -> pd.DataFrame:
    """Normalize source coordinates to the configured StatsBomb-like pitch size."""
    events = events.copy()
    coordinate_values_x = events[["location_x", "end_location_x"]].to_numpy(dtype=float)
    coordinate_values_y = events[["location_y", "end_location_y"]].to_numpy(dtype=float)
    max_x = np.nanmax(coordinate_values_x) if not np.isnan(coordinate_values_x).all() else config.pitch_length
    max_y = np.nanmax(coordinate_values_y) if not np.isnan(coordinate_values_y).all() else config.pitch_width

    source_length = config.source_pitch_length
    source_width = config.source_pitch_width
    if provider.lower() == "wyscout" or (provider.lower() == "auto" and max_x <= 100.0 and max_y <= 100.0):
        source_length = 100.0
        source_width = 100.0

    x_scale = config.pitch_length / source_length
    y_scale = config.pitch_width / source_width
    for column in ["location_x", "end_location_x"]:
        events[column] = events[column] * x_scale
    for column in ["location_y", "end_location_y"]:
        events[column] = events[column] * y_scale
    return events
