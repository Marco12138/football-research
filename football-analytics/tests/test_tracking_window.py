"""Event-dense continuous-tracking window selection tests."""

from __future__ import annotations

import pandas as pd

from football_analytics.providers import select_skillcorner_tracking_window


def test_skillcorner_window_selects_densest_stable_interval() -> None:
    """Choose the earliest dense window and expand only when required."""
    rows = []
    for index, frame in enumerate(range(10_000, 10_600, 20)):
        rows.append(
            {
                "event_id": f"pass-{index}",
                "frame_start": frame,
                "frame_end": frame + 2,
                "event_type": "player_possession",
                "end_type": "pass",
                "pass_outcome": "successful",
                "attacking_side": "left_to_right",
                "x_start": -20,
                "player_targeted_x_pass": 5,
            }
        )
    rows.extend(
        [
            {
                "event_id": "boundary-start",
                "frame_start": 0,
                "frame_end": 0,
                "event_type": "on_ball_engagement",
            },
            {
                "event_id": "boundary-end",
                "frame_start": 20_000,
                "frame_end": 20_000,
                "event_type": "on_ball_engagement",
            },
        ]
    )

    selection = select_skillcorner_tracking_window(
        pd.DataFrame(rows),
        target_key_moments=5,
        preferred_frames=1_000,
        maximum_frames=2_000,
        expansion_frames=500,
    )

    assert selection.start_frame == 10_000
    assert selection.max_frames == 1_000
    assert selection.proxy_key_moment_count == 30
    assert selection.end_frame == 10_999
    assert selection.selection_method == "densest_event_window"


def test_skillcorner_window_is_reproducible_for_ties() -> None:
    """Resolve equal event counts to the earliest valid interval."""
    events = pd.DataFrame(
        [
            {
                "frame_start": frame,
                "frame_end": frame,
                "event_type": "player_possession",
                "end_type": "shot",
            }
            for frame in (100, 200, 5_100, 5_200)
        ]
    )

    selection = select_skillcorner_tracking_window(
        events,
        target_key_moments=1,
        preferred_frames=500,
        maximum_frames=500,
    )

    assert selection.start_frame == 100
    assert selection.proxy_key_moment_count == 2
