"""Continuous-tracking ingestion, quality, and kinematics tests."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from football_analytics import (
    InteractionFieldConfig,
    TrackingConfig,
    VectorFieldConfig,
)
from football_analytics.interaction_field import (
    compute_motion_vector_field,
    compute_tracking_scalar_fields,
)
from football_analytics.tracking import derive_kinematics, load_tracking_csv
from football_analytics.tracking.animation import split_tracking_frames


COLUMNS = [
    "frame_id",
    "timestamp",
    "period",
    "entity_type",
    "player_id",
    "player_name",
    "team_id",
    "team_name",
    "x",
    "y",
]


def _write_tracking(path: Path, rows: list[list[object]]) -> Path:
    """Write a compact long-format tracking fixture."""
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)
    return path


def test_tracking_csv_reads_and_sorts_timestamps(tmp_path: Path) -> None:
    """Sort unsorted input while disclosing that repair in the quality report."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [2, 0.1, 1, "player", "101", "A", "1", "Home", 20.1, 30.0],
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [2, 0.1, 1, "ball", None, None, None, None, 60.1, 40.0],
            [1, 0.0, 1, "ball", None, None, None, None, 60.0, 40.0],
        ],
    )

    sequence = load_tracking_csv(path)

    assert [frame.timestamp for frame in sequence.frames] == [0.0, 0.1]
    assert sequence.mode == "continuous_tracking"
    assert sequence.quality["timestamps_were_sorted"] is False
    assert sequence.quality["estimated_fps"] == 10.0


def test_tracking_quality_detects_duplicates_and_out_of_bounds(
    tmp_path: Path,
) -> None:
    """Report duplicate entities and invalid coordinates without crashing."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 121.0, 30.0],
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 121.0, 30.0],
            [2, 0.1, 1, "player", "101", "A", "1", "Home", 20.1, 30.0],
        ],
    )

    sequence = load_tracking_csv(path)

    assert sequence.quality["duplicate_entity_count"] == 1
    assert sequence.quality["abnormal_position_count"] == 1
    assert sequence.frames[0].players[0].position_valid is False


def test_tracking_skips_player_rows_without_id(tmp_path: Path) -> None:
    """Keep the frame and report unidentified player rows."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", None, "Unknown", "1", "Home", 20.0, 30.0],
            [1, 0.0, 1, "player", "102", "B", "2", "Away", 80.0, 30.0],
            [2, 0.1, 1, "player", "102", "B", "2", "Away", 79.9, 30.0],
        ],
    )

    sequence = load_tracking_csv(path)

    assert sequence.quality["missing_player_id_count"] == 1
    assert len(sequence.frames[0].players) == 1


def test_short_gap_interpolation_is_explicit(tmp_path: Path) -> None:
    """Interpolate only configured short gaps and mark generated frames."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [1, 0.0, 1, "player", "102", "B", "2", "Away", 80.0, 30.0],
            [2, 0.04, 1, "player", "101", "A", "1", "Home", 20.1, 30.0],
            [2, 0.04, 1, "player", "102", "B", "2", "Away", 79.9, 30.0],
            [3, 0.08, 1, "player", "101", "A", "1", "Home", 20.2, 30.0],
            [3, 0.08, 1, "player", "102", "B", "2", "Away", 79.8, 30.0],
            [5, 0.16, 1, "player", "101", "A", "1", "Home", 20.4, 30.0],
            [5, 0.16, 1, "player", "102", "B", "2", "Away", 79.6, 30.0],
        ],
    )
    config = TrackingConfig(
        interpolate_short_gaps=True,
        max_interpolation_gap_seconds=0.12,
    )

    sequence = load_tracking_csv(path, config)

    assert len(sequence.frames) == 5
    assert sequence.frames[3].is_interpolated is True
    assert sequence.frames[3].is_observed is False
    assert sequence.quality["interpolated_frame_count"] == 1
    assert sequence.metadata["interpolation"]["method"].startswith("linear")


def test_tracking_csv_requires_documented_columns(tmp_path: Path) -> None:
    """Return a clear schema error rather than a pandas traceback."""
    path = tmp_path / "tracking.csv"
    path.write_text("frame_id,timestamp\\n1,0.0\\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing required columns"):
        load_tracking_csv(path)


def test_velocity_uses_central_and_endpoint_differences(tmp_path: Path) -> None:
    """Calculate metre-per-second motion and label the finite-difference source."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [1, 0.0, 1, "player", "201", "B", "2", "Away", 80.0, 30.0],
            [2, 0.1, 1, "player", "101", "A", "1", "Home", 20.1, 30.0],
            [2, 0.1, 1, "player", "201", "B", "2", "Away", 79.9, 30.0],
            [3, 0.2, 1, "player", "101", "A", "1", "Home", 20.2, 30.0],
            [3, 0.2, 1, "player", "201", "B", "2", "Away", 79.8, 30.0],
        ],
    )
    config = TrackingConfig(smoothing_window=1)

    sequence = derive_kinematics(load_tracking_csv(path, config), config)
    player_history = [
        next(player for player in frame.players if player.player_id == "101")
        for frame in sequence.frames
    ]

    assert player_history[0].vx == pytest.approx(1.0)
    assert player_history[1].vx == pytest.approx(1.0)
    assert player_history[2].vx == pytest.approx(1.0)
    assert player_history[0].kinematics_source == "forward_difference"
    assert player_history[1].kinematics_source == "central_difference"
    assert player_history[2].kinematics_source == "backward_difference"
    assert player_history[1].orientation == pytest.approx(0.0)
    assert sequence.quality["capabilities"]["vector_field"] is True


