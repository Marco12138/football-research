"""Provider-neutral event actions and possession-chain outcomes."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .config import EventValueConfig


ACTION_COLUMNS = [
    "action_id", "event_id", "match_id", "index", "period", "timestamp",
    "elapsed_seconds", "possession_id", "possession_team", "team", "player",
    "player_id", "action_type", "result", "start_x", "start_y", "end_x",
    "end_y", "start_zone", "end_zone", "progression", "under_pressure",
    "final_third_entry", "box_entry", "shot_outcome", "shot_xg",
    "possession_ends_in_shot", "possession_ends_in_goal", "seconds_to_shot",
    "chain_action_index",
]


def build_action_table(
    events: pd.DataFrame,
    config: EventValueConfig | None = None,
) -> pd.DataFrame:
    """Convert normalized events into auditable Pass/Carry/Shot actions.

    Possession outcomes are assigned only from later events with the same
    match, possession ID, and acting team. Missing coordinates exclude an
    event from spatial valuation but do not alter the original event table.
    """
    config = config or EventValueConfig()
    config.validate()
    if events.empty:
        return pd.DataFrame(columns=ACTION_COLUMNS)
    frame = _with_columns(events.copy())
    frame = frame.sort_values(
        ["match_id", "period", "index"], kind="stable", na_position="last"
    )
    frame = frame.loc[
        frame["event_type"].isin(["Pass", "Carry", "Shot"])
        & frame["location_x"].notna()
        & frame["location_y"].notna()
    ].copy()
    if frame.empty:
        return pd.DataFrame(columns=ACTION_COLUMNS)

    rows: list[dict[str, Any]] = []
    for _, event in frame.iterrows():
        action_type = str(event["event_type"])
        start_x = _float_or_none(event.get("location_x"))
        start_y = _float_or_none(event.get("location_y"))
        end_x = _float_or_none(event.get("end_location_x"))
        end_y = _float_or_none(event.get("end_location_y"))
        if action_type in {"Pass", "Carry"} and (end_x is None or end_y is None):
            continue
        result = _action_result(event, action_type)
        start_zone = zone_index(start_x, start_y, config)
        end_zone = (
            zone_index(end_x, end_y, config)
            if end_x is not None and end_y is not None
            else None
        )
        rows.append({
            "action_id": str(event.get("event_id") or f"action-{event.get('index')}"),
            "event_id": event.get("event_id"),
            "match_id": _scalar(event.get("match_id")),
            "index": _scalar(event.get("index")),
            "period": _scalar(event.get("period")),
            "timestamp": event.get("timestamp"),
            "elapsed_seconds": _float_or_none(event.get("elapsed_seconds")),
            "possession_id": _scalar(event.get("possession_id")),
            "possession_team": event.get("possession_team") or event.get("team"),
            "team": event.get("team"),
            "player": event.get("player"),
            "player_id": _scalar(event.get("player_id")),
            "action_type": action_type,
            "result": result,
            "start_x": start_x,
            "start_y": start_y,
            "end_x": end_x,
            "end_y": end_y,
            "start_zone": start_zone,
            "end_zone": end_zone,
            "progression": round((end_x - start_x), 3) if end_x is not None else None,
            "under_pressure": bool(event.get("under_pressure", False)),
            "final_third_entry": bool(
                end_x is not None and start_x < config.final_third_x <= end_x
            ),
            "box_entry": bool(
                end_x is not None
                and end_y is not None
                and start_x < config.box_x <= end_x
                and config.box_y_min <= end_y <= config.box_y_max
            ),
            "shot_outcome": event.get("shot_outcome"),
            "shot_xg": _float_or_none(event.get("shot_xg")),
        })
    actions = pd.DataFrame(rows)
    if actions.empty:
        return pd.DataFrame(columns=ACTION_COLUMNS)
    actions = _attach_possession_outcomes(actions)
    return actions.reindex(columns=ACTION_COLUMNS)


def zone_index(
    x: float | None,
    y: float | None,
    config: EventValueConfig,
) -> int | None:
    """Map a 120x80 location to a deterministic row-major grid zone."""
    if x is None or y is None or not np.isfinite(x) or not np.isfinite(y):
        return None
    x_bin = min(config.grid_x - 1, max(0, int(float(x) / 120.0 * config.grid_x)))
    y_bin = min(config.grid_y - 1, max(0, int(float(y) / 80.0 * config.grid_y)))
    return y_bin * config.grid_x + x_bin


def zone_center(zone: int, config: EventValueConfig) -> tuple[float, float]:
    """Return the 120x80 center coordinate of one row-major zone."""
    x_bin = int(zone) % config.grid_x
    y_bin = int(zone) // config.grid_x
    return (
        (x_bin + 0.5) * 120.0 / config.grid_x,
        (y_bin + 0.5) * 80.0 / config.grid_y,
    )


def _attach_possession_outcomes(actions: pd.DataFrame) -> pd.DataFrame:
    """Attach later shot/goal outcomes without crossing possession or team."""
    actions = actions.copy()
    actions["possession_ends_in_shot"] = False
    actions["possession_ends_in_goal"] = False
    actions["seconds_to_shot"] = np.nan
    actions["chain_action_index"] = 0
    keys = ["match_id", "period", "possession_id", "team"]
    for _, indices in actions.groupby(keys, dropna=False, sort=False).groups.items():
        ordered = actions.loc[list(indices)].sort_values("index", kind="stable")
        shots = ordered.loc[ordered["action_type"].eq("Shot")]
        has_shot = not shots.empty
        has_goal = bool(shots["shot_outcome"].eq("Goal").any())
        first_shot_time = (
            _float_or_none(shots.iloc[0]["elapsed_seconds"]) if has_shot else None
        )
        actions.loc[ordered.index, "possession_ends_in_shot"] = has_shot
        actions.loc[ordered.index, "possession_ends_in_goal"] = has_goal
        actions.loc[ordered.index, "chain_action_index"] = range(len(ordered))
        if first_shot_time is not None:
            elapsed = pd.to_numeric(ordered["elapsed_seconds"], errors="coerce")
            actions.loc[ordered.index, "seconds_to_shot"] = (
                first_shot_time - elapsed
            ).where(elapsed <= first_shot_time)
    return actions


def _action_result(event: pd.Series, action_type: str) -> str:
    """Return a stable result label using provider outcome conventions."""
    if action_type == "Pass":
        outcome = event.get("pass_outcome")
        return "success" if _missing(outcome) else "failure"
    if action_type == "Carry":
        return "success"
    outcome = event.get("shot_outcome")
    return "goal" if outcome == "Goal" else "shot"


def _with_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Add absent normalized columns as nulls for provider compatibility."""
    required = {
        "event_id", "match_id", "index", "period", "timestamp",
        "elapsed_seconds", "possession_id", "possession_team", "team",
        "player", "player_id", "event_type", "location_x", "location_y",
        "end_location_x", "end_location_y", "pass_outcome", "shot_outcome",
        "shot_xg", "under_pressure",
    }
    for column in required:
        if column not in frame:
            frame[column] = None
    return frame


def _float_or_none(value: Any) -> float | None:
    """Return a finite float or None."""
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if np.isfinite(parsed) else None


def _scalar(value: Any) -> Any:
    """Convert numpy scalar values to JSON-friendly Python values."""
    return value.item() if isinstance(value, np.generic) else value


def _missing(value: Any) -> bool:
    """Return whether a provider outcome is absent and therefore successful."""
    return value is None or (isinstance(value, float) and np.isnan(value)) or str(value).strip() == ""
