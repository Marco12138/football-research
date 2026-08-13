"""SkillCorner adapter for source-isolated Defensive Interaction Phase 2.

The adapter normalizes each native pitch to the model's 105 x 68 metre space,
keeps provider-detected and provider-extrapolated positions distinguishable,
and derives possession from SkillCorner's published phase intervals before a
strict ball-distance fallback.  It does not pool rows with Metrica.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import pandas as pd

from .config import SKILLCORNER_POSITION_GROUP_MAP
from .defensive_forces import PITCH_LENGTH, PITCH_WIDTH, GameArrays
from .defensive_forces_phase2 import PossessionResult


SKILLCORNER_FPS = 10.0


def load_skillcorner_phase2_game(
    root: str | Path,
) -> tuple[GameArrays, pd.DataFrame, dict[str, str], PossessionResult, dict[str, Any]]:
    """Load one SkillCorner match for an independent Phase-2 evaluation."""
    path = Path(root)
    match_id = path.name
    metadata_path = path / f"{match_id}_match.json"
    tracking_path = path / f"{match_id}_tracking_extrapolated.jsonl"
    phases_path = path / f"{match_id}_phases_of_play.csv"
    events_path = path / f"{match_id}_dynamic_events.csv"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    native_length = float(metadata.get("pitch_length") or 105.0)
    native_width = float(metadata.get("pitch_width") or 68.0)
    home = metadata.get("home_team") or {}
    away = metadata.get("away_team") or {}
    team_ids = {
        str(home.get("id")): "Home",
        str(away.get("id")): "Away",
    }
    roster = {
        str(player["id"]): player
        for player in metadata.get("players", [])
        if player.get("id") is not None
    }
    player_ids = sorted(
        roster,
        key=lambda player_id: (
            team_ids.get(str(roster[player_id].get("team_id")), "zz"),
            int(player_id),
        ),
    )
    player_index = {player_id: index for index, player_id in enumerate(player_ids)}
    teams = [team_ids.get(str(roster[player_id].get("team_id")), "Unknown") for player_id in player_ids]
    groups = {}
    for player_id in player_ids:
        role = roster[player_id].get("player_role") or {}
        if str(role.get("name") or "") == "Goalkeeper":
            groups[player_id] = "goalkeeper"
            continue
        mapped = SKILLCORNER_POSITION_GROUP_MAP.get(
            str(role.get("position_group") or "")
        )
        if mapped is not None:
            groups[player_id] = mapped
    groups = {key: value for key, value in groups.items() if value is not None}

    frame_numbers: list[int] = []
    periods: list[int] = []
    timestamps: list[float] = []
    xy_rows: list[np.ndarray] = []
    ball_rows: list[list[float]] = []
    observed_rows: list[np.ndarray] = []
    for frame in _jsonl_rows(tracking_path):
        period = frame.get("period")
        timestamp = _timestamp_seconds(frame.get("timestamp"))
        if period not in (1, 2) or timestamp is None:
            continue
        xy = np.full((len(player_ids), 2), np.nan, dtype=float)
        observed = np.zeros(len(player_ids), dtype=bool)
        for player in frame.get("player_data") or []:
            player_id = str(player.get("player_id"))
            index = player_index.get(player_id)
            if index is None or player.get("x") is None or player.get("y") is None:
                continue
            xy[index] = _normalize_point(
                float(player["x"]),
                float(player["y"]),
                native_length,
                native_width,
            )
            observed[index] = bool(player.get("is_detected", False))
        ball = frame.get("ball_data") or {}
        if ball.get("x") is None or ball.get("y") is None:
            ball_point = [np.nan, np.nan]
        else:
            ball_point = _normalize_point(
                float(ball["x"]),
                float(ball["y"]),
                native_length,
                native_width,
            ).tolist()
        frame_numbers.append(int(frame["frame"]))
        periods.append(int(period))
        timestamps.append(float(timestamp))
        xy_rows.append(xy)
        ball_rows.append(ball_point)
        observed_rows.append(observed)
    if not frame_numbers:
        raise ValueError(f"SkillCorner match {match_id} has no usable tracking frames")

    game = GameArrays(
        game_id=f"skillcorner-{match_id}",
        frame=np.asarray(frame_numbers, dtype=np.int64),
        period=np.asarray(periods, dtype=np.int64),
        timestamp=np.asarray(timestamps, dtype=float),
        player_ids=player_ids,
        teams=teams,
        xy=np.asarray(xy_rows, dtype=float),
        ball=np.asarray(ball_rows, dtype=float),
        fps=SKILLCORNER_FPS,
        observed_mask=np.asarray(observed_rows, dtype=bool),
    )
    phases = pd.read_csv(phases_path, low_memory=False)
    events = pd.read_csv(events_path, low_memory=False)
    possession = infer_skillcorner_possession(game, phases, team_ids)
    detected = game.observed_mask & np.isfinite(game.xy[:, :, 0])
    available = np.isfinite(game.xy[:, :, 0])
    audit = {
        "match_id": int(match_id),
        "home_team": home.get("short_name") or home.get("name"),
        "away_team": away.get("short_name") or away.get("name"),
        "frames": int(len(game.frame)),
        "fps": SKILLCORNER_FPS,
        "native_pitch_metres": [native_length, native_width],
        "model_pitch_metres": [PITCH_LENGTH, PITCH_WIDTH],
        "coordinate_transform": "centered native metres normalized to 105 x 68",
        "roster_players": len(player_ids),
        "event_rows": int(len(events)),
        "provider_detected_ratio": round(
            float(np.sum(detected) / np.sum(available)) if np.sum(available) else 0.0,
            6,
        ),
        "position_group_provenance": "skillcorner_roster",
        "possession": possession.audit,
    }
    return game, events, groups, possession, audit


def infer_skillcorner_possession(
    game: GameArrays,
    phases: pd.DataFrame,
    team_ids: dict[str, str],
    *,
    fallback_radius_metres: float = 2.5,
) -> PossessionResult:
    """Use provider phase intervals first, then a labelled distance fallback."""
    possession = np.full(len(game.frame), None, dtype=object)
    source = np.full(len(game.frame), "unknown", dtype=object)
    frame_to_index = {int(frame): index for index, frame in enumerate(game.frame)}
    phase_assigned = 0
    for row in phases.to_dict("records"):
        start = frame_to_index.get(_safe_int(row.get("frame_start")))
        end = frame_to_index.get(_safe_int(row.get("frame_end")))
        team = team_ids.get(str(_safe_int(row.get("team_in_possession_id"))))
        if start is None or team is None:
            continue
        if end is None or end < start:
            end = start
        possession[start : end + 1] = team
        source[start : end + 1] = "provider_phase"
        phase_assigned += end - start + 1

    distance_team, distance_decided = _distance_possession(game, fallback_radius_metres)
    unresolved = possession == None  # noqa: E711
    use_fallback = unresolved & distance_decided
    possession[use_fallback] = distance_team[use_fallback]
    source[use_fallback] = "distance_fallback"
    overlap = (~unresolved) & distance_decided
    agreements = int(np.sum(possession[overlap] == distance_team[overlap]))
    disagreements = int(np.sum(possession[overlap] != distance_team[overlap]))
    return PossessionResult(
        team=possession,
        source=source,
        audit={
            "primary_source": "SkillCorner phases_of_play",
            "provider_phase_frames": int(np.sum(source == "provider_phase")),
            "distance_fallback_frames": int(np.sum(source == "distance_fallback")),
            "unknown_frames": int(np.sum(source == "unknown")),
            "provider_distance_agreement_frames": agreements,
            "provider_distance_disagreement_frames": disagreements,
            "fallback_radius_metres": fallback_radius_metres,
        },
    )


def _distance_possession(
    game: GameArrays,
    radius: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Return strict nearest-player possession without holding missing frames."""
    difference = game.xy - game.ball[:, None, :]
    distance = np.linalg.norm(difference, axis=2)
    distance[~np.isfinite(distance)] = np.inf
    nearest = np.argmin(distance, axis=1)
    minimum = distance[np.arange(len(game.frame)), nearest]
    decided = np.isfinite(game.ball[:, 0]) & (minimum <= radius)
    team = np.full(len(game.frame), None, dtype=object)
    team[decided] = np.asarray(game.teams, dtype=object)[nearest[decided]]
    return team, decided


def _normalize_point(
    x: float,
    y: float,
    native_length: float,
    native_width: float,
) -> np.ndarray:
    """Convert centred native metres to the shared 105 x 68 model space."""
    return np.asarray(
        [
            (x + native_length / 2.0) * PITCH_LENGTH / native_length,
            (y + native_width / 2.0) * PITCH_WIDTH / native_width,
        ],
        dtype=float,
    )


def _timestamp_seconds(value: Any) -> float | None:
    """Parse SkillCorner HH:MM:SS.ss period timestamps."""
    if not isinstance(value, str) or not value:
        return None
    parts = value.split(":")
    if len(parts) != 3:
        return None
    return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])


def _jsonl_rows(path: Path) -> Iterator[dict[str, Any]]:
    """Stream validated tracking rows."""
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid SkillCorner JSONL at line {line_number}") from exc
            if not isinstance(payload, dict):
                raise ValueError(f"SkillCorner JSONL line {line_number} is not an object")
            yield payload


def _safe_int(value: Any) -> int | None:
    """Convert numeric CSV values to int without raising on blanks."""
    try:
        if pd.isna(value):
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None
