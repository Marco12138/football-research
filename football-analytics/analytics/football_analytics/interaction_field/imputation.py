"""Evidence-labelled L0 dead-reckoning for missing football positions."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

from ..config import (
    POSITION_GROUP_BY_NAME,
    POSITION_GROUP_PRIORS,
    ImputationConfig,
    InteractionFieldConfig,
)
from ..domain import MatchInfo


def dead_reckon_player(
    player: Mapping[str, Any],
    history: Iterable[Mapping[str, Any]],
    *,
    target_timestamp: float,
    target_period: int,
    effective_speed: float,
    field_config: InteractionFieldConfig,
    imputation_config: ImputationConfig | None = None,
) -> dict[str, Any] | None:
    """Extrapolate one stable identity from its latest observed positions.

    The latest two causal observations provide direction and observed speed.
    ``effective_speed`` is an upper bound, not an invented movement vector. If
    only one observation exists the location remains at that last observation
    because no direction is observed. Missing or stale history returns ``None``.
    """
    settings = imputation_config or ImputationConfig()
    settings.validate()
    observations = sorted(
        (
            row
            for row in history
            if int(row.get("period") or 0) == int(target_period)
            and _finite_xy(row)
            and float(row.get("timestamp") or 0) <= float(target_timestamp)
        ),
        key=lambda row: float(row.get("timestamp") or 0),
    )
    if not observations:
        return None
    reference = observations[-1]
    gap = float(target_timestamp) - float(reference.get("timestamp") or 0)
    if gap < 0 or gap > settings.max_reference_gap_seconds:
        return None

    vx = 0.0
    vy = 0.0
    direction_observed = False
    if len(observations) >= 2:
        previous = observations[-2]
        delta = float(reference.get("timestamp") or 0) - float(
            previous.get("timestamp") or 0
        )
        if 0 < delta <= settings.max_reference_gap_seconds:
            vx = (float(reference["x"]) - float(previous["x"])) / delta
            vy = (float(reference["y"]) - float(previous["y"])) / delta
            speed = float(np.hypot(vx, vy))
            if speed > 0:
                scale = min(speed, max(float(effective_speed), 0.1)) / speed
                vx *= scale
                vy *= scale
                direction_observed = True

    x = float(np.clip(
        float(reference["x"]) + vx * gap,
        0.0,
        field_config.pitch_length,
    ))
    y = float(np.clip(
        float(reference["y"]) + vy * gap,
        0.0,
        field_config.pitch_width,
    ))
    return {
        "player_id": str(player.get("player_id") or player.get("id") or ""),
        "name": player.get("player_name") or player.get("name"),
        "team": player.get("team_name") or player.get("team"),
        "x": round(x, 4),
        "y": round(y, 4),
        "imputed": True,
        "observed": False,
        "imputation_method": "dead_reckoning",
        "reference_frame_gap_seconds": round(gap, 4),
        "uncertainty_radius": None,
        "direction_observed": direction_observed,
    }


def build_statsbomb_actor_history(
    events: pd.DataFrame,
    three_sixty: Mapping[str, Mapping[str, Any]],
    match: MatchInfo,
    field_config: InteractionFieldConfig,
) -> dict[str, list[dict[str, Any]]]:
    """Index only identity-supported StatsBomb actor positions by player ID."""
    output: dict[str, list[dict[str, Any]]] = defaultdict(list)
    ordered = events.sort_values(["elapsed_seconds", "index"], kind="stable")
    for _, event in ordered.iterrows():
        player_id = _optional_id(event.get("player_id"))
        snapshot = three_sixty.get(str(event.get("event_id")))
        if player_id is None or not snapshot:
            continue
        actor = next(
            (
                row
                for row in snapshot.get("freeze_frame", [])
                if bool(row.get("actor")) and _location_xy(row.get("location"))
            ),
            None,
        )
        if actor is None:
            continue
        x, y = _location_xy(actor["location"])
        if str(event.get("team")) == match.away_team:
            x = field_config.pitch_length - x
            y = field_config.pitch_width - y
        output[player_id].append(
            {
                "event_id": str(event.get("event_id")),
                "timestamp": float(event.get("elapsed_seconds") or 0),
                "period": int(event.get("period") or 0),
                "x": x,
                "y": y,
                "team": event.get("team"),
                "player_name": event.get("player"),
            }
        )
    return dict(output)


def active_lineup_players(
    lineups: list[dict[str, Any]],
    event: Mapping[str, Any] | pd.Series,
) -> list[dict[str, Any]]:
    """Return provider-listed players whose position interval covers an event."""
    period = _optional_int(event.get("period"))
    timestamp = float(event.get("elapsed_seconds") or 0)
    output: list[dict[str, Any]] = []
    for team in lineups:
        for player in team.get("lineup", []):
            active_position = _active_position(
                player.get("positions"), period, timestamp
            )
            if active_position is None:
                continue
            output.append(
                {
                    "player_id": str(player.get("player_id")),
                    "player_name": player.get("player_name"),
                    "jersey_number": player.get("jersey_number"),
                    "team": team.get("team_name"),
                    "position_name": active_position,
                }
            )
    return output


def impute_statsbomb_players(
    current_players: list[dict[str, Any]],
    active_players: list[dict[str, Any]],
    actor_history: Mapping[str, list[dict[str, Any]]],
    *,
    event: Mapping[str, Any] | pd.Series,
    match: MatchInfo,
    ball: Mapping[str, Any] | None,
    field_config: InteractionFieldConfig,
    role_model: Mapping[str, Any] | None,
    imputation_config: ImputationConfig | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return evidence-labelled StatsBomb role slots under the L1/L0 policy."""
    settings = imputation_config or ImputationConfig()
    settings.validate()
    event_team = str(event.get("team") or "")
    target_timestamp = float(event.get("elapsed_seconds") or 0)
    target_period = int(event.get("period") or 0)
    if role_model:
        from .role_imputer import impute_role_slots

        role_slots = impute_role_slots(
            role_model,
            current_players,
            active_players,
            event_team=event_team,
            ball=ball,
            field_config=field_config,
        )
        output = []
        recent_anchor_count = 0
        for slot in role_slots:
            group = slot.get("position_group")
            prior_speed = 6.0
            if group in POSITION_GROUP_PRIORS:
                prior_speed = POSITION_GROUP_PRIORS[group]["effective_speed"]
            recent = dead_reckon_player(
                slot,
                actor_history.get(str(slot["player_id"]), []),
                target_timestamp=target_timestamp,
                target_period=target_period,
                effective_speed=prior_speed,
                field_config=field_config,
                imputation_config=settings,
            )
            if (
                recent
                and float(recent["reference_frame_gap_seconds"])
                <= settings.recent_reference_cutoff_seconds
            ):
                output.append(
                    {
                        **slot,
                        **recent,
                        "jersey_number": slot.get("jersey_number"),
                        "position_name": slot.get("position_name"),
                        "position_group": slot.get("position_group"),
                        "uncertainty_radius": 0.0,
                        "l1_selection": "recent_detected_reference",
                    }
                )
                recent_anchor_count += 1
            else:
                output.append({**slot, "l1_selection": "tactical_role_model"})
        return output, {
            "primary_method": "role_model",
            "role_model_count": len(output) - recent_anchor_count,
            "recent_reference_count": recent_anchor_count,
            "fallback_used": False,
        }

    candidates = _dead_reckoning_candidates(
        current_players,
        active_players,
        actor_history,
        target_timestamp=target_timestamp,
        target_period=target_period,
        field_config=field_config,
        settings=settings,
    )
    return candidates, {
        "primary_method": "dead_reckoning",
        "role_model_count": 0,
        "recent_reference_count": len(candidates),
        "fallback_used": True,
    }


