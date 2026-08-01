"""CSV ingestion, validation, and bounded interpolation for tracking data."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..config import TrackingConfig
from .models import (
    TrackingBall,
    TrackingFrame,
    TrackingPlayer,
    TrackingSequence,
)


TRACKING_REQUIRED_COLUMNS = {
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
}


def load_tracking_csv(
    path: str | Path,
    config: TrackingConfig | None = None,
) -> TrackingSequence:
    """Load the documented long-format tracking CSV into validated frames.

    Coordinates are expected in metres on a 120 x 80 pitch by default. Invalid
    entities are reported and skipped only when they cannot be identified or
    positioned. Out-of-bounds coordinates remain visible in the quality report
    and are marked so downstream fields can ignore them.
    """
    settings = config or TrackingConfig()
    settings.validate()
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Tracking CSV was not found: {source}")
    try:
        rows = pd.read_csv(
            source,
            dtype={"frame_id": str, "player_id": str},
            low_memory=False,
        )
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise ValueError(f"Tracking CSV could not be parsed: {exc}") from exc
    return load_tracking_dataframe(rows, config=settings, source_label=source.name)


def load_tracking_dataframe(
    rows: pd.DataFrame,
    config: TrackingConfig | None = None,
    source_label: str = "provider_dataframe",
    metadata: dict[str, Any] | None = None,
) -> TrackingSequence:
    """Validate a provider-normalized long table and return tracking frames.

    Provider adapters call this function after translating native coordinates
    and identities into the documented 120 x 80 long-table schema.
    """
    settings = config or TrackingConfig()
    settings.validate()
    missing = sorted(TRACKING_REQUIRED_COLUMNS - set(rows.columns))
    if missing:
        raise ValueError(
            "Tracking data is missing required columns: " + ", ".join(missing)
        )
    if rows.empty:
        raise ValueError("Tracking data contains no rows.")

    rows = rows.copy()
    rows["_source_order"] = np.arange(len(rows))
    rows["entity_type"] = rows["entity_type"].astype(str).str.strip().str.lower()
    invalid_entity_types = ~rows["entity_type"].isin({"player", "ball"})
    invalid_entity_type_count = int(invalid_entity_types.sum())
    rows = rows.loc[~invalid_entity_types].copy()
    if rows.empty:
        raise ValueError("Tracking CSV contains no player or ball rows.")

    for column in ("timestamp", "period", "x", "y"):
        rows[column] = pd.to_numeric(rows[column], errors="coerce")
    invalid_numeric = rows[
        ["timestamp", "period", "x", "y"]
    ].isna().any(axis=1)
    invalid_numeric_count = int(invalid_numeric.sum())
    rows = rows.loc[~invalid_numeric].copy()
    if rows.empty:
        raise ValueError("Tracking CSV contains no rows with valid time and position.")
    rows["period"] = rows["period"].astype(int)

    missing_player_id = rows["entity_type"].eq("player") & (
        rows["player_id"].isna()
        | rows["player_id"].astype(str).str.strip().isin({"", "nan", "None"})
    )
    missing_player_id_count = int(missing_player_id.sum())
    rows = rows.loc[~missing_player_id].copy()

    entity_key = rows["player_id"].fillna("__ball__").astype(str)
    duplicate_entity = rows.assign(_entity_key=entity_key).duplicated(
        ["period", "frame_id", "entity_type", "_entity_key"],
        keep="first",
    )
    duplicate_entity_count = int(duplicate_entity.sum())
    rows = rows.loc[~duplicate_entity].copy()

    frame_timestamp_counts = rows.groupby(
        ["period", "frame_id"], dropna=False
    )["timestamp"].nunique()
    inconsistent_frame_timestamp_count = int(
        frame_timestamp_counts.gt(1).sum()
    )
    original_frame_order = (
        rows.sort_values("_source_order")
        .drop_duplicates(["period", "frame_id"])
        [["period", "timestamp"]]
    )
    original_pairs = list(
        original_frame_order.itertuples(index=False, name=None)
    )
    timestamps_were_sorted = original_pairs == sorted(original_pairs)

    rows = rows.sort_values(
        ["period", "timestamp", "frame_id", "_source_order"],
        kind="stable",
    )
    frames = _rows_to_frames(rows, settings)
    if not frames:
        raise ValueError("Tracking CSV contains no usable frames.")
    observed_frames = list(frames)
    timing = _timing_metrics(observed_frames, settings)
    if settings.interpolate_short_gaps:
        frames = _interpolate_short_gaps(frames, timing["median_interval"], settings)

    quality = _quality_report(
        rows=rows,
        observed_frames=observed_frames,
        final_frames=frames,
        settings=settings,
        timing=timing,
        invalid_entity_type_count=invalid_entity_type_count,
        invalid_numeric_count=invalid_numeric_count,
        missing_player_id_count=missing_player_id_count,
        duplicate_entity_count=duplicate_entity_count,
        inconsistent_frame_timestamp_count=inconsistent_frame_timestamp_count,
        timestamps_were_sorted=timestamps_were_sorted,
    )
    return TrackingSequence(
        mode="continuous_tracking",
        frames=frames,
        quality=quality,
        metadata={
            "source_file": source_label,
            "coordinate_system": (
                f"metric pitch coordinates, 0-{settings.pitch_length:g} x "
                f"0-{settings.pitch_width:g}"
            ),
            "interpolation": {
                "enabled": settings.interpolate_short_gaps,
                "method": (
                    "linear between adjacent observed frames"
                    if settings.interpolate_short_gaps
                    else "disabled"
                ),
                "maximum_gap_seconds": settings.max_interpolation_gap_seconds,
            },
            **(metadata or {}),
        },
    )


def _rows_to_frames(
    rows: pd.DataFrame,
    settings: TrackingConfig,
) -> list[TrackingFrame]:
    """Convert cleaned long-format rows into chronological frames."""
    frames: list[TrackingFrame] = []
    for (period, frame_id), group in rows.groupby(
        ["period", "frame_id"], sort=False, dropna=False
    ):
        timestamp = float(group["timestamp"].iloc[0])
        players: list[TrackingPlayer] = []
        ball: TrackingBall | None = None
        for _, row in group.iterrows():
            x_value = float(row["x"])
            y_value = float(row["y"])
            position_valid = _position_valid(x_value, y_value, settings)
            if row["entity_type"] == "ball":
                if ball is None:
                    ball = TrackingBall(
                        x=x_value,
                        y=y_value,
                        position_valid=position_valid,
                    )
                continue
            players.append(
                TrackingPlayer(
                    player_id=str(row["player_id"]),
                    player_name=_optional_text(row.get("player_name")),
                    team_id=_optional_text(row.get("team_id")),
                    team_name=_optional_text(row.get("team_name")),
                    x=x_value,
                    y=y_value,
                    vx=_optional_number(row.get("vx")),
                    vy=_optional_number(row.get("vy")),
                    speed=_optional_number(row.get("speed")),
                    orientation=_optional_number(row.get("orientation")),
                    identity_source="tracking_csv",
                    kinematics_source=(
                        "observed"
                        if _optional_number(row.get("vx")) is not None
                        and _optional_number(row.get("vy")) is not None
                        else None
                    ),
                    is_provider_extrapolated=_optional_bool(
                        row.get("is_provider_extrapolated")
                    ),
                    position_valid=position_valid,
                )
            )
        frames.append(
            TrackingFrame(
                frame_id=str(frame_id),
                timestamp=timestamp,
                period=int(period),
                frame_source="tracking_csv",
                is_observed=True,
                is_interpolated=False,
                ball=ball,
                players=players,
                event=_frame_event(group),
            )
        )
    return sorted(frames, key=lambda frame: (frame.period, frame.timestamp))


def _timing_metrics(
    frames: list[TrackingFrame],
    settings: TrackingConfig,
) -> dict[str, Any]:
    """Estimate frame interval, stability, gaps, and missing-frame ratio."""
    intervals: list[float] = []
    for period in sorted({frame.period for frame in frames}):
        timestamps = [
            frame.timestamp for frame in frames if frame.period == period
        ]
        intervals.extend(
            float(value)
            for value in np.diff(timestamps)
            if np.isfinite(value) and value > 0
        )
    if not intervals:
        return {
            "median_interval": None,
            "estimated_fps": None,
            "frame_interval_cv": None,
            "long_gap_count": 0,
            "expected_frame_count": len(frames),
            "missing_frame_ratio": 0.0,
        }
    median_interval = float(np.median(intervals))
    expected_frame_count = 0
    for period in sorted({frame.period for frame in frames}):
        period_frames = [frame for frame in frames if frame.period == period]
        duration = period_frames[-1].timestamp - period_frames[0].timestamp
        expected_frame_count += max(1, int(round(duration / median_interval)) + 1)
    missing = max(expected_frame_count - len(frames), 0)
    return {
        "median_interval": round(median_interval, 6),
        "estimated_fps": round(1 / median_interval, 3),
        "frame_interval_cv": round(
            float(np.std(intervals) / np.mean(intervals)), 4
        ),
        "long_gap_count": int(
            sum(interval > settings.max_gap_seconds for interval in intervals)
        ),
        "expected_frame_count": expected_frame_count,
        "missing_frame_ratio": round(
            missing / expected_frame_count if expected_frame_count else 0.0,
            4,
        ),
    }


def _interpolate_short_gaps(
    frames: list[TrackingFrame],
    median_interval: float | None,
    settings: TrackingConfig,
) -> list[TrackingFrame]:
    """Linearly fill only short, same-period gaps and mark every generated frame."""
    if median_interval is None or median_interval <= 0:
        return frames
    output: list[TrackingFrame] = []
    for current, following in zip(frames, frames[1:]):
        output.append(current)
        gap = following.timestamp - current.timestamp
        if (
            current.period != following.period
            or gap <= median_interval * 1.5
            or gap > settings.max_interpolation_gap_seconds
        ):
            continue
        step_count = int(round(gap / median_interval))
        if step_count <= 1:
            continue
        current_players = {
            player.player_id: player for player in current.players
        }
        following_players = {
            player.player_id: player for player in following.players
        }
        common_players = sorted(current_players.keys() & following_players.keys())
        for step in range(1, step_count):
            ratio = step / step_count
            timestamp = current.timestamp + gap * ratio
            players = [
                _interpolate_player(
                    current_players[player_id],
                    following_players[player_id],
                    ratio,
                )
                for player_id in common_players
            ]
            ball = (
                TrackingBall(
                    x=_lerp(current.ball.x, following.ball.x, ratio),
                    y=_lerp(current.ball.y, following.ball.y, ratio),
                    is_interpolated=True,
                    position_valid=(
                        current.ball.position_valid
                        and following.ball.position_valid
                    ),
                )
                if current.ball and following.ball
                else None
            )
            output.append(
                TrackingFrame(
                    frame_id=(
                        f"interpolated-{current.period}-{timestamp:.4f}"
                    ),
                    timestamp=timestamp,
                    period=current.period,
                    frame_source="linear_interpolation",
                    is_observed=False,
                    is_interpolated=True,
                    ball=ball,
                    players=players,
                )
            )
    output.append(frames[-1])
    return sorted(output, key=lambda frame: (frame.period, frame.timestamp))


def _interpolate_player(
    before: TrackingPlayer,
    after: TrackingPlayer,
    ratio: float,
) -> TrackingPlayer:
    """Interpolate a player present in both adjacent observed frames."""
    return TrackingPlayer(
        player_id=before.player_id,
        player_name=before.player_name or after.player_name,
        team_id=before.team_id or after.team_id,
        team_name=before.team_name or after.team_name,
        x=_lerp(before.x, after.x, ratio),
        y=_lerp(before.y, after.y, ratio),
        identity_source=before.identity_source or after.identity_source,
        is_provider_extrapolated=None,
        is_interpolated=True,
        position_valid=before.position_valid and after.position_valid,
    )


def _quality_report(
    rows: pd.DataFrame,
    observed_frames: list[TrackingFrame],
    final_frames: list[TrackingFrame],
    settings: TrackingConfig,
    timing: dict[str, Any],
    invalid_entity_type_count: int,
    invalid_numeric_count: int,
    missing_player_id_count: int,
    duplicate_entity_count: int,
    inconsistent_frame_timestamp_count: int,
    timestamps_were_sorted: bool,
) -> dict[str, Any]:
    """Build an explicit quality and capability report without inventing data."""
    observed_players = [
        player for frame in observed_frames for player in frame.players
    ]
    invalid_positions = sum(
        not player.position_valid for player in observed_players
    ) + sum(
        bool(frame.ball and not frame.ball.position_valid)
        for frame in observed_frames
    )
    ball_missing = sum(frame.ball is None for frame in observed_frames)
    player_counts = [len(frame.players) for frame in observed_frames]
    team_mapping_missing = sum(
        not player.team_id or not player.team_name for player in observed_players
    )
    team_names = {
        player.team_name for player in observed_players if player.team_name
    }
    player_id_conflicts = _player_identity_conflicts(observed_players)
    jump_count = _instantaneous_jump_count(observed_frames, settings)
    interpolated_count = sum(frame.is_interpolated for frame in final_frames)
    remaining_timing = _timing_metrics(final_frames, settings)
    frame_rate_unstable = bool(
        timing["frame_interval_cv"] is not None
        and timing["frame_interval_cv"] > settings.frame_rate_cv_warning
    )

    warnings: list[str] = []
    if not timestamps_were_sorted:
        warnings.append("Input frames were not chronological and were sorted.")
    if duplicate_entity_count or inconsistent_frame_timestamp_count:
        warnings.append("Duplicate or inconsistent frame rows were detected.")
    if invalid_positions:
        warnings.append(
            "Out-of-bounds positions are marked invalid and excluded from fields."
        )
    if timing["long_gap_count"]:
        warnings.append(
            "Long frame gaps exist; velocities are not calculated across them."
        )
    if frame_rate_unstable:
        warnings.append("Frame timing is unstable relative to the median interval.")
    if ball_missing:
        warnings.append("The ball is missing from one or more observed frames.")
    if team_mapping_missing or len(team_names) < 2:
        warnings.append("Home/away team mapping is incomplete.")
    if jump_count:
        warnings.append("Potential instantaneous player jumps were detected.")

    unsupported: list[dict[str, str]] = []
    if len(observed_frames) < 2:
        unsupported.append(
            {
                "feature": "velocity",
                "reason": "At least two chronological frames are required.",
            }
        )
    if team_mapping_missing or len(team_names) < 2:
        unsupported.append(
            {
                "feature": "team_fields",
                "reason": "Two complete team mappings are required.",
            }
        )
    return {
        "data_mode": "continuous_tracking",
        "estimated_fps": timing["estimated_fps"],
        "median_frame_interval_seconds": timing["median_interval"],
        "frame_interval_cv": timing["frame_interval_cv"],
        "frame_rate_stable": not frame_rate_unstable,
        "observed_frame_count": len(observed_frames),
        "total_frame_count": len(final_frames),
        "expected_frame_count": timing["expected_frame_count"],
        "observed_missing_frame_ratio": timing["missing_frame_ratio"],
        "missing_frame_ratio": remaining_timing["missing_frame_ratio"],
        "interpolated_frame_count": interpolated_count,
        "interpolated_frame_ratio": round(
            interpolated_count / len(final_frames) if final_frames else 0.0,
            4,
        ),
        "interpolation_method": (
            "linear_short_gap"
            if settings.interpolate_short_gaps
            else "disabled"
        ),
        "maximum_interpolation_gap_seconds": (
            settings.max_interpolation_gap_seconds
        ),
        "timestamps_were_sorted": timestamps_were_sorted,
        "duplicate_entity_count": duplicate_entity_count,
        "inconsistent_frame_timestamp_count": (
            inconsistent_frame_timestamp_count
        ),
        "invalid_entity_type_count": invalid_entity_type_count,
        "invalid_numeric_row_count": invalid_numeric_count,
        "missing_player_id_count": missing_player_id_count,
        "abnormal_position_count": invalid_positions,
        "long_gap_count": timing["long_gap_count"],
        "instantaneous_jump_count": jump_count,
        "ball_missing_frame_count": ball_missing,
        "ball_missing_ratio": round(
            ball_missing / len(observed_frames) if observed_frames else 0.0,
            4,
        ),
        "team_mapping_complete": bool(
            not team_mapping_missing and len(team_names) >= 2
        ),
        "team_names": sorted(team_names),
        "player_identity_conflict_count": player_id_conflicts,
        "player_count_per_frame": {
            "minimum": min(player_counts) if player_counts else 0,
            "median": (
                round(float(np.median(player_counts)), 2)
                if player_counts
                else 0
            ),
            "maximum": max(player_counts) if player_counts else 0,
        },
        "capabilities": {
            "positions": bool(observed_frames),
            "ball": ball_missing < len(observed_frames),
            "scalar_field": bool(observed_players),
            "velocity": False,
            "orientation": False,
            "vector_field": False,
            "labels": bool(
                any(player.player_name for player in observed_players)
            ),
            "trails": len(observed_frames) >= 2,
        },
        "unsupported": unsupported,
        "warnings": warnings,
    }


def _player_identity_conflicts(players: list[TrackingPlayer]) -> int:
    """Count IDs mapped to multiple names and names mapped to multiple IDs."""
    names_by_id: dict[str, set[str]] = defaultdict(set)
    ids_by_name: dict[str, set[str]] = defaultdict(set)
    for player in players:
        if player.player_name:
            names_by_id[player.player_id].add(player.player_name)
            ids_by_name[player.player_name].add(player.player_id)
    return sum(len(values) > 1 for values in names_by_id.values()) + sum(
        len(values) > 1 for values in ids_by_name.values()
    )


def _instantaneous_jump_count(
    frames: list[TrackingFrame],
    settings: TrackingConfig,
) -> int:
    """Count short-interval player moves above the configured speed threshold."""
    observations: dict[tuple[int, str], list[tuple[float, float, float]]] = (
        defaultdict(list)
    )
    for frame in frames:
        for player in frame.players:
            if player.position_valid:
                observations[(frame.period, player.player_id)].append(
                    (frame.timestamp, player.x, player.y)
                )
    count = 0
    for values in observations.values():
        values.sort()
        for before, after in zip(values, values[1:]):
            delta_t = after[0] - before[0]
            if 0 < delta_t <= settings.max_gap_seconds:
                speed = float(
                    np.hypot(after[1] - before[1], after[2] - before[2])
                    / delta_t
                )
                count += speed > settings.jump_speed_mps
    return int(count)


def _position_valid(
    x_value: float,
    y_value: float,
    settings: TrackingConfig,
) -> bool:
    """Return whether coordinates lie inside the configured football pitch."""
    return (
        0 <= x_value <= settings.pitch_length
        and 0 <= y_value <= settings.pitch_width
    )


def _optional_text(value: Any) -> str | None:
    """Return stripped optional text without pandas missing-value strings."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text if text and text.lower() not in {"nan", "none"} else None


def _optional_number(value: Any) -> float | None:
    """Return a finite optional number from provider-supplied motion columns."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _optional_bool(value: Any) -> bool | None:
    """Return a nullable provider boolean without coercing missing values."""
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes"}:
        return True
    if text in {"0", "false", "no"}:
        return False
    return None


def _frame_event(group: pd.DataFrame) -> dict[str, Any] | None:
    """Restore optional provider event context from a normalized long table."""
    mappings = {
        "event_id": "event_id",
        "event_type": "event_type",
        "event_team": "team",
        "event_player": "player",
        "event_subtype": "subtype",
        "phase_type": "phase",
    }
    event: dict[str, Any] = {}
    for column, target in mappings.items():
        if column not in group.columns:
            continue
        value = next(
            (
                _optional_text(candidate)
                for candidate in group[column]
                if _optional_text(candidate) is not None
            ),
            None,
        )
        if value is not None:
            event[target] = value
    return event or None


def _lerp(start: float, end: float, ratio: float) -> float:
    """Linearly interpolate two scalar values."""
    return float(start + (end - start) * ratio)
