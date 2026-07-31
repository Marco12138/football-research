"""Coach-facing event metric tests."""

from __future__ import annotations

import pandas as pd

from football_analytics.domain import MatchInfo
from football_analytics.metrics.basic import calculate_basic_metrics


def _frame(rows: list[dict]) -> pd.DataFrame:
    """Build a stable event frame with every metric column used by the module."""
    defaults = {
        "event_id": None,
        "index": 0,
        "period": 1,
        "minute": 0,
        "second": 0,
        "elapsed_seconds": 0.0,
        "team": None,
        "player": None,
        "player_id": None,
        "event_type": None,
        "location_x": None,
        "location_y": None,
        "end_location_x": None,
        "end_location_y": None,
        "pass_recipient": None,
        "pass_outcome": None,
        "pass_type": None,
        "dribble_outcome": None,
        "shot_outcome": None,
        "shot_xg": None,
    }
    return pd.DataFrame([{**defaults, **row} for row in rows])


def test_coach_metrics_use_source_xg_and_interpretable_progression() -> None:
    """Aggregate source xG and completed progressive/final-third passes."""
    events = _frame(
        [
            {
                "event_id": "p1",
                "index": 1,
                "team": "Home",
                "player": "A",
                "event_type": "Pass",
                "location_x": 50,
                "location_y": 40,
                "end_location_x": 85,
                "end_location_y": 40,
                "pass_recipient": "B",
            },
            {
                "event_id": "p2",
                "index": 2,
                "team": "Home",
                "player": "A",
                "event_type": "Pass",
                "location_x": 70,
                "location_y": 40,
                "end_location_x": 90,
                "end_location_y": 40,
                "pass_recipient": "B",
                "pass_outcome": "Incomplete",
            },
            {
                "event_id": "s1",
                "index": 3,
                "elapsed_seconds": 30,
                "team": "Home",
                "player": "B",
                "event_type": "Shot",
                "location_x": 105,
                "location_y": 40,
                "shot_outcome": "Saved",
                "shot_xg": 0.31,
            },
            {
                "event_id": "s2",
                "index": 4,
                "elapsed_seconds": 40,
                "team": "Away",
                "player": "C",
                "event_type": "Shot",
                "location_x": 102,
                "location_y": 40,
                "shot_outcome": "Off T",
                "shot_xg": 0.12,
            },
        ]
    )
    metrics = calculate_basic_metrics(
        events,
        MatchInfo(None, "Home", "Away"),
    )
    home = metrics["teams"][0]
    away = metrics["teams"][1]

    assert home["xg"] == 0.31
    assert away["xg"] == 0.12
    assert home["progressive_passes"] == 1
    assert home["final_third_entries"] == 1
    assert metrics["xg_total"] == 0.43


def test_turnover_shot_is_attributed_once_to_nearest_turnover() -> None:
    """Use the nearest opposition turnover within the 15-second window."""
    events = _frame(
        [
            {
                "event_id": "t1",
                "index": 1,
                "elapsed_seconds": 90,
                "team": "Home",
                "player": "A",
                "event_type": "Miscontrol",
            },
            {
                "event_id": "t2",
                "index": 2,
                "elapsed_seconds": 96,
                "team": "Home",
                "player": "B",
                "event_type": "Pass",
                "pass_outcome": "Incomplete",
            },
            {
                "event_id": "s1",
                "index": 3,
                "elapsed_seconds": 103,
                "minute": 1,
                "second": 43,
                "team": "Away",
                "player": "C",
                "event_type": "Shot",
                "shot_outcome": "Saved",
                "shot_xg": 0.2,
            },
        ]
    )
    metrics = calculate_basic_metrics(
        events,
        MatchInfo(None, "Home", "Away"),
    )

    assert metrics["teams"][0]["turnovers_leading_to_shot"] == 1
    assert metrics["turnovers_leading_to_shots"][0]["turnover_event_id"] == "t2"
    turnover_moments = [
        item
        for item in metrics["key_moments"]
        if item["category"] == "turnover_shot"
    ]
    assert turnover_moments[0]["elapsed_seconds"] == 103.0


def test_missing_xg_is_unavailable_and_player_profile_is_event_backed() -> None:
    """Do not invent xG and expose player heatmap/direction/key-event data."""
    events = _frame(
        [
            {
                "event_id": "p1",
                "index": 1,
                "team": "Home",
                "player": "A",
                "player_id": 10,
                "event_type": "Pass",
                "location_x": 30,
                "location_y": 20,
                "end_location_x": 40,
                "end_location_y": 22,
                "pass_recipient": "B",
            },
            {
                "event_id": "d1",
                "index": 2,
                "team": "Home",
                "player": "A",
                "player_id": 10,
                "event_type": "Dribbled Past",
                "location_x": 42,
                "location_y": 24,
            },
            {
                "event_id": "s1",
                "index": 3,
                "team": "Home",
                "player": "A",
                "player_id": 10,
                "event_type": "Shot",
                "location_x": 105,
                "location_y": 40,
                "shot_outcome": "Saved",
            },
        ]
    )
    metrics = calculate_basic_metrics(
        events,
        MatchInfo(None, "Home", "Away"),
    )
    profile = next(
        row for row in metrics["player_profiles"] if row["player_name"] == "A"
    )

    assert metrics["teams"][0]["xg"] is None
    assert profile["touch_points"]
    assert profile["pass_directions"][0]["attempted"] == 1
    assert any(item["label"] == "被过" for item in profile["key_events"])
