"""Interpretable match, player, and pass-network metrics."""

from __future__ import annotations

from typing import Any

import pandas as pd

from ..domain import MatchInfo


TOUCH_PROXY_TYPES = {
    "Ball Receipt*",
    "Carry",
    "Dribble",
    "Pass",
    "Shot",
}


def calculate_basic_metrics(
    events: pd.DataFrame,
    match: MatchInfo,
) -> dict[str, Any]:
    """Calculate event-based metrics and chart-ready supporting data."""
    passes = events.loc[events["event_type"].eq("Pass")].copy()
    shots = events.loc[events["event_type"].eq("Shot")].copy()
    touches = events.loc[
        events["event_type"].isin(TOUCH_PROXY_TYPES)
        & events["player"].notna()
        & events["location_x"].notna()
        & events["location_y"].notna()
    ].copy()
    completed = passes.loc[_completed_pass_mask(passes)]

    team_rows = []
    for team in (match.home_team, match.away_team):
        team_passes = passes.loc[passes["team"].eq(team)]
        team_completed = completed.loc[completed["team"].eq(team)]
        team_shots = shots.loc[shots["team"].eq(team)]
        team_touches = touches.loc[touches["team"].eq(team)]
        team_rows.append(
            {
                "team": team,
                "passes": int(len(team_passes)),
                "completed_passes": int(len(team_completed)),
                "pass_completion_rate": _safe_rate(
                    len(team_completed), len(team_passes)
                ),
                "shots": int(len(team_shots)),
                "goals": int(team_shots["shot_outcome"].eq("Goal").sum()),
                "touch_proxy_events": int(len(team_touches)),
            }
        )

    player_touch_rows = (
        touches.groupby(["team", "player", "player_id"], dropna=False)
        .size()
        .reset_index(name="touch_proxy_events")
        .sort_values("touch_proxy_events", ascending=False)
        .head(30)
        .to_dict(orient="records")
    )

    attack_zones = _attack_zone_distribution(events)
    pass_network = _pass_network(completed, touches, match.home_team)
    return {
        "event_count": int(len(events)),
        "pass_count": int(len(passes)),
        "completed_pass_count": int(len(completed)),
        "shot_count": int(len(shots)),
        "touch_proxy_count": int(len(touches)),
        "teams": team_rows,
        "top_player_touches": player_touch_rows,
        "attack_zones": attack_zones,
        "pass_network": pass_network,
        "definitions": {
            "completed_pass": "StatsBomb pass outcome is empty.",
            "touch_proxy": (
                "Count of Ball Receipt*, Carry, Dribble, Pass, and Shot events; "
                "not an official optical-tracking touch count."
            ),
            "attack_zone": "Event x-coordinate split into 0-40, 40-80, and 80-120.",
            "pass_network": "Completed passer-recipient links; edges require at least two passes.",
        },
    }


def _completed_pass_mask(passes: pd.DataFrame) -> pd.Series:
    """Return completed passes under StatsBomb outcome semantics."""
    outcome = passes["pass_outcome"]
    return outcome.isna() | outcome.astype(str).str.strip().str.lower().isin(
        {"", "nan", "none", "null"}
    )


def _attack_zone_distribution(events: pd.DataFrame) -> list[dict[str, Any]]:
    """Count located attacking events by pitch third and team."""
    located = events.loc[events["location_x"].notna()].copy()
    located["zone"] = pd.cut(
        located["location_x"],
        bins=[-0.001, 40, 80, 120.001],
        labels=["defensive_third", "middle_third", "attacking_third"],
        include_lowest=True,
    )
    return (
        located.groupby(["team", "zone"], observed=False)
        .size()
        .reset_index(name="events")
        .to_dict(orient="records")
    )


def _pass_network(
    completed_passes: pd.DataFrame,
    touches: pd.DataFrame,
    team: str,
) -> dict[str, Any]:
    """Build one team's chart-ready completed-pass network."""
    team_passes = completed_passes.loc[
        completed_passes["team"].eq(team)
        & completed_passes["player"].notna()
        & completed_passes["pass_recipient"].notna()
    ].copy()
    team_touches = touches.loc[touches["team"].eq(team)].copy()
    positions = (
        team_touches.groupby("player", dropna=False)
        .agg(
            x=("location_x", "mean"),
            y=("location_y", "mean"),
            touches=("event_id", "size"),
        )
        .reset_index()
    )
    nodes = positions.to_dict(orient="records")
    edges = (
        team_passes.groupby(["player", "pass_recipient"], dropna=False)
        .size()
        .reset_index(name="passes")
    )
    edges = edges.loc[edges["passes"].ge(2)]
    edge_rows = [
        {
            "source": row["player"],
            "target": row["pass_recipient"],
            "passes": int(row["passes"]),
        }
        for _, row in edges.iterrows()
    ]
    return {"team": team, "nodes": nodes, "edges": edge_rows}


def _safe_rate(numerator: int, denominator: int) -> float | None:
    """Return a rounded rate or None for an empty denominator."""
    return round(numerator / denominator, 4) if denominator else None
