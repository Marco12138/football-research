"""Dense StatsBomb event-snapshot playback tests."""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from football_analytics.config import (
    DenseSegmentConfig,
    InteractionFieldConfig,
)
from football_analytics.domain import MatchInfo
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import build_dense_event_segment


GOAL_EVENT_ID = "41215e06-a33a-448a-ae67-0526fd1c0848"


def test_dense_segment_bypasses_global_max_frames() -> None:
    """Return every observed segment frame even when max_frames is one."""
    rows = [
        _flat_event(
            f"event-{index}",
            index,
            100.0 + index / 100,
            "Carry",
        )
        for index in range(205)
    ]
    events = pd.DataFrame(rows)
    raw_events = [_raw_event(row) for row in rows]
    frames = {
        row["event_id"]: {
            "event_uuid": row["event_id"],
            "source": "statsbomb_360",
            "freeze_frame": [
                {
                    "location": [
                        20.0 + row["index"] / 100,
                        30.0,
                    ],
                    "teammate": True,
                    "actor": True,
                    "keeper": False,
                }
            ],
            "visible_area": None,
        }
        for row in rows
    }
    result = build_dense_event_segment(
        events,
        raw_events,
        frames,
        MatchInfo(None, "Home", "Away"),
        InteractionFieldConfig(grid_x=20, grid_y=12, max_frames=1),
        "event-204",
        before_seconds=3,
        after_seconds=0,
    )

    assert result["frame_count"] == 205
    assert result["frame_count"] > 200
    assert result["coverage"]["interpolated_frame_count"] == 0


def test_goal_segment_deduplicates_snapshots_and_keeps_event_chain(
    tmp_path,
) -> None:
    """Preserve precise event evidence while deduplicating identical frames."""
    events_path, frames_path = _write_goal_sample(tmp_path)
    bundle = load_statsbomb_bundle(
        events_path,
        three_sixty_path=frames_path,
    )
    result = build_dense_event_segment(
        bundle.events,
        bundle.raw_events,
        bundle.three_sixty,
        bundle.match,
        InteractionFieldConfig(grid_x=20, grid_y=12),
        GOAL_EVENT_ID,
    )

    assert result["available"] is True
    assert result["anchor_elapsed_seconds"] == 4725.739
    assert result["frame_count"] == 3
    assert result["distinct_timestamp_count"] == 3
    assert result["coverage"]["candidate_snapshot_count"] == 4
    assert result["coverage"]["deduplicated_snapshot_count"] == 1
    assert len(result["event_chain"]) == 4
    assert all(event["has_replay_frame"] for event in result["event_chain"])

    goal = next(
        frame for frame in result["frames"]
        if GOAL_EVENT_ID in frame["linked_event_ids"]
    )
    assert goal["event_type"] == "Shot"
    assert goal["frame_source"] == "statsbomb_360"
    assert goal["visible_player_count"] == 11
    assert goal["is_observed"] is True
    assert goal["is_interpolated"] is False
    assert goal["timestamp"] == 4725.739
    assert goal["scalar_field"]["difference"]

    deduplicated = next(
        frame for frame in result["frames"]
        if "receipt" in frame["linked_event_ids"]
    )
    assert deduplicated["linked_event_ids"] == ["receipt", "carry"]
    assert result["maximum_gap_seconds"] == 1.869
    assert result["coverage"]["large_gap_count"] == 1


def test_dense_frames_do_not_create_anonymous_identity_or_trajectory(
    tmp_path,
) -> None:
    """Keep anonymous freeze-frame players anonymous and motionless in schema."""
    events_path, frames_path = _write_goal_sample(tmp_path)
    bundle = load_statsbomb_bundle(
        events_path,
        three_sixty_path=frames_path,
    )
    result = build_dense_event_segment(
        bundle.events,
        bundle.raw_events,
        bundle.three_sixty,
        bundle.match,
        InteractionFieldConfig(grid_x=20, grid_y=12),
        GOAL_EVENT_ID,
    )

    anonymous = [
        player
        for frame in result["frames"]
        for player in frame["players"]
        if not player["actor"]
    ]
    assert anonymous
    assert all(player["player_id"] is None for player in anonymous)
    assert all(player["vx"] is None for player in anonymous)
    assert all(player["vy"] is None for player in anonymous)
    assert all(player["orientation"] is None for player in anonymous)
    assert result["coverage"]["anonymous_trajectories_created"] is False
    assert result["coverage"][
        "stable_anonymous_player_count_available"
    ] is False
    assert result["coverage"][
        "anonymous_player_observation_count"
    ] == result["coverage"]["anonymous_player_count"]
    assert all(not frame["is_interpolated"] for frame in result["frames"])

    first = np.asarray(result["frames"][0]["scalar_field"]["difference"])
    last = np.asarray(result["frames"][-1]["scalar_field"]["difference"])
    assert not np.allclose(first, last)


def test_shot_freeze_frame_fallback_and_missing_position_state(
    tmp_path,
) -> None:
    """Use embedded shot evidence, then report data insufficiency if absent."""
    events_path, _ = _write_goal_sample(tmp_path, include_shot_frame=True)
    bundle = load_statsbomb_bundle(events_path)
    fallback = build_dense_event_segment(
        bundle.events,
        bundle.raw_events,
        bundle.three_sixty,
        bundle.match,
        InteractionFieldConfig(grid_x=20, grid_y=12),
        GOAL_EVENT_ID,
    )

    assert fallback["available"] is True
    assert fallback["frame_count"] == 1
    assert (
        fallback["coverage"]["shot_freeze_frame_fallback_count"]
        == 1
    )
    assert fallback["frames"][0]["frame_source"] == (
        "embedded_shot_freeze_frame"
    )

    no_positions_path, _ = _write_goal_sample(
        tmp_path / "missing",
        include_shot_frame=False,
    )
    missing_bundle = load_statsbomb_bundle(no_positions_path)
    missing = build_dense_event_segment(
        missing_bundle.events,
        missing_bundle.raw_events,
        missing_bundle.three_sixty,
        missing_bundle.match,
        InteractionFieldConfig(grid_x=20, grid_y=12),
        GOAL_EVENT_ID,
    )
    assert missing["available"] is False
    assert missing["status"] == "insufficient_data"
    assert missing["event_chain"]
    assert missing["frames"] == []