def _dead_reckoning_candidates(
    current_players: list[dict[str, Any]],
    active_players: list[dict[str, Any]],
    actor_history: Mapping[str, list[dict[str, Any]]],
    *,
    target_timestamp: float,
    target_period: int,
    field_config: InteractionFieldConfig,
    settings: ImputationConfig,
) -> list[dict[str, Any]]:
    """Select identity-supported L0 candidates not represented by visible slots."""
    output: list[dict[str, Any]] = []
    for team in sorted({str(row.get("team")) for row in active_players if row.get("team")}):
        visible = [row for row in current_players if row.get("team") == team]
        needed = max(0, 11 - len(visible))
        if needed == 0:
            continue
        stable_ids = {
            str(row["id"])
            for row in visible
            if row.get("stable_identity") and row.get("id") is not None
        }
        predictions = []
        for player in active_players:
            player_id = str(player.get("player_id"))
            if player.get("team") != team or player_id in stable_ids:
                continue
            group = POSITION_GROUP_BY_NAME.get(str(player.get("position_name")))
            speed = POSITION_GROUP_PRIORS.get(group or "", {}).get(
                "effective_speed", 6.0
            )
            prediction = dead_reckon_player(
                player,
                actor_history.get(player_id, []),
                target_timestamp=target_timestamp,
                target_period=target_period,
                effective_speed=float(speed),
                field_config=field_config,
                imputation_config=settings,
            )
            if prediction:
                predictions.append(
                    {
                        **player,
                        **prediction,
                        "position_group": group,
                        "identity_assignment": "inferred_unrepresented_role_slot",
                    }
                )
        anonymous = [row for row in visible if not row.get("stable_identity")]
        assigned = _reserve_nearest_predictions(anonymous, predictions)
        missing = [
            row
            for row in sorted(
                predictions,
                key=lambda item: (
                    float(item.get("reference_frame_gap_seconds") or 999),
                    str(item.get("player_id")),
                ),
            )
            if str(row.get("player_id")) not in assigned
        ]
        output.extend(missing[:needed])
    return output


