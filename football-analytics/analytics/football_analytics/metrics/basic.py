"""Interpretable match, player, and pass-network metrics."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from ..config import KeyMomentScoreConfig
from ..domain import MatchInfo
from .key_moments import (
    attach_scores_to_index,
    build_key_moment_research_cards,
)


TOUCH_PROXY_TYPES = {
    "Ball Receipt*",
    "Carry",
    "Dribble",
    "Pass",
    "Shot",
}

GOAL_X = 120.0
GOAL_Y = 40.0
ATTACKING_THIRD_X = 80.0
PROGRESSIVE_DISTANCE_GAIN = 10.0
TURNOVER_SHOT_WINDOW_SECONDS = 15.0
TURNOVER_EVENT_TYPES = {"Dispossessed", "Miscontrol", "Error"}


def calculate_basic_metrics(
    events: pd.DataFrame,
    match: MatchInfo,
    interaction_changes: dict[str, float] | None = None,
    key_moment_config: KeyMomentScoreConfig | None = None,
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
    progressive = completed.loc[_progressive_pass_mask(completed)]
    final_third_entries = completed.loc[_final_third_entry_mask(completed)]
    turnover_shots = _turnovers_leading_to_shots(events)

    team_rows = []
    for team in (match.home_team, match.away_team):
        team_passes = passes.loc[passes["team"].eq(team)]
        team_completed = completed.loc[completed["team"].eq(team)]
        team_shots = shots.loc[shots["team"].eq(team)]
        team_touches = touches.loc[touches["team"].eq(team)]
        team_progressive = progressive.loc[progressive["team"].eq(team)]
        team_own_goals_for = events.loc[
            events["team"].eq(team)
            & events["event_type"].eq("Own Goal For")
        ]
        team_entries = final_third_entries.loc[
            final_third_entries["team"].eq(team)
        ]
        team_turnover_shots = [
            row for row in turnover_shots if row["turnover_team"] == team
        ]
        team_rows.append(
            {
                "team": team,
                "passes": int(len(team_passes)),
                "completed_passes": int(len(team_completed)),
                "pass_completion_rate": _safe_rate(
                    len(team_completed), len(team_passes)
                ),
                "shots": int(len(team_shots)),
                "goals": int(
                    team_shots["shot_outcome"].eq("Goal").sum()
                    + len(team_own_goals_for)
                ),
                "xg": _team_xg(team_shots),
                "progressive_passes": int(len(team_progressive)),
                "final_third_entries": int(len(team_entries)),
                "turnovers_leading_to_shot": int(len(team_turnover_shots)),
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
    player_profiles = _player_profiles(events, touches, passes)
    progressive_ids = set(progressive["event_id"].dropna().astype(str))
    entry_ids = set(final_third_entries["event_id"].dropna().astype(str))
    research_cards = build_key_moment_research_cards(
        events,
        turnover_shots,
        progressive_ids,
        entry_ids,
        interaction_changes=interaction_changes,
        config=key_moment_config,
    )
    key_moments = attach_scores_to_index(
        _key_moments(events, turnover_shots),
        research_cards,
    )
    half_metrics = _half_metrics(events, match)
    return {
        "event_count": int(len(events)),
        "pass_count": int(len(passes)),
        "completed_pass_count": int(len(completed)),
        "shot_count": int(len(shots)),
        "xg_total": _team_xg(shots),
        "touch_proxy_count": int(len(touches)),
        "teams": team_rows,
        "halves": half_metrics,
        "top_player_touches": player_touch_rows,
        "player_profiles": player_profiles,
        "key_moments": key_moments,
        "key_moment_count": int(len(key_moments)),
        "key_moment_research_cards": research_cards,
        "key_moment_research_card_count": int(len(research_cards)),
        "brief_key_moments": research_cards[:3],
        "brief_key_moment_count": int(min(3, len(research_cards))),
        "goal_key_moment_count": int(
            sum("goal" in row.get("categories", []) for row in research_cards)
        ),
        "key_moment_score_config": (
            key_moment_config or KeyMomentScoreConfig()
        ).to_dict(),
        "turnovers_leading_to_shots": turnover_shots,
        "attack_zones": attack_zones,
        "pass_network": pass_network,
        "definitions": {
            "completed_pass": "StatsBomb pass outcome is empty.",
            "xg": (
                "Sum of provider-supplied shot.statsbomb_xg values. "
                "Unavailable when shots exist but the source has no xG values."
            ),
            "progressive_pass": (
                "Completed pass that reduces straight-line distance to the "
                "opposition goal centre by at least 10 metres, or enters the "
                "attacking third from outside it."
            ),
            "final_third_entry": (
                "Completed pass starting before x=80 and ending at or beyond "
                "x=80 on the normalized 120 x 80 pitch."
            ),
            "turnover_leading_to_shot": (
                "The nearest qualifying turnover by the defending team within "
                "15 seconds before an opposition shot, counted once per shot."
            ),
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


def _progressive_pass_mask(passes: pd.DataFrame) -> pd.Series:
    """Return completed passes that materially advance toward goal."""
    coordinates = passes[
        ["location_x", "location_y", "end_location_x", "end_location_y"]
    ].notna().all(axis=1)
    start_distance = (
        (GOAL_X - passes["location_x"]).pow(2)
        + (GOAL_Y - passes["location_y"]).pow(2)
    ).pow(0.5)
    end_distance = (
        (GOAL_X - passes["end_location_x"]).pow(2)
        + (GOAL_Y - passes["end_location_y"]).pow(2)
    ).pow(0.5)
    distance_gain = start_distance - end_distance
    return coordinates & (
        distance_gain.ge(PROGRESSIVE_DISTANCE_GAIN)
        | _final_third_entry_mask(passes)
    )


def _final_third_entry_mask(passes: pd.DataFrame) -> pd.Series:
    """Return passes crossing into the attacking third."""
    return (
        passes["location_x"].notna()
        & passes["end_location_x"].notna()
        & passes["location_x"].lt(ATTACKING_THIRD_X)
        & passes["end_location_x"].ge(ATTACKING_THIRD_X)
    )


def _team_xg(shots: pd.DataFrame) -> float | None:
    """Sum provider xG without converting missing shot data into zero."""
    if shots.empty:
        return 0.0
    values = pd.to_numeric(shots["shot_xg"], errors="coerce")
    if values.notna().sum() == 0:
        return None
    return round(float(values.sum(skipna=True)), 3)


def _turnover_mask(events: pd.DataFrame) -> pd.Series:
    """Return an interpretable event-based turnover candidate mask."""
    event_type = events["event_type"].fillna("")
    explicit = event_type.isin(TURNOVER_EVENT_TYPES)
    incomplete_pass = event_type.eq("Pass") & ~_completed_pass_mask(events)
    failed_dribble = event_type.eq("Dribble") & events[
        "dribble_outcome"
    ].fillna("").ne("Complete")
    return explicit | incomplete_pass | failed_dribble


def _turnovers_leading_to_shots(
    events: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Attribute each shot to the nearest opposition turnover within 15 seconds."""
    ordered = events.sort_values("index", kind="stable").copy()
    turnovers = ordered.loc[_turnover_mask(ordered)]
    shots = ordered.loc[ordered["event_type"].eq("Shot")]
    rows: list[dict[str, Any]] = []
    for _, shot in shots.iterrows():
        shot_time = _number_or_none(shot.get("elapsed_seconds"))
        if shot_time is None:
            continue
        candidates = turnovers.loc[
            turnovers["period"].eq(shot.get("period"))
            & turnovers["team"].ne(shot.get("team"))
            & turnovers["index"].lt(shot.get("index"))
            & turnovers["elapsed_seconds"].le(shot_time)
            & turnovers["elapsed_seconds"].ge(
                shot_time - TURNOVER_SHOT_WINDOW_SECONDS
            )
        ]
        if candidates.empty:
            continue
        turnover = candidates.sort_values("index", kind="stable").iloc[-1]
        turnover_time = _number_or_none(turnover.get("elapsed_seconds"))
        rows.append(
            {
                "turnover_event_id": turnover.get("event_id"),
                "turnover_team": turnover.get("team"),
                "turnover_player": turnover.get("player"),
                "turnover_event_type": turnover.get("event_type"),
                "turnover_elapsed_seconds": turnover_time,
                "shot_event_id": shot.get("event_id"),
                "shot_team": shot.get("team"),
                "shot_player": shot.get("player"),
                "shot_outcome": shot.get("shot_outcome"),
                "shot_elapsed_seconds": shot_time,
                "seconds_to_shot": round(shot_time - turnover_time, 2)
                if turnover_time is not None
                else None,
            }
        )
    return rows


