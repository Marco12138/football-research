"""Metric calculations for cross threat analysis."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import AnalysisConfig


SHOT_ON_TARGET_OUTCOMES = {"goal", "saved", "saved to post"}
GOAL_OUTCOMES = {"goal"}


def enrich_cross_outcomes(events: pd.DataFrame, crosses: pd.DataFrame, config: AnalysisConfig) -> pd.DataFrame:
    """Add post-cross shot, goal, xT-ready, and possession-retention outcomes."""
    enriched = crosses.copy()
    outcome_rows = []
    events_sorted = events.sort_values(["match_id", "period", "elapsed_seconds"]).reset_index(drop=True)

    for _, cross in enriched.iterrows():
        window = _events_after_cross(events_sorted, cross, config.shot_window_seconds)
        same_possession = window[
            (window["team"] == cross["team"])
            & (window["possession_id"].astype(str) == str(cross["possession_id"]))
        ]
        shots = same_possession[same_possession["event_type"].str.lower().eq("shot")]
        shots_on_target = shots[shots["shot_outcome"].str.lower().isin(SHOT_ON_TARGET_OUTCOMES)]
        goals = shots[shots["shot_outcome"].str.lower().isin(GOAL_OUTCOMES)]

        possession_window = _events_after_cross(events_sorted, cross, config.retained_possession_window_seconds)
        next_event = possession_window.head(1)
        retained = False
        if not next_event.empty:
            retained = (
                str(next_event.iloc[0]["team"]) == str(cross["team"])
                and str(next_event.iloc[0]["possession_id"]) == str(cross["possession_id"])
            )

        outcome_rows.append(
            {
                "shots_after_cross": int(len(shots)),
                "created_shot": int(len(shots) > 0),
                "shots_on_target_after_cross": int(len(shots_on_target)),
                "created_shot_on_target": int(len(shots_on_target) > 0),
                "goals_after_cross": int(len(goals)),
                "created_goal": int(len(goals) > 0),
                "retained_possession": int(retained),
            }
        )

    outcomes = pd.DataFrame(outcome_rows)
    if outcomes.empty:
        outcomes = pd.DataFrame(
            columns=[
                "shots_after_cross",
                "created_shot",
                "shots_on_target_after_cross",
                "created_shot_on_target",
                "goals_after_cross",
                "created_goal",
                "retained_possession",
            ]
        )
    return pd.concat([enriched.reset_index(drop=True), outcomes.reset_index(drop=True)], axis=1)


def calculate_cross_metrics(crosses: pd.DataFrame) -> pd.DataFrame:
    """Aggregate cross outcome metrics by team, time period, and cross type."""
    if crosses.empty:
        return _empty_metrics_frame()

    grouped = (
        crosses.groupby(["team", "time_period", "cross_type"], dropna=False)
        .agg(
            crosses_attempted=("is_cross", "size"),
            crosses_completed=("is_completed", "sum"),
            shots_after_cross=("shots_after_cross", "sum"),
            shots_on_target_after_cross=("shots_on_target_after_cross", "sum"),
            goals_after_cross=("goals_after_cross", "sum"),
            box_entries=("is_box_entry", "sum"),
            retained_possessions=("retained_possession", "sum"),
            average_xT_added_by_cross=("xT_added", "mean"),
        )
        .reset_index()
    )
    grouped["cross_completion_rate"] = _safe_rate(grouped["crosses_completed"], grouped["crosses_attempted"])
    grouped["shot_creation_rate"] = _safe_rate(grouped["shots_after_cross"], grouped["crosses_attempted"])
    grouped["shot_on_target_rate"] = _safe_rate(grouped["shots_on_target_after_cross"], grouped["crosses_attempted"])
    grouped["goal_conversion_rate"] = _safe_rate(grouped["goals_after_cross"], grouped["crosses_attempted"])
    grouped["box_entry_rate"] = _safe_rate(grouped["box_entries"], grouped["crosses_attempted"])
    grouped["retained_possession_rate"] = _safe_rate(grouped["retained_possessions"], grouped["crosses_attempted"])
    return grouped[
        [
            "team",
            "time_period",
            "cross_type",
            "crosses_attempted",
            "crosses_completed",
            "cross_completion_rate",
            "shots_after_cross",
            "shot_creation_rate",
            "shots_on_target_after_cross",
            "shot_on_target_rate",
            "goals_after_cross",
            "goal_conversion_rate",
            "box_entry_rate",
            "retained_possession_rate",
            "average_xT_added_by_cross",
        ]
    ]


def calculate_team_xt_rankings(crosses: pd.DataFrame) -> pd.DataFrame:
    """Aggregate average xT added by crosses for team ranking."""
    if crosses.empty or "xT_added" not in crosses.columns:
        return pd.DataFrame(columns=["team", "crosses_attempted", "average_xT_added_by_cross"])
    return (
        crosses.groupby("team", dropna=False)
        .agg(crosses_attempted=("is_cross", "size"), average_xT_added_by_cross=("xT_added", "mean"))
        .reset_index()
        .sort_values("average_xT_added_by_cross", ascending=False)
    )


def _events_after_cross(events: pd.DataFrame, cross: pd.Series, window_seconds: int) -> pd.DataFrame:
    """Return events after a cross within the same match and period time window."""
    mask = (
        (events["match_id"].astype(str) == str(cross["match_id"]))
        & (events["period"] == cross["period"])
        & (events["elapsed_seconds"] > cross["elapsed_seconds"])
        & (events["elapsed_seconds"] <= cross["elapsed_seconds"] + window_seconds)
    )
    return events[mask]


def _safe_rate(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """Divide two series while returning zero where the denominator is zero."""
    return np.where(denominator > 0, numerator / denominator, 0.0)


def _empty_metrics_frame() -> pd.DataFrame:
    """Return an empty metrics dataframe with stable output columns."""
    return pd.DataFrame(
        columns=[
            "team",
            "time_period",
            "cross_type",
            "crosses_attempted",
            "crosses_completed",
            "cross_completion_rate",
            "shots_after_cross",
            "shot_creation_rate",
            "shots_on_target_after_cross",
            "shot_on_target_rate",
            "goals_after_cross",
            "goal_conversion_rate",
            "box_entry_rate",
            "retained_possession_rate",
            "average_xT_added_by_cross",
        ]
    )