def _reserve_nearest_predictions(
    anonymous: list[dict[str, Any]],
    predictions: list[dict[str, Any]],
) -> set[str]:
    """Reserve likely represented L0 slots without naming anonymous observations."""
    pairs = []
    for index, visible in enumerate(anonymous):
        for prediction in predictions:
            distance = float(np.hypot(
                float(visible["x"]) - float(prediction["x"]),
                float(visible["y"]) - float(prediction["y"]),
            ))
            pairs.append((distance, str(prediction["player_id"]), index))
    assigned_players: set[str] = set()
    assigned_visible: set[int] = set()
    for _, player_id, index in sorted(pairs):
        if player_id in assigned_players or index in assigned_visible:
            continue
        assigned_players.add(player_id)
        assigned_visible.add(index)
    return assigned_players


def _active_position(
    positions: Any,
    period: int | None,
    timestamp: float,
) -> str | None:
    """Return an active StatsBomb lineup role without first-role fallback."""
    if not isinstance(positions, list):
        return None
    for item in positions:
        if not isinstance(item, dict):
            continue
        from_period = _optional_int(item.get("from_period"))
        to_period = _optional_int(item.get("to_period"))
        if period is not None and from_period is not None and period < from_period:
            continue
        if period is not None and to_period is not None and period > to_period:
            continue
        start = _clock_seconds(item.get("from"))
        end = _clock_seconds(item.get("to"))
        if start is not None and timestamp < start:
            continue
        if end is not None and timestamp > end:
            continue
        value = item.get("position")
        return str(value) if value else None
    return None


def _clock_seconds(value: Any) -> float | None:
    """Convert StatsBomb minute:second lineup clocks to match seconds."""
    if not isinstance(value, str) or ":" not in value:
        return None
    try:
        minute, second = value.split(":", 1)
        return float(minute) * 60.0 + float(second)
    except ValueError:
        return None


def _optional_id(value: Any) -> str | None:
    """Return a stable integer-like identifier without a decimal suffix."""
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return str(int(numeric)) if np.isfinite(numeric) else None


def _optional_int(value: Any) -> int | None:
    """Return a finite optional integer."""
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return int(numeric) if np.isfinite(numeric) else None


def _location_xy(value: Any) -> tuple[float, float] | None:
    """Return a finite provider location pair."""
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    try:
        x, y = float(value[0]), float(value[1])
    except (TypeError, ValueError):
        return None
    return (x, y) if np.isfinite(x) and np.isfinite(y) else None


def _finite_xy(row: Mapping[str, Any]) -> bool:
    """Return whether a mapping contains finite x/y values."""
    try:
        return bool(np.isfinite(float(row["x"])) and np.isfinite(float(row["y"])))
    except (KeyError, TypeError, ValueError):
        return False
