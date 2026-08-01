"""Tracking-provider event normalization and clip evidence tests."""

from __future__ import annotations

import pandas as pd

from football_analytics.domain import MatchInfo
from football_analytics.ingestion import standardize_tracking_events
from football_analytics.metrics import calculate_basic_metrics
from football_analytics.tracking import (
    TrackingFrame,
    TrackingPlayer,
    TrackingSequence,
)


def _sequence() -> TrackingSequence:
    """Return two exact SkillCorner-like frames with stable identities."""
    frames = []
    for frame_id, timestamp in ((100, 9.0), (110, 10.0)):
        players = [
            TrackingPlayer(
                player_id="1",
                player_name="Home Player",
                team_id="10",
                team_name="Home FC",
                x=40 + timestamp,
                y=30,
                is_provider_extrapolated=False,
            ),
            TrackingPlayer(
                player_id="2",
                player_name="Away Player",
                team_id="20",
                team_name="Away FC",
                x=80,
                y=45,
                is_provider_extrapolated=True,
            ),
        ]
        frames.append(
            TrackingFrame(
                frame_id=str(frame_id),
                timestamp=timestamp,
                period=1,
                frame_source="skillcorner_broadcast_tracking",
                is_observed=True,
                is_interpolated=False,
                ball=None,
                players=players,
            )
        )
    return TrackingSequence(
        mode="continuous_tracking",
        frames=frames,
        quality={},
    )


def test_skillcorner_clip_events_include_explicit_shot_and_position_source() -> None:
    """Map only synchronized rows and use same-frame tracking as labelled fallback."""
    native = pd.DataFrame(
        [
            {
                "event_id": "pass-1",
                "index": 1,
                "frame_start": 100,
                "period": 1,
                "event_type": "player_possession",
                "end_type": "pass",
                "player_id": 1,
                "player_name": "Home Player",
                "team_id": 10,
                "team_shortname": "Home",
                "attacking_side": "left_to_right",
                "pass_outcome": "successful",
                "player_targeted_x_pass": 5,
                "player_targeted_y_pass": 3,
                "player_targeted_id": 2,
                "player_targeted_name": "Away Player",
                "phase_index": 1,
            },
            {
                "event_id": "shot-1",
                "index": 2,
                "frame_start": 110,
                "period": 1,
                "event_type": "player_possession",
                "end_type": "shot",
                "player_id": 1,
                "player_name": "Home Player",
                "team_id": 10,
                "team_shortname": "Home",
                "attacking_side": "left_to_right",
                "x_start": 40,
                "y_start": 0,
                "x_end": 50,
                "y_end": 0,
                "lead_to_goal": False,
                "phase_index": 1,
            },
            {
                "event_id": "outside-clip",
                "index": 3,
                "frame_start": 999,
                "period": 1,
                "event_type": "player_possession",
                "end_type": "shot",
            },
        ]
    )
    match = MatchInfo(1, "Home FC", "Away FC")

    mapped = standardize_tracking_events(
        "skillcorner", native, _sequence(), match
    )
    metrics = calculate_basic_metrics(mapped.events, match)

    assert mapped.total_provider_event_rows == 3
    assert mapped.selected_provider_event_rows == 2
    assert mapped.tracking_position_fallback_rows == 1
    assert mapped.events["event_type"].tolist() == ["Pass", "Shot"]
    assert mapped.events.iloc[0]["position_source"] == "tracking_frame"
    assert mapped.events.iloc[0]["location_x"] == 49.0
    assert mapped.events.iloc[0]["tracking_location_x"] == 49.0
    assert bool(mapped.events.iloc[0]["provider_player_observed"]) is True
    assert bool(mapped.events.iloc[0]["provider_recipient_observed"]) is False
    assert mapped.events.iloc[0]["end_location_x"] > mapped.events.iloc[0]["location_x"]
    assert mapped.events["provider_frame_id"].tolist() == ["100", "110"]
    assert mapped.events["elapsed_seconds"].tolist() == [9.0, 10.0]
    assert mapped.events["timestamp"].tolist() == ["00:00:09.000", "00:00:10.000"]
    assert "outside-clip" not in mapped.events["event_id"].tolist()
    assert metrics["pass_count"] == 1
    assert metrics["completed_pass_count"] == 1
    assert metrics["shot_count"] == 1
    assert metrics["key_moments"][0]["event_id"] == "shot-1"


def test_skillcorner_shot_requires_provider_end_type() -> None:
    """Do not convert lead-to-shot proxy rows into observed Shot events."""
    native = pd.DataFrame(
        [
            {
                "event_id": "option-1",
                "index": 1,
                "frame_start": 100,
                "period": 1,
                "event_type": "passing_option",
                "lead_to_shot": True,
                "player_id": 1,
                "player_name": "Home Player",
                "team_id": 10,
                "attacking_side": "left_to_right",
            }
        ]
    )

    mapped = standardize_tracking_events(
        "skillcorner",
        native,
        _sequence(),
        MatchInfo(1, "Home FC", "Away FC"),
    )

    assert mapped.events.iloc[0]["event_type"] == "Passing Option"
    assert not mapped.events["event_type"].eq("Shot").any()
