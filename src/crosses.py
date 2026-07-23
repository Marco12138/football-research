"""Cross identification and enrichment logic."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import AnalysisConfig


def add_time_periods(events: pd.DataFrame, config: AnalysisConfig) -> pd.DataFrame:
    """Assign each event to a configurable match time period."""
    events = events.copy()
    events["time_period"] = events["minute"].apply(lambda minute: _label_time_period(minute, config))
    return events


def identify_crosses(events: pd.DataFrame, config: AnalysisConfig) -> pd.DataFrame:
    """Return pass events enriched with cross identification features."""
    events = add_time_periods(events, config)
    passes = events[events["event_type"].str.lower().eq("pass")].copy()
    passes["start_zone"] = passes.apply(lambda row: get_start_zone(row, config), axis=1)
    passes["end_zone"] = passes.apply(lambda row: get_end_zone(row, config), axis=1)
    passes["is_box_entry"] = passes.apply(
        lambda row: _point_in_zone(row["end_location_x"], row["end_location_y"], config.box_zone),
        axis=1,
    )

    explicit_cross = (
        passes["pass_type"].str.lower().str.contains("cross", na=False)
        | passes.get("is_cross_tag", False).astype(str).str.lower().isin({"true", "1", "yes", "cross"})
    )
    inferred_cross = passes["start_zone"].str.contains("wing", na=False) & passes["end_zone"].isin(["box", "near_box"])

    passes["is_cross"] = explicit_cross | inferred_cross
    crosses = passes[passes["is_cross"]].copy()
    crosses["cross_type"] = crosses.apply(lambda row: classify_cross_type(row), axis=1)
    crosses["is_completed"] = crosses["pass_outcome"].apply(is_completed_pass)
    return crosses.reset_index(drop=True)


def classify_cross_type(row: pd.Series) -> str:
    """Classify a cross by pass height, falling back to a generic delivery label."""
    height = str(row.get("pass_height", "")).strip().lower()
    if not height:
        return "wide-area delivery"
    if "ground" in height:
        return "ground"
    if "low" in height:
        return "low"
    if "high" in height or "aerial" in height:
        return "high"
    return "wide-area delivery"


def is_completed_pass(pass_outcome: object) -> bool:
    """Return True when a pass outcome implies the pass was completed."""
    outcome = str(pass_outcome).strip().lower()
    return outcome in {"", "nan", "none", "complete", "completed", "successful", "success"}


def get_start_zone(row: pd.Series, config: AnalysisConfig) -> str:
    """Return the configured start zone name for an event."""
    x = row.get("location_x", np.nan)
    y = row.get("location_y", np.nan)
    if _point_in_zone(x, y, config.wide_zones["left_wing_final_third"]):
        return "left_wing_final_third"
    if _point_in_zone(x, y, config.wide_zones["right_wing_final_third"]):
        return "right_wing_final_third"
    if x >= config.pitch_length * 2 / 3:
        return "central_final_third"
    return "other"


def get_end_zone(row: pd.Series, config: AnalysisConfig) -> str:
    """Return a compact landing-zone label for an event."""
    x = row.get("end_location_x", np.nan)
    y = row.get("end_location_y", np.nan)
    if _point_in_zone(x, y, config.box_zone):
        return "box"
    if _point_in_zone(x, y, config.near_box_zone):
        return "near_box"
    if x >= config.pitch_length * 2 / 3:
        return "final_third_outside_box"
    return "other"


def _label_time_period(minute: int, config: AnalysisConfig) -> str:
    """Label a minute with the configured time bin."""
    for label, start_minute, end_minute in config.time_bins:
        if start_minute <= minute <= end_minute:
            return label
    return "unclassified"


def _point_in_zone(x: object, y: object, zone) -> bool:
    """Return True if the coordinates are numeric and inside a zone."""
    if pd.isna(x) or pd.isna(y):
        return False
    return zone.contains(float(x), float(y))