def _key_moments(
    events: pd.DataFrame,
    turnover_shots: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build a coach-facing index of shots, goals, set pieces, and turnover shots."""
    moments: list[dict[str, Any]] = []
    shot_rows = events.loc[events["event_type"].eq("Shot")]
    for _, event in shot_rows.iterrows():
        is_goal = event.get("shot_outcome") == "Goal"
        moments.append(
            _moment_row(
                event,
                "goal" if is_goal else "shot",
                "进球" if is_goal else "射门",
                event.get("shot_outcome") or "结果未知",
            )
        )

    own_goals_for = events.loc[events["event_type"].eq("Own Goal For")]
    for _, event in own_goals_for.iterrows():
        moments.append(
            _moment_row(
                event,
                "goal",
                "进球",
                "对手乌龙球（数据源 Own Goal For）",
            )
        )

    set_pieces = events.loc[
        events["event_type"].eq("Pass")
        & events["pass_type"].isin(["Corner", "Free Kick"])
    ]
    for _, event in set_pieces.iterrows():
        pass_type = event.get("pass_type")
        moments.append(
            _moment_row(
                event,
                "set_piece",
                "定位球",
                "角球" if pass_type == "Corner" else "任意球",
            )
        )

    by_id = events.set_index("event_id", drop=False)
    for turnover_shot in turnover_shots:
        event_id = turnover_shot["shot_event_id"]
        if event_id not in by_id.index:
            continue
        shot = by_id.loc[event_id]
        player = turnover_shot.get("turnover_player") or "未知球员"
        detail = (
            f"{player}失误后{turnover_shot['seconds_to_shot']:.1f}秒被对手射门"
        )
        moments.append(
            _moment_row(
                shot,
                "turnover_shot",
                "失误导致射门",
                detail,
                suffix=str(turnover_shot.get("turnover_event_id") or ""),
            )
        )
    return sorted(
        moments,
        key=lambda item: (
            item["elapsed_seconds"],
            {"goal": 0, "turnover_shot": 1, "shot": 2, "set_piece": 3}.get(
                item["category"], 9
            ),
        ),
    )


def _moment_row(
    event: pd.Series,
    category: str,
    category_label: str,
    detail: str,
    suffix: str = "",
) -> dict[str, Any]:
    """Serialize one event for the key-moment replay index."""
    minute = int(event.get("minute") or 0)
    second = int(event.get("second") or 0)
    event_id = str(event.get("event_id") or "")
    return {
        "moment_id": f"{category}:{event_id}:{suffix}",
        "event_id": event_id,
        "category": category,
        "category_label": category_label,
        "elapsed_seconds": _number_or_none(event.get("elapsed_seconds")) or 0.0,
        "clock": f"{minute:02d}:{second:02d}",
        "minute": minute,
        "second": second,
        "team": _text_or_none(event.get("team")),
        "player": _text_or_none(event.get("player")),
        "event_type": _text_or_none(event.get("event_type")),
        "detail": detail,
    }


def _half_metrics(
    events: pd.DataFrame,
    match: MatchInfo,
) -> list[dict[str, Any]]:
    """Return compact first- and second-half team comparisons."""
    rows: list[dict[str, Any]] = []
    for period, label in ((1, "上半场"), (2, "下半场")):
        selected = events.loc[events["period"].eq(period)]
        rows.append(
            {
                "period": period,
                "label": label,
                "teams": _team_metric_rows(selected, match),
            }
        )
    return rows


def _team_metric_rows(
    events: pd.DataFrame,
    match: MatchInfo,
) -> list[dict[str, Any]]:
    """Calculate the compact coach metrics used in half comparisons."""
    passes = events.loc[events["event_type"].eq("Pass")]
    completed = passes.loc[_completed_pass_mask(passes)]
    progressive = completed.loc[_progressive_pass_mask(completed)]
    entries = completed.loc[_final_third_entry_mask(completed)]
    shots = events.loc[events["event_type"].eq("Shot")]
    turnovers = _turnovers_leading_to_shots(events)
    output: list[dict[str, Any]] = []
    for team in (match.home_team, match.away_team):
        team_passes = passes.loc[passes["team"].eq(team)]
        team_completed = completed.loc[completed["team"].eq(team)]
        team_shots = shots.loc[shots["team"].eq(team)]
        output.append(
            {
                "team": team,
                "passes": int(len(team_passes)),
                "pass_completion_rate": _safe_rate(
                    len(team_completed), len(team_passes)
                ),
                "shots": int(len(team_shots)),
                "xg": _team_xg(team_shots),
                "progressive_passes": int(
                    progressive["team"].eq(team).sum()
                ),
                "final_third_entries": int(entries["team"].eq(team).sum()),
                "turnovers_leading_to_shot": sum(
                    row["turnover_team"] == team for row in turnovers
                ),
            }
        )
    return output


def _player_profiles(
    events: pd.DataFrame,
    touches: pd.DataFrame,
    passes: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Build event-backed player heatmap, direction, and key-event payloads."""
    players = (
        events.loc[events["player"].notna(), ["team", "player", "player_id"]]
        .drop_duplicates()
        .sort_values(["team", "player"], kind="stable")
    )
    profiles: list[dict[str, Any]] = []
    for _, identity in players.iterrows():
        team = identity["team"]
        player = identity["player"]
        player_touches = touches.loc[
            touches["team"].eq(team) & touches["player"].eq(player)
        ]
        player_passes = passes.loc[
            passes["team"].eq(team) & passes["player"].eq(player)
        ].copy()
        directions = _pass_directions(player_passes)
        player_events = events.loc[
            events["team"].eq(team) & events["player"].eq(player)
        ]
        key_events = _player_key_events(player_events)
        profiles.append(
            {
                "team": team,
                "player_id": _identifier_or_none(identity.get("player_id")),
                "player_name": player,
                "touch_points": [
                    {
                        "x": round(float(row["location_x"]), 2),
                        "y": round(float(row["location_y"]), 2),
                    }
                    for _, row in player_touches.iterrows()
                ],
                "pass_directions": directions,
                "key_events": key_events,
            }
        )
    return profiles


def _pass_directions(passes: pd.DataFrame) -> list[dict[str, Any]]:
    """Count forward, lateral, and backward passes for one player."""
    located = passes.loc[
        passes[["location_x", "end_location_x"]].notna().all(axis=1)
    ].copy()
    located["delta_x"] = located["end_location_x"] - located["location_x"]
    rows: list[dict[str, Any]] = []
    for key, label, mask in (
        ("forward", "向前", located["delta_x"].ge(5.0)),
        (
            "lateral",
            "横向",
            located["delta_x"].gt(-5.0) & located["delta_x"].lt(5.0),
        ),
        ("backward", "向后", located["delta_x"].le(-5.0)),
    ):
        selected = located.loc[mask]
        rows.append(
            {
                "direction": key,
                "label": label,
                "attempted": int(len(selected)),
                "completed": int(_completed_pass_mask(selected).sum()),
            }
        )
    return rows


def _player_key_events(events: pd.DataFrame) -> list[dict[str, Any]]:
    """Return shots, turnovers, and dribbled-past events for one player."""
    rows: list[dict[str, Any]] = []
    for _, event in events.sort_values("index", kind="stable").iterrows():
        event_type = event.get("event_type")
        category = None
        label = None
        detail = None
        if event_type == "Shot":
            category = "shot"
            label = "射门"
            detail = event.get("shot_outcome") or "结果未知"
        elif event_type == "Dribbled Past":
            category = "dribbled_past"
            label = "被过"
            detail = "对手完成突破"
        elif bool(_turnover_mask(pd.DataFrame([event])).iloc[0]):
            category = "turnover"
            label = "失误"
            detail = event_type
        if category is None:
            continue
        minute = int(event.get("minute") or 0)
        second = int(event.get("second") or 0)
        rows.append(
            {
                "event_id": event.get("event_id"),
                "category": category,
                "label": label,
                "team": event.get("team"),
                "player": event.get("player"),
                "event_type": event_type,
                "clock": f"{minute:02d}:{second:02d}",
                "elapsed_seconds": _number_or_none(
                    event.get("elapsed_seconds")
                ),
                "detail": detail,
            }
        )
    return rows


def _identifier_or_none(value: Any) -> int | str | None:
    """Return a stable JSON-safe player identifier."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    numeric = _number_or_none(value)
    if numeric is not None and numeric.is_integer():
        return int(numeric)
    return str(value)


def _number_or_none(value: Any) -> float | None:
    """Convert finite numeric values without leaking pandas NaN to JSON."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _text_or_none(value: Any) -> str | None:
    """Return a non-empty string without leaking pandas missing values."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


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
