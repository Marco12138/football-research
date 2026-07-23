"""Preprocessing helpers for the single-match MVP."""

from __future__ import annotations

import warnings

import pandas as pd

from .config import DEFAULT_CONFIG

CORE_EVENT_TYPES = {"pass", "shot", "carry", "ball receipt*", "dribble"}

CLEAN_EVENT_FIELDS = [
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
    "shot_outcome",
    "possession_id",
]

NUMERIC_FIELDS = [
    "match_id",
    "player_id",
    "minute",
    "second",
    "location_x",
    "location_y",
    "end_location_x",
    "end_location_y",
    "possession_id",
]

TEXT_FIELDS = ["team", "player", "event_type", "pass_outcome", "shot_outcome"]


def preprocess_events(events: pd.DataFrame, match_id: int | None = None) -> pd.DataFrame:
    """Clean event data into the MVP schema and keep core on-ball events."""
    output = _ensure_clean_columns(events)
    output = standardize_coordinates(output)
    if match_id is not None:
        output = filter_match(output, match_id)
    output = _coerce_clean_types(output)
    output = _fill_clean_missing_values(output)
    output = output[output["event_type"].str.lower().isin(CORE_EVENT_TYPES)].copy()
    return output[CLEAN_EVENT_FIELDS].reset_index(drop=True)


def standardize_coordinates(frame: pd.DataFrame, input_length: float | None = None, input_width: float | None = None) -> pd.DataFrame:
    """Standardize event coordinates to a 120 x 80 pitch.

    If input dimensions are not supplied, the function keeps StatsBomb-like
    120 x 80 data unchanged and scales 100 x 100 style data to 120 x 80.
    """
    output = frame.copy()
    x_columns = ["location_x", "end_location_x"]
    y_columns = ["location_y", "end_location_y"]
    if input_length is None or input_width is None:
        max_x = pd.to_numeric(output[x_columns].stack(), errors="coerce").max()
        max_y = pd.to_numeric(output[y_columns].stack(), errors="coerce").max()
        if pd.notna(max_x) and max_x <= 100 and pd.notna(max_y) and max_y <= 100:
            input_length, input_width = 100.0, 100.0
        else:
            input_length, input_width = DEFAULT_CONFIG.pitch_length, DEFAULT_CONFIG.pitch_width
    for column in x_columns:
        output[column] = pd.to_numeric(output[column], errors="coerce") * DEFAULT_CONFIG.pitch_length / float(input_length)
    for column in y_columns:
        output[column] = pd.to_numeric(output[column], errors="coerce") * DEFAULT_CONFIG.pitch_width / float(input_width)
    return output


def filter_match(frame: pd.DataFrame, match_id: int) -> pd.DataFrame:
    """Return events for a single match ID."""
    if "match_id" not in frame.columns:
        warnings.warn("match_id field missing; returning all events.", stacklevel=2)
        return frame.copy()
    return frame[pd.to_numeric(frame["match_id"], errors="coerce").eq(match_id)].copy().reset_index(drop=True)


def extract_passes(frame: pd.DataFrame) -> pd.DataFrame:
    """Extract pass events."""
    return frame[frame["event_type"].astype(str).str.lower().eq("pass")].copy().reset_index(drop=True)


def extract_shots(frame: pd.DataFrame) -> pd.DataFrame:
    """Extract shot events."""
    return frame[frame["event_type"].astype(str).str.lower().eq("shot")].copy().reset_index(drop=True)


def summarize_events(frame: pd.DataFrame) -> pd.DataFrame:
    """Create a basic summary by team, player, and event type."""
    group_columns = ["team", "player", "event_type"]
    summary = (
        frame.groupby(group_columns, dropna=False)
        .size()
        .reset_index(name="event_count")
        .sort_values(["event_count", "team", "player"], ascending=[False, True, True])
        .reset_index(drop=True)
    )
    return summary


def summarize_match(frame: pd.DataFrame) -> pd.DataFrame:
    """Create a compact match-level summary table."""
    passes = extract_passes(frame)
    shots = extract_shots(frame)
    completed_passes = passes[_is_completed_pass_series(passes["pass_outcome"])]
    teams = sorted([team for team in frame["team"].dropna().unique()])
    return pd.DataFrame(
        [
            {
                "match_id": frame["match_id"].dropna().iloc[0] if frame["match_id"].notna().any() else None,
                "teams": " vs ".join(teams),
                "total_events": int(len(frame)),
                "passes": int(len(passes)),
                "completed_passes": int(len(completed_passes)),
                "shots": int(len(shots)),
                "players": int(frame["player_id"].nunique(dropna=True)),
            }
        ]
    )


def select_position_frame(positions: pd.DataFrame, frame_id: int | None = None, possession_id: int | None = None) -> pd.DataFrame:
    """Select one frame or possession from optional position data."""
    output = positions.copy()
    if possession_id is not None and "possession_id" in output.columns:
        output = output[output["possession_id"].eq(possession_id)]
    if frame_id is None and "frame_id" in output.columns and not output.empty:
        frame_id = int(output["frame_id"].dropna().iloc[0])
    if frame_id is not None and "frame_id" in output.columns:
        output = output[output["frame_id"].eq(frame_id)]
    return output.reset_index(drop=True)


def _ensure_clean_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Ensure all clean-event fields are present before type coercion."""
    output = frame.copy()
    missing = [column for column in CLEAN_EVENT_FIELDS if column not in output.columns]
    if missing:
        warnings.warn(f"Event data missing fields; filled with None: {missing}", stacklevel=2)
        for column in missing:
            output[column] = None
    return output


def _coerce_clean_types(frame: pd.DataFrame) -> pd.DataFrame:
    """Coerce numeric and text fields used by the clean event table."""
    output = frame.copy()
    for column in NUMERIC_FIELDS:
        output[column] = pd.to_numeric(output[column], errors="coerce")
    for column in TEXT_FIELDS:
        output[column] = output[column].fillna("").astype(str)
    return output


def _fill_clean_missing_values(frame: pd.DataFrame) -> pd.DataFrame:
    """Fill display/grouping fields while preserving missing outcomes."""
    output = frame.copy()
    output["team"] = output["team"].replace("", "Unknown")
    output["player"] = output["player"].replace("", "Unknown")
    output["event_type"] = output["event_type"].replace("", "Unknown")
    output["minute"] = output["minute"].fillna(0).astype(int)
    output["second"] = output["second"].fillna(0).astype(int)
    return output


def _is_completed_pass_series(pass_outcome: pd.Series) -> pd.Series:
    """Return True for StatsBomb-style completed pass outcomes."""
    outcome = pass_outcome.fillna("").astype(str).str.strip()
    return outcome.eq("") | outcome.str.lower().isin({"nan", "none", "null"})
