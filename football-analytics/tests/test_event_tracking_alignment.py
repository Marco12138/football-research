"""Tests for causal velocity evidence and event-tracking alignment."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from football_analytics.config import EventTrackingAlignmentConfig
from football_analytics.defensive_forces import (
    GameArrays,
    derive_causal_velocities,
)
from football_analytics.event_tracking_alignment import (
    audit_metrica_event_alignment,
)


def test_causal_velocity_does_not_read_future_positions() -> None:
    """Changing future coordinates must not alter an earlier fitted velocity."""
    time = np.arange(8, dtype=float) * 0.1
    period = np.ones(8, dtype=int)
    xy = np.zeros((8, 1, 2), dtype=float)
    xy[:, 0, 0] = time * 2.0
    changed = xy.copy()
    changed[5:, 0, 0] = 100.0
    first = derive_causal_velocities(
        xy, time, period, history_seconds=0.4, max_speed=12.0
    )
    second = derive_causal_velocities(
        changed, time, period, history_seconds=0.4, max_speed=12.0
    )
    np.testing.assert_allclose(first[4], second[4], atol=1e-9)
    np.testing.assert_allclose(first[4, 0], [2.0, 0.0], atol=1e-9)


def test_causal_velocity_clips_vector_magnitude() -> None:
    """The physical cap applies to vector speed rather than each component."""
    time = np.arange(5, dtype=float) * 0.1
    period = np.ones(5, dtype=int)
    xy = np.zeros((5, 1, 2), dtype=float)
    xy[:, 0, 0] = time * 30.0
    xy[:, 0, 1] = time * 40.0
    velocity = derive_causal_velocities(
        xy, time, period, history_seconds=0.4, max_speed=10.0
    )
    assert np.linalg.norm(velocity[-1, 0]) == pytest.approx(10.0)


def test_metrica_alignment_preserves_documented_frame() -> None:
    """A nearby audit candidate must not overwrite provider event timing."""
    game = _synthetic_game()
    events = pd.DataFrame([
        {
            "Team": "Home",
            "Type": "PASS",
            "Subtype": None,
            "Period": 1,
            "Start Frame": 3,
            "Start Time [s]": 0.3,
            "End Frame": 4,
            "End Time [s]": 0.4,
            "From": "Player1",
            "To": "Player2",
        }
    ])
    audit = audit_metrica_event_alignment(game, events)
    row = audit.rows[0]
    assert row["documented_frame"] == 3
    assert row["refined_frame"] in {2, 3, 4}
    assert row["is_matched"] is True
    assert row["alignment_status"] == "verified"
    assert audit.summary["quality_gate_passed"] is True


def test_alignment_marks_unknown_actor_unavailable() -> None:
    """Missing identity evidence must remain unavailable rather than guessed."""
    events = pd.DataFrame([
        {
            "Team": "Home",
            "Type": "SHOT",
            "Period": 1,
            "Start Frame": 3,
            "Start Time [s]": 0.3,
            "End Frame": 3,
            "End Time [s]": 0.3,
            "From": "Player99",
        }
    ])
    row = audit_metrica_event_alignment(_synthetic_game(), events).rows[0]
    assert row["alignment_status"] == "unavailable"
    assert row["is_matched"] is None
    assert row["reason_codes"] == ["actor_not_resolved"]


def test_alignment_config_rejects_inverted_distance_thresholds() -> None:
    """The acceleration candidate gate cannot exceed the match gate."""
    config = EventTrackingAlignmentConfig(
        matched_distance_metres=3.0,
        acceleration_candidate_distance_metres=3.5,
    )
    try:
        config.validate()
    except ValueError as exc:
        assert "must fit" in str(exc)
    else:
        raise AssertionError("Expected invalid alignment thresholds to fail")


def _synthetic_game() -> GameArrays:
    """Return a tiny synchronized match with one actor near the ball."""
    frames = np.arange(1, 7)
    timestamp = frames.astype(float) * 0.1
    xy = np.full((6, 2, 2), np.nan, dtype=float)
    xy[:, 0] = np.array([
        [10.0, 20.0],
        [10.5, 20.0],
        [11.0, 20.0],
        [11.5, 20.0],
        [12.0, 20.0],
        [12.5, 20.0],
    ])
    xy[:, 1] = [50.0, 40.0]
    ball = xy[:, 0].copy()
    ball[3:, 0] += np.array([0.5, 2.0, 4.0])
    return GameArrays(
        game_id="synthetic",
        frame=frames,
        period=np.ones(6, dtype=int),
        timestamp=timestamp,
        player_ids=["Home-Player1", "Away-Player2"],
        teams=["Home", "Away"],
        xy=xy,
        ball=ball,
        fps=10.0,
    )