def _write_goal_sample(
    root,
    include_shot_frame: bool = False,
):
    """Write a precise-time goal chain and matching freeze frames."""
    root.mkdir(parents=True, exist_ok=True)
    raw_events = [
        _raw_statsbomb_event(
            "pass",
            1,
            "00:33:42.802",
            78,
            42,
            "Pass",
            "Home",
            "Passer",
            [80, 30],
            {
                "pass": {
                    "recipient": {"id": 2, "name": "Receiver"},
                    "end_location": [100, 40],
                }
            },
        ),
        _raw_statsbomb_event(
            "receipt",
            2,
            "00:33:43.870",
            78,
            43,
            "Ball Receipt*",
            "Home",
            "Receiver",
            [100, 40],
        ),
        _raw_statsbomb_event(
            "carry",
            3,
            "00:33:43.870",
            78,
            43,
            "Carry",
            "Home",
            "Receiver",
            [100, 40],
            {"carry": {"end_location": [106, 40]}},
        ),
        _raw_statsbomb_event(
            GOAL_EVENT_ID,
            4,
            "00:33:45.739",
            78,
            45,
            "Shot",
            "Home",
            "Scorer",
            [108, 40],
            {
                "shot": {
                    "outcome": {"id": 1, "name": "Goal"},
                    "end_location": [120, 40, 1],
                    "statsbomb_xg": 0.42,
                    **(
                        {
                            "freeze_frame": [
                                {
                                    "location": [115, 40],
                                    "teammate": False,
                                    "position": {
                                        "id": 1,
                                        "name": "Goalkeeper",
                                    },
                                }
                            ]
                        }
                        if include_shot_frame
                        else {}
                    ),
                }
            },
        ),
    ]
    positions = {
        "pass": _freeze_frame(10, 45),
        "receipt": _freeze_frame(10, 60),
        "carry": _freeze_frame(10, 60),
        GOAL_EVENT_ID: _freeze_frame(11, 94),
    }
    frames = [
        {
            "event_uuid": event_id,
            "freeze_frame": frame,
            "visible_area": [0, 0, 120, 0, 120, 80, 0, 80],
        }
        for event_id, frame in positions.items()
    ]
    events_path = root / "events.json"
    frames_path = root / "three-sixty.json"
    events_path.write_text(json.dumps(raw_events), encoding="utf-8")
    frames_path.write_text(json.dumps(frames), encoding="utf-8")
    return events_path, frames_path


def _raw_statsbomb_event(
    event_id: str,
    index: int,
    timestamp: str,
    minute: int,
    second: int,
    event_type: str,
    team: str,
    player: str,
    location: list[float],
    extra: dict | None = None,
) -> dict:
    """Return one small nested StatsBomb event."""
    row = {
        "id": event_id,
        "index": index,
        "period": 2,
        "minute": minute,
        "second": second,
        "timestamp": timestamp,
        "type": {"id": index, "name": event_type},
        "team": {"id": 10, "name": team},
        "player": {"id": index, "name": player},
        "location": location,
        "possession": 7,
        "play_pattern": {"id": 1, "name": "Regular Play"},
    }
    row.update(extra or {})
    return row


def _freeze_frame(count: int, start_x: float) -> list[dict]:
    """Return deterministic anonymous player positions."""
    return [
        {
            "location": [
                min(119.0, start_x + index * 1.5),
                12.0 + index * 5.0,
            ],
            "teammate": index < math.ceil(count / 2),
            "actor": index == 0,
            "keeper": index == count - 1,
        }
        for index in range(count)
    ]


def _flat_event(
    event_id: str,
    index: int,
    elapsed: float,
    event_type: str,
) -> dict:
    """Return a complete flat row for dense sampling tests."""
    minute = int(elapsed // 60)
    second = int(elapsed % 60)
    return {
        "event_id": event_id,
        "index": index,
        "period": 1,
        "minute": minute,
        "second": second,
        "elapsed_seconds": elapsed,
        "timestamp": f"00:{minute:02d}:{elapsed % 60:06.3f}",
        "team": "Home",
        "team_id": 10,
        "player": f"Player {index}",
        "player_id": index,
        "event_type": event_type,
        "location_x": 20.0 + index / 100,
        "location_y": 30.0,
        "end_location_x": 21.0 + index / 100,
        "end_location_y": 30.0,
        "pass_recipient": None,
        "pass_outcome": None,
        "shot_outcome": None,
        "shot_xg": np.nan,
        "possession_id": 1,
        "under_pressure": False,
    }


def _raw_event(row: dict) -> dict:
    """Convert one flat test row to the minimal nested provider shape."""
    return {
        "id": row["event_id"],
        "index": row["index"],
        "period": row["period"],
        "minute": row["minute"],
        "second": row["second"],
        "timestamp": row["timestamp"],
        "type": {"name": row["event_type"]},
        "team": {"id": 10, "name": row["team"]},
        "player": {"id": row["player_id"], "name": row["player"]},
        "location": [row["location_x"], row["location_y"]],
        "possession": row["possession_id"],
    }