def test_long_gap_does_not_produce_velocity(tmp_path: Path) -> None:
    """Never difference player positions across a configured long gap."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [1, 0.0, 1, "player", "201", "B", "2", "Away", 80.0, 30.0],
            [2, 0.5, 1, "player", "101", "A", "1", "Home", 20.5, 30.0],
            [2, 0.5, 1, "player", "201", "B", "2", "Away", 79.5, 30.0],
        ],
    )
    config = TrackingConfig(max_gap_seconds=0.2, smoothing_window=1)

    sequence = derive_kinematics(load_tracking_csv(path, config), config)

    assert all(
        player.vx is None
        for frame in sequence.frames
        for player in frame.players
    )
    assert sequence.quality["capabilities"]["vector_field"] is False


def test_scalar_and_vector_field_shapes(tmp_path: Path) -> None:
    """Return stable scalar and vector arrays at configured grid dimensions."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [1, 0.0, 1, "player", "201", "B", "2", "Away", 80.0, 50.0],
            [2, 0.1, 1, "player", "101", "A", "1", "Home", 20.1, 30.0],
            [2, 0.1, 1, "player", "201", "B", "2", "Away", 79.9, 50.0],
            [3, 0.2, 1, "player", "101", "A", "1", "Home", 20.2, 30.0],
            [3, 0.2, 1, "player", "201", "B", "2", "Away", 79.8, 50.0],
        ],
    )
    config = TrackingConfig(smoothing_window=1)
    sequence = derive_kinematics(load_tracking_csv(path, config), config)
    frame = sequence.frames[1]

    scalar = compute_tracking_scalar_fields(
        frame,
        "Home",
        "Away",
        InteractionFieldConfig(grid_x=20, grid_y=12),
    )
    vector = compute_motion_vector_field(
        frame,
        VectorFieldConfig(grid_x=18, grid_y=10),
    )

    assert scalar["available"] is True
    assert len(scalar["advantage_field"]) == 12
    assert len(scalar["advantage_field"][0]) == 20
    assert vector["available"] is True
    assert len(vector["u"]) == 10
    assert len(vector["u"][0]) == 18
    assert len(vector["magnitude"]) == 10


def test_stationary_players_produce_near_zero_vector_field(
    tmp_path: Path,
) -> None:
    """Keep a valid vector field numerically near zero for static players."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [1, 0.0, 1, "player", "201", "B", "2", "Away", 80.0, 50.0],
            [2, 0.1, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [2, 0.1, 1, "player", "201", "B", "2", "Away", 80.0, 50.0],
        ],
    )
    config = TrackingConfig(smoothing_window=1)
    sequence = derive_kinematics(load_tracking_csv(path, config), config)

    vector = compute_motion_vector_field(sequence.frames[0])

    assert max(max(row) for row in vector["magnitude"]) == pytest.approx(0.0)


def test_excess_abnormal_speed_disables_vector_capability(
    tmp_path: Path,
) -> None:
    """Expose motion estimates but disable vector output when anomalies dominate."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 10.0, 20.0],
            [1, 0.0, 1, "player", "201", "B", "2", "Away", 90.0, 60.0],
            [2, 0.1, 1, "player", "101", "A", "1", "Home", 20.0, 20.0],
            [2, 0.1, 1, "player", "201", "B", "2", "Away", 80.0, 60.0],
        ],
    )
    config = TrackingConfig(max_speed_mps=12.0, smoothing_window=1)

    sequence = derive_kinematics(load_tracking_csv(path, config), config)

    assert sequence.quality["kinematics"]["abnormal_speed_count"] == 4
    assert sequence.quality["capabilities"]["vector_field"] is False


def test_tracking_chunk_boundaries_follow_duration(tmp_path: Path) -> None:
    """Start a new chunk when the next frame reaches the duration boundary."""
    path = _write_tracking(
        tmp_path / "tracking.csv",
        [
            [1, 0.0, 1, "player", "101", "A", "1", "Home", 20.0, 30.0],
            [2, 4.0, 1, "player", "101", "A", "1", "Home", 21.0, 30.0],
            [3, 8.0, 1, "player", "101", "A", "1", "Home", 22.0, 30.0],
            [4, 12.0, 1, "player", "101", "A", "1", "Home", 23.0, 30.0],
        ],
    )
    frames = load_tracking_csv(path).frames

    chunks = split_tracking_frames(frames, chunk_duration_seconds=5)

    assert [[frame.frame_id for frame in chunk] for chunk in chunks] == [
        ["1", "2"],
        ["3", "4"],
    ]
