"""Deterministic key-moment research-card scoring tests."""

from __future__ import annotations

import math

import pandas as pd

from football_analytics.domain import MatchInfo
from football_analytics.metrics import calculate_basic_metrics


def test_goal_scores_above_shot_and_total_equals_breakdown() -> None:
    """Keep the score transparent and rank a goal above an ordinary shot."""
    metrics = calculate_basic_metrics(
        _events(
            [
                _event(
                    "shot",
                    1,
                    10,
                    "Away",
                    "Shooter",
                    "Shot",
                    shot_outcome="Saved",
                    shot_xg=0.25,
                ),
                _event(
                    "goal",
                    2,
                    20,
                    "Home",
                    "Scorer",
                    "Shot",
                    shot_outcome="Goal",
                    shot_xg=0.12,
                ),
            ]
        ),
        MatchInfo(None, "Home", "Away"),
    )
    cards = {row["event_id"]: row for row in metrics["key_moment_research_cards"]}

    assert cards["goal"]["importance_score"] > cards["shot"]["importance_score"]
    assert cards["goal"]["importance_score"] == round(
        sum(cards["goal"]["score_breakdown"].values()),
        2,
    )
    assert metrics["brief_key_moments"] == metrics[
        "key_moment_research_cards"
    ][:3]
    assert metrics["key_moment_count"] == len(metrics["key_moments"])
    assert metrics["key_moment_research_card_count"] == len(
        metrics["key_moment_research_cards"]
    )
    assert metrics["brief_key_moment_count"] == 2
    assert metrics["goal_key_moment_count"] == 1


def test_turnover_shot_and_possession_chain_receive_components() -> None:
    """Score an opposition shot after a turnover and a pass in a shot chain."""
    frame = _events(
        [
            _event(
                "turnover",
                1,
                10,
                "Home",
                "Home A",
                "Miscontrol",
                possession_id=1,
            ),
            _event(
                "counter-shot",
                2,
                20,
                "Away",
                "Away A",
                "Shot",
                shot_outcome="Saved",
                shot_xg=0.30,
                possession_id=2,
            ),
            _event(
                "progressive",
                3,
                30,
                "Home",
                "Home B",
                "Pass",
                location_x=60,
                location_y=40,
                end_location_x=85,
                end_location_y=40,
                possession_id=3,
            ),
            _event(
                "chain-shot",
                4,
                34,
                "Home",
                "Home C",
                "Shot",
                shot_outcome="Off T",
                shot_xg=0.10,
                possession_id=3,
            ),
        ]
    )
    metrics = calculate_basic_metrics(
        frame,
        MatchInfo(None, "Home", "Away"),
    )
    cards = {row["event_id"]: row for row in metrics["key_moment_research_cards"]}

    assert "turnover_leading_to_shot" in cards["counter-shot"]["score_breakdown"]
    assert "turnover_shot" in cards["counter-shot"]["categories"]
    assert "progressive_pass" in cards["progressive"]["score_breakdown"]
    assert "final_third_entry" in cards["progressive"]["score_breakdown"]
    assert "possession_ends_in_shot" in cards["progressive"]["score_breakdown"]


def test_missing_xg_and_interaction_frames_are_explicit_and_stable() -> None:
    """Skip unavailable evidence without crashing or changing rank order."""
    frame = _events(
        [
            _event(
                "shot-a",
                1,
                10,
                "Home",
                "A",
                "Shot",
                shot_outcome="Saved",
            ),
            _event(
                "shot-b",
                2,
                20,
                "Away",
                "B",
                "Shot",
                shot_outcome="Saved",
            ),
        ]
    )
    first = calculate_basic_metrics(
        frame,
        MatchInfo(None, "Home", "Away"),
    )
    second = calculate_basic_metrics(
        frame,
        MatchInfo(None, "Home", "Away"),
    )

    first_cards = first["key_moment_research_cards"]
    assert [row["event_id"] for row in first_cards] == [
        row["event_id"] for row in second["key_moment_research_cards"]
    ]
    assert [row["event_id"] for row in first_cards] == ["shot-a", "shot-b"]
    assert "shot_xg" not in first_cards[0]["score_breakdown"]
    assert any("xG 未计分" in note for note in first_cards[0]["data_notes"])
    assert any(
        "场面控制力变化未计分" in note
        for note in first_cards[0]["data_notes"]
    )


def test_observed_interaction_change_adds_a_capped_score_component() -> None:
    """Use an observed field delta without letting it dominate the score."""
    metrics = calculate_basic_metrics(
        _events(
            [
                _event(
                    "shot-a",
                    1,
                    10,
                    "Home",
                    "A",
                    "Shot",
                    shot_outcome="Saved",
                    shot_xg=0.20,
                )
            ]
        ),
        MatchInfo(None, "Home", "Away"),
        interaction_changes={"shot-a": 0.50},
    )
    card = metrics["key_moment_research_cards"][0]

    assert card["score_breakdown"]["interaction_field_change"] == 10.0
    assert "interaction_field_change" in card["reason_codes"]
    assert card["importance_score"] == round(
        sum(card["score_breakdown"].values()),
        2,
    )


def test_own_goal_for_is_counted_once_as_a_goal_key_moment() -> None:
    """Treat provider Own Goal For as the scoring event without duplication."""
    metrics = calculate_basic_metrics(
        _events(
            [
                _event(
                    "own-against",
                    1,
                    20,
                    "Away",
                    "Defender",
                    "Own Goal Against",
                ),
                _event(
                    "own-for",
                    2,
                    20,
                    "Home",
                    None,
                    "Own Goal For",
                ),
            ]
        ),
        MatchInfo(None, "Home", "Away"),
    )

    teams = {row["team"]: row for row in metrics["teams"]}
    assert teams["Home"]["goals"] == 1
    assert teams["Away"]["goals"] == 0
    assert metrics["goal_key_moment_count"] == 1
    assert metrics["key_moment_research_cards"][0]["event_id"] == "own-for"
    assert metrics["key_moments"][0]["category"] == "goal"
    assert metrics["key_moments"][0]["player"] is None


def _events(rows: list[dict]) -> pd.DataFrame:
    """Return a compact event frame with the columns used by the metrics."""
    return pd.DataFrame(rows)


def _event(
    event_id: str,
    index: int,
    elapsed_seconds: float,
    team: str,
    player: str,
    event_type: str,
    **overrides,
) -> dict:
    """Build one complete synthetic event row."""
    minute = int(elapsed_seconds // 60)
    second = int(elapsed_seconds % 60)
    row = {
        "event_id": event_id,
        "index": index,
        "period": 1,
        "minute": minute,
        "second": second,
        "elapsed_seconds": elapsed_seconds,
        "timestamp": f"00:{minute:02d}:{second:02d}.000",
        "team": team,
        "player": player,
        "player_id": index,
        "event_type": event_type,
        "location_x": 50.0,
        "location_y": 40.0,
        "end_location_x": math.nan,
        "end_location_y": math.nan,
        "pass_recipient": None,
        "pass_outcome": None,
        "pass_type": None,
        "dribble_outcome": None,
        "shot_outcome": None,
        "shot_xg": math.nan,
        "possession_id": None,
    }
    row.update(overrides)
    return row
