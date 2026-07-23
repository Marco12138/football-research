"""Basic statistical metrics for the football data MVP."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def calculate_team_pass_success(clean_events: pd.DataFrame) -> pd.DataFrame:
    """Calculate attempted, completed, and success rate by team."""
    passes = _pass_events(clean_events)
    return _pass_success_table(passes, ["team"])


def calculate_player_pass_success(clean_events: pd.DataFrame) -> pd.DataFrame:
    """Calculate attempted, completed, and success rate by player."""
    passes = _pass_events(clean_events)
    return _pass_success_table(passes, ["team", "player", "player_id"])


def calculate_player_touch_summary(clean_events: pd.DataFrame) -> pd.DataFrame:
    """Count core event touches by player."""
    touch_events = clean_events[clean_events["event_type"].astype(str).str.lower().isin({"pass", "shot", "carry", "ball receipt*", "dribble"})].copy()
    if touch_events.empty:
        return pd.DataFrame(columns=["team", "player", "player_id", "touches"])
    return (
        touch_events.groupby(["team", "player", "player_id"], dropna=False)
        .size()
        .reset_index(name="touches")
        .sort_values(["touches", "team", "player"], ascending=[False, True, True])
        .reset_index(drop=True)
    )


def save_basic_metric_tables(clean_events: pd.DataFrame, output_dir: str | Path) -> dict[str, Path]:
    """Save the MVP metric tables and return their paths."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    paths = {
        "team_pass_success": output / "team_pass_success.csv",
        "player_pass_success": output / "player_pass_success.csv",
        "player_touch_summary": output / "player_touch_summary.csv",
    }
    calculate_team_pass_success(clean_events).to_csv(paths["team_pass_success"], index=False)
    calculate_player_pass_success(clean_events).to_csv(paths["player_pass_success"], index=False)
    calculate_player_touch_summary(clean_events).to_csv(paths["player_touch_summary"], index=False)
    return paths


def _pass_events(clean_events: pd.DataFrame) -> pd.DataFrame:
    """Return pass events from a cleaned event frame."""
    return clean_events[clean_events["event_type"].astype(str).str.lower().eq("pass")].copy()


def _pass_success_table(passes: pd.DataFrame, group_columns: list[str]) -> pd.DataFrame:
    """Build a grouped pass-success table."""
    columns = group_columns + ["attempted", "completed", "success_rate"]
    if passes.empty:
        return pd.DataFrame(columns=columns)

    grouped = (
        passes.assign(completed=_is_completed_pass(passes["pass_outcome"]).astype(int))
        .groupby(group_columns, dropna=False)
        .agg(attempted=("event_type", "size"), completed=("completed", "sum"))
        .reset_index()
    )
    grouped["success_rate"] = (grouped["completed"] / grouped["attempted"]).round(4)
    return grouped.sort_values(["success_rate", "attempted"], ascending=[False, False]).reset_index(drop=True)


def _is_completed_pass(pass_outcome: pd.Series) -> pd.Series:
    """StatsBomb records completed passes with an empty pass_outcome."""
    outcome = pass_outcome.fillna("").astype(str).str.strip()
    return outcome.eq("") | outcome.str.lower().isin({"nan", "none", "null"})
