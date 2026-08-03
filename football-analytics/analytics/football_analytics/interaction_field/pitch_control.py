"""Arrival-time pitch control for one observed football key frame.

The v2 model is intentionally separate from the existing Gaussian v1 model.
It works on one observed frame at a time and never links anonymous StatsBomb
360 points across events.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from typing import Any, Iterable

import numpy as np
import pandas as pd

from ..config import (
    POSITION_GROUP_BY_NAME,
    POSITION_GROUP_PRIORS,
    ImputationConfig,
    InteractionFieldConfig,
    metrica_epts_position_group,
)
from ..domain import MatchInfo
from ..tracking.models import TrackingFrame, TrackingSequence
from .model import gaussian_player_influence
from .calibration_library import blend_calibration_values
from .imputation import (
    active_lineup_players,
    build_statsbomb_actor_history,
    impute_statsbomb_players,
)


@dataclass(frozen=True)
class PlayerCalibration:
    """Evidence-labelled movement parameters used for one player layer."""

    reaction_time: float
    effective_speed: float
    source: str
    position_name: str | None = None
    position_group: str | None = None
    position_group_source: str | None = None
    speed_sample_count: int = 0
    reaction_sample_count: int = 0
    detected_sample_count: int = 0
    extrapolated_sample_count: int = 0
    downgraded_reason: str | None = None
    blend: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible calibration record."""
        return asdict(self)


def compute_arrival_time_pitch_control(
    players: list[dict[str, Any]],
    home_team: str,
    away_team: str,
    config: InteractionFieldConfig,
) -> dict[str, Any]:
    """Compute per-player arrival-time probabilities and team control fields.

    ``P_i`` is a cell-wise softmax of ``-lambda * arrival_time``. Players
    farther than ``max_reach`` receive zero unnormalised weight. If every
    player is outside that radius at a cell, the nearest player remains as a
    transparent numerical fallback so the probability partition still sums to
    one; the number of affected cells is reported in the result.
    """
    config.validate()
    if config.model_version != "v2":
        raise ValueError("Arrival-time pitch control requires model_version='v2'.")
    if not players:
        raise ValueError("At least one located player is required.")

    x_values = np.linspace(0, config.pitch_length, config.grid_x)
    y_values = np.linspace(0, config.pitch_width, config.grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    distances: list[np.ndarray] = []
    arrival_times: list[np.ndarray] = []

    for player in players:
        calibration = player.get("calibration", {})
        speed = float(
            player.get("effective_speed", calibration.get("effective_speed"))
        )
        reaction = float(
            player.get("reaction_time", calibration.get("reaction_time"))
        )
        if speed <= 0 or reaction < 0:
            raise ValueError("Player speed must be positive and reaction non-negative.")
        distance = np.hypot(x_grid - float(player["x"]), y_grid - float(player["y"]))
        distances.append(distance)
        arrival_times.append(reaction + distance / speed)

    distance_cube = np.stack(distances, axis=0)
    arrival_cube = np.stack(arrival_times, axis=0)
    reachable = distance_cube <= config.max_reach
    all_unreachable = ~np.any(reachable, axis=0)
    if np.any(all_unreachable):
        nearest = np.argmin(distance_cube, axis=0)
        yy, xx = np.where(all_unreachable)
        reachable[nearest[yy, xx], yy, xx] = True

    scores = -config.lambda_ * arrival_cube
    scores = np.where(reachable, scores, -np.inf)
    max_scores = np.max(scores, axis=0)
    weights = np.exp(scores - max_scores[None, :, :])
    weights = np.where(reachable, weights, 0.0)
    probabilities = weights / np.maximum(
        weights.sum(axis=0, keepdims=True), config.epsilon
    )

    home_field = np.zeros_like(x_grid, dtype=float)
    away_field = np.zeros_like(x_grid, dtype=float)
    player_layers: list[np.ndarray] = []
    for index, player in enumerate(players):
        layer = probabilities[index]
        player_layers.append(layer)
        if player.get("team") == home_team:
            home_field += layer
        elif player.get("team") == away_team:
            away_field += layer
    advantage = np.clip(home_field - away_field, -1.0, 1.0)
    return {
        "x": x_values,
        "y": y_values,
        "player_layers": player_layers,
        "arrival_times": arrival_times,
        "home_field": home_field,
        "away_field": away_field,
        "advantage_field": advantage,
        "probability_sum": probabilities.sum(axis=0),
        "reach_fallback_cell_count": int(np.count_nonzero(all_unreachable)),
    }


def build_keyframe_pitch_control(
    events: pd.DataFrame,
    three_sixty: dict[str, dict[str, Any]],
    lineups: list[dict[str, Any]],
    match: MatchInfo,
    event_id: str,
    config: InteractionFieldConfig,
    *,
    impute_missing: bool = False,
    tracking: TrackingSequence | None = None,
    tracking_calibrations: dict[str, PlayerCalibration] | None = None,
    calibration_library: dict[str, Any] | None = None,
    calibration_library_limitations: list[str] | None = None,
    library_source: str | None = None,
    position_group_overrides: dict[str, str] | None = None,
    role_imputer: dict[str, Any] | None = None,
    role_imputer_limitations: list[str] | None = None,
) -> dict[str, Any]:
    """Build a single-frame v1 or v2 control payload for one event UUID.

    ``library_source`` names the provider-source calibration layer
    (``skillcorner`` / ``metrica``); priors are borrowed only from that
    layer, never across provider sources. ``position_group_overrides``
    carries tracking-inferred groups for anonymous-roster tracking samples.
    """
    config.validate()
    matches = events.loc[events["event_id"].astype(str).eq(str(event_id))]
    if matches.empty:
        raise KeyError(f"Unknown event_id: {event_id}")
    event = matches.sort_values(["elapsed_seconds", "index"], kind="stable").iloc[0]

    lineup_index = _build_lineup_index(lineups)
    tracking_frame = _nearest_tracking_frame(tracking, event) if tracking else None
    revision_calibrations = dict(tracking_calibrations or {})
    if tracking_frame is not None:
        players, frame_source, ball = _players_from_tracking(
            tracking_frame, match, lineup_index, event, config
        )
        position_by_player = {
            player_id: _lineup_position(lineup, event)
            for player_id, lineup in lineup_index.items()
        }
        if tracking_calibrations is None:
            revision_calibrations = calibrate_tracking_players(
                tracking,
                config,
                position_by_player,
                position_group_overrides,
            )
        for player in players:
            calibration = (
                revision_calibrations.get(str(player["id"]))
                or _calibration_from_player(player)
            )
            calibration = blend_player_calibration(
                calibration,
                calibration_library,
                config.prior_strength,
                library_source,
            )
            revision_calibrations[str(player["id"])] = calibration
            player["calibration"] = calibration.to_dict()
            player["reaction_time"] = calibration.reaction_time
            player["effective_speed"] = calibration.effective_speed
        calibration_source = "tracking"
        imputation_supported = True
    else:
        snapshot = three_sixty.get(str(event_id))
        if not snapshot:
            return _insufficient_payload(
                event_id,
                config,
                "No StatsBomb 360 or embedded shot freeze frame is available for this event.",
            )
        players, frame_source, ball = _players_from_snapshot(
            snapshot, event, match, lineup_index, config
        )
        calibration_source = _overall_calibration_source(players)
        active_players = active_lineup_players(lineups, event)
        active_counts: dict[str, int] = defaultdict(int)
        for active_player in active_players:
            active_counts[str(active_player.get("team"))] += 1
        complete_active_lineup = (
            len(active_counts) == 2
            and all(count == 11 for count in active_counts.values())
        )
        actor_history = build_statsbomb_actor_history(
            events, three_sixty, match, config
        )
        imputation_supported = complete_active_lineup and bool(
            role_imputer or actor_history
        )
        for player in players:
            calibration = blend_player_calibration(
                _calibration_from_player(player),
                calibration_library,
                config.prior_strength,
                library_source,
            )
            player["calibration"] = calibration.to_dict()
            player["reaction_time"] = calibration.reaction_time
            player["effective_speed"] = calibration.effective_speed

    imputed_count = 0
    limitations = [
        "This is a scalar pitch-control estimate, not a physical fluid-flow field.",
        "Each key frame is calculated independently; no field interpolation is used.",
    ]
    limitations.extend(calibration_library_limitations or [])
    limitations.extend(role_imputer_limitations or [])
    imputation_provenance: dict[str, Any] = {
        "requested": bool(impute_missing),
        "applied": False,
        "primary_method": None,
    }
    if frame_source != "tracking":
        limitations.extend(
            [
                "StatsBomb 360 is an event-time visible-area snapshot, not continuous tracking.",
                "Most non-actor freeze-frame points have no stable player identity or name.",
                "Velocity and orientation are not inferred from anonymous event snapshots.",
            ]
        )
    if impute_missing:
        if tracking_frame is not None and tracking is not None:
            players, imputed_count = impute_missing_tracking_players(
                players,
                tracking.frames,
                tracking_frame,
                match,
                lineup_index,
                config,
                revision_calibrations,
            )
            imputation_provenance = {
                "requested": True,
                "applied": bool(imputed_count),
                "primary_method": "nearest_tracking_observation",
            }
        elif not imputation_supported:
            limitations.append(
                "Missing-player imputation was requested but not applied because anonymous 360 points cannot be linked across snapshots."
            )
        else:
            imputed_rows, imputation_provenance = impute_statsbomb_players(
                players,
                active_players,
                actor_history,
                event=event,
                match=match,
                ball=ball,
                field_config=config,
                role_model=role_imputer,
            )
            for row in imputed_rows:
                base = blend_player_calibration(
                    calibration_for_position(row.get("position_name"), config),
                    calibration_library,
                    config.prior_strength,
                    library_source,
                )
                calibration = _discount_imputed_calibration(
                    base, ImputationConfig().imputed_speed_discount
                )
                players.append(
                    {
                        "id": str(row.get("player_id")),
                        "name": row.get("name"),
                        "jersey_number": row.get("jersey_number"),
                        "team": row.get("team"),
                        "x": float(row["x"]),
                        "y": float(row["y"]),
                        "actor": False,
                        "keeper": row.get("position_group") == "goalkeeper",
                        "imputed": True,
                        "observed": False,
                        "stable_identity": True,
                        "imputation_method": row.get("imputation_method"),
                        "reference_frame_gap_seconds": row.get(
                            "reference_frame_gap_seconds"
                        ),
                        "uncertainty_radius": row.get("uncertainty_radius"),
                        "imputation_profile": row.get("imputation_profile"),
                        "identity_assignment": row.get("identity_assignment"),
                        "l1_selection": row.get("l1_selection"),
                        "calibration": calibration.to_dict(),
                        "reaction_time": calibration.reaction_time,
                        "effective_speed": calibration.effective_speed,
                    }
                )
            imputed_count = len(imputed_rows)
            imputation_provenance = {
                **imputation_provenance,
                "applied": bool(imputed_rows),
                "role_model_generated_at": (
                    role_imputer.get("generated_at") if role_imputer else None
                ),
                "role_model_detected_only": (
                    bool(role_imputer.get("detected_only"))
                    if role_imputer else None
                ),
                "interpretation": (
                    "Tactical plausibility estimate, not reconstruction of a "
                    "true off-camera position."
                ),
            }
            if imputed_rows:
                limitations.append(
                    "Missing StatsBomb players are tactical position estimates; they are not observed off-camera locations."
                )

    if len(players) < 22:
        limitations.append(
            f"Only {len(players)} of 22 expected on-field players are visible in this frame."
        )
    extrapolated_visible_count = sum(
        not player.get("imputed") and player.get("observed") is False
        for player in players
    )
    if extrapolated_visible_count:
        limitations.append(
            "Some player positions are broadcast-view extrapolations; their control ranges are estimates."
        )
    if any(player["calibration"]["source"] == "global_default" for player in players):
        limitations.append(
            "Global movement defaults are used where no tracking or lineup-position evidence is available."
        )

    field = (
        _compute_v1_single_frame(players, match, config)
        if config.model_version == "v1"
        else compute_arrival_time_pitch_control(
            players, match.home_team, match.away_team, config
        )
    )
    player_payload = []
    for player, layer in zip(players, field["player_layers"], strict=True):
        player_payload.append(
            {
                "id": player["id"],
                "name": player.get("name"),
                "jersey_number": player.get("jersey_number"),
                "team": player["team"],
                "x": round(float(player["x"]), 4),
                "y": round(float(player["y"]), 4),
                "actor": bool(player.get("actor")),
                "keeper": bool(player.get("keeper")),
                "imputed": bool(player.get("imputed")),
                "observed": bool(player.get("observed", True)),
                "stable_identity": bool(player.get("stable_identity")),
                "imputation_method": player.get("imputation_method"),
                "reference_frame_gap_seconds": player.get(
                    "reference_frame_gap_seconds"
                ),
                "uncertainty_radius": player.get("uncertainty_radius"),
                "imputation_profile": player.get("imputation_profile"),
                "identity_assignment": player.get("identity_assignment"),
                "l1_selection": player.get("l1_selection"),
                "calibration": player["calibration"],
                "layers": {"control": np.round(layer, 6).tolist()},
            }
        )

    visible_count = sum(not player.get("imputed") for player in players)
    observed_count = sum(
        not player.get("imputed") and player.get("observed", True)
        for player in players
    )
    source_counts: dict[str, int] = defaultdict(int)
    for player in players:
        source_counts[player["calibration"]["source"]] += 1
    mirror = str(event.get("team")) == match.away_team
    if tracking_frame is not None:
        event_end = _oriented_point(
            event.get("tracking_end_location_x", event.get("end_location_x")),
            event.get("tracking_end_location_y", event.get("end_location_y")),
            False,
            config,
        )
    else:
        event_end = _oriented_point(
            event.get("end_location_x"), event.get("end_location_y"), mirror, config
        )
    frame = {
        "event_id": str(event_id),
        "timestamp": _optional_text(event.get("timestamp")),
        "elapsed_seconds": round(float(event.get("elapsed_seconds") or 0), 4),
        "period": _optional_int(event.get("period")),
        "event_type": _optional_text(event.get("event_type")),
        "team": _optional_text(event.get("team")),
        "player": _optional_text(event.get("player")),
        "frame_source": frame_source,
        "is_observed": True,
        "is_interpolated": False,
        "ball": ball,
        "event_end": event_end,
    }
    reach_fallback = int(field.get("reach_fallback_cell_count", 0))
    if reach_fallback:
        limitations.append(
            f"At {reach_fallback} grid cells all players exceeded max_reach; the nearest player was retained only to preserve probability normalization."
        )
    return {
        "available": True,
        "status": "available",
        "model_version": config.model_version,
        "model_name": (
            "Arrival-time pitch control v2"
            if config.model_version == "v2"
            else "Gaussian scalar interaction field v1"
        ),
        "event_id": str(event_id),
        "frames": [frame],
        "players": player_payload,
        "grid": {
            "x": config.grid_x,
            "y": config.grid_y,
            "pitch_length": config.pitch_length,
            "pitch_width": config.pitch_width,
        },
        "x": np.round(field["x"], 4).tolist(),
        "y": np.round(field["y"], 4).tolist(),
        "home_field": np.round(field["home_field"], 6).tolist(),
        "away_field": np.round(field["away_field"], 6).tolist(),
        "advantage_field": np.round(field["advantage_field"], 6).tolist(),
        "calibration_source": calibration_source,
        "calibration_provenance": {
            "source_counts": dict(sorted(source_counts.items())),
            "tracking_method": (
                f"detected-only player speed p{config.speed_percentile:g} after position smoothing; median 0.5-to-2.0 m/s acceleration time"
            ),
            "position_prior_mapping": "POSITION_GROUP_BY_NAME and POSITION_GROUP_PRIORS in config.py",
            "anonymous_player_policy": "global defaults unless an observed goalkeeper flag supplies a position prior",
            "library_used": any(
                bool(player["calibration"].get("blend", {}).get("library_used"))
                for player in players
            ),
            "library_source": library_source,
            "prior_strength": config.prior_strength,
        },
        "visible_player_count": visible_count,
        "observed_player_count": observed_count,
        "total_expected": 22,
        "impute_missing_requested": bool(impute_missing),
        "imputation_supported": imputation_supported,
        "imputed_player_count": imputed_count,
        "imputation_provenance": imputation_provenance,
        "parameters": config.to_dict(),
        "quality": {
            "probability_normalization_max_error": (
                round(float(np.max(np.abs(field["probability_sum"] - 1))), 10)
                if config.model_version == "v2"
                else None
            ),
            "reach_fallback_cell_count": reach_fallback,
        },
        "limitations": list(dict.fromkeys(limitations)),
    }


def calibrate_tracking_players(
    sequence: TrackingSequence,
    config: InteractionFieldConfig,
    position_by_player: dict[str, str] | None = None,
    position_group_overrides: dict[str, str] | None = None,
) -> dict[str, PlayerCalibration]:
    """Estimate motion parameters from detected provider positions only.

    ``position_group_overrides`` supplies tracking-inferred broad groups for
    anonymous-roster samples (labelled ``tracking_inferred``); they are used
    only when no provider roster position is available for the player.
    """
    config.validate()
    positions: dict[str, list[tuple[int, float, float, float]]] = defaultdict(list)
    provider_speed_samples: dict[str, list[tuple[float, float]]] = defaultdict(list)
    detected_counts: dict[str, int] = defaultdict(int)
    extrapolated_counts: dict[str, int] = defaultdict(int)
    for frame in sequence.frames:
        if not frame.is_observed:
            continue
        for player in frame.players:
            if not player.position_valid:
                continue
            player_id = str(player.player_id)
            if player.is_provider_extrapolated is True:
                extrapolated_counts[player_id] += 1
                continue
            detected_counts[player_id] += 1
            positions[player_id].append(
                (
                    int(frame.period),
                    float(frame.timestamp),
                    float(player.x),
                    float(player.y),
                )
            )
            if (
                player.is_provider_extrapolated is None
                and player.speed is not None
                and np.isfinite(player.speed)
                and 0 <= float(player.speed) <= config.max_speed
            ):
                provider_speed_samples[player_id].append(
                    (
                        int(frame.period) * 10_000.0 + float(frame.timestamp),
                        float(player.speed),
                    )
                )

    output: dict[str, PlayerCalibration] = {}
    player_ids = sorted(set(detected_counts) | set(extrapolated_counts))
    for player_id in player_ids:
        detected_count = detected_counts[player_id]
        extrapolated_count = extrapolated_counts[player_id]
        fallback = calibration_for_position(
            position_by_player.get(player_id) if position_by_player else None,
            config,
        )
        if fallback.position_group is None:
            override = (position_group_overrides or {}).get(player_id)
            if override:
                fallback = replace(
                    fallback,
                    position_group=override,
                    position_group_source="tracking_inferred",
                )
        if detected_count < config.min_detected_samples:
            reason = "insufficient_detected_samples"
            output[player_id] = PlayerCalibration(
                reaction_time=fallback.reaction_time,
                effective_speed=fallback.effective_speed,
                source=fallback.source,
                position_name=fallback.position_name,
                position_group=fallback.position_group,
                position_group_source=fallback.position_group_source,
                detected_sample_count=detected_count,
                extrapolated_sample_count=extrapolated_count,
                downgraded_reason=reason,
                blend={"downgraded_reason": reason},
            )
            continue
        speed_values = (
            sorted(provider_speed_samples[player_id])
            if provider_speed_samples[player_id]
            else _detected_speed_samples(
                positions[player_id], config.max_speed
            )
        )
        speeds = np.asarray([value[1] for value in speed_values], dtype=float)
        speed_value = (
            float(np.percentile(speeds, config.speed_percentile))
            if len(speeds) >= 5
            else None
        )
        reactions = _reaction_samples(speed_values)
        reaction_value = float(np.median(reactions)) if len(reactions) >= 2 else None
        output[player_id] = PlayerCalibration(
            reaction_time=(
                reaction_value if reaction_value is not None else fallback.reaction_time
            ),
            effective_speed=(
                max(speed_value, 0.1) if speed_value is not None else fallback.effective_speed
            ),
            source="tracking",
            position_name=fallback.position_name,
            position_group=fallback.position_group,
            position_group_source=fallback.position_group_source,
            speed_sample_count=len(speeds),
            reaction_sample_count=len(reactions),
            detected_sample_count=detected_count,
            extrapolated_sample_count=extrapolated_count,
        )
    return output


def blend_player_calibration(
    calibration: PlayerCalibration,
    library: dict[str, Any] | None,
    prior_strength: float,
    library_source: str | None = None,
) -> PlayerCalibration:
    """Blend one player estimate with a same-source library group median."""
    blended = blend_calibration_values(
        effective_speed=calibration.effective_speed,
        reaction_time=calibration.reaction_time,
        speed_sample_count=calibration.speed_sample_count,
        reaction_sample_count=calibration.reaction_sample_count,
        position_group=calibration.position_group,
        prior_strength=prior_strength,
        library=library,
        source_layer=library_source,
    )
    return PlayerCalibration(
        reaction_time=float(blended["reaction_time"]),
        effective_speed=float(blended["effective_speed"]),
        source=calibration.source,
        position_name=calibration.position_name,
        position_group=calibration.position_group,
        position_group_source=calibration.position_group_source,
        speed_sample_count=calibration.speed_sample_count,
        reaction_sample_count=calibration.reaction_sample_count,
        detected_sample_count=calibration.detected_sample_count,
        extrapolated_sample_count=calibration.extrapolated_sample_count,
        downgraded_reason=calibration.downgraded_reason,
        blend={
            **blended["blend"],
            **(
                {"downgraded_reason": calibration.downgraded_reason}
                if calibration.downgraded_reason
                else {}
            ),
        },
    )


def calibration_for_position(
    position_name: str | None,
    config: InteractionFieldConfig,
) -> PlayerCalibration:
    """Return a position prior or explicit global fallback."""
    group = POSITION_GROUP_BY_NAME.get(position_name or "") or (
        metrica_epts_position_group(position_name)
    )
    prior = POSITION_GROUP_PRIORS.get(group or "")
    if prior:
        return PlayerCalibration(
            reaction_time=prior["reaction_time"],
            effective_speed=prior["effective_speed"],
            source="position_prior",
            position_name=position_name,
            position_group=group,
            position_group_source="provider_roster",
        )
    return PlayerCalibration(
        reaction_time=config.reaction_time,
        effective_speed=config.effective_speed,
        source="global_default",
        position_name=position_name,
        position_group=group,
        position_group_source="provider_roster" if group else None,
    )


def impute_missing_tracking_players(
    current_players: list[dict[str, Any]],
    frames: Iterable[TrackingFrame],
    current_frame: TrackingFrame,
    match: MatchInfo,
    lineup_index: dict[str, dict[str, Any]],
    config: InteractionFieldConfig,
    calibration_by_player: dict[str, PlayerCalibration] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Fill stable-ID tracking absences from the nearest observed frame only."""
    existing = {str(player["id"]) for player in current_players}
    candidates: dict[str, tuple[float, TrackingFrame, Any]] = {}
    for frame in frames:
        if not frame.is_observed or frame.period != current_frame.period:
            continue
        gap = abs(float(frame.timestamp) - float(current_frame.timestamp))
        for player in frame.players:
            player_id = str(player.player_id)
            if player_id in existing or not player.position_valid:
                continue
            previous = candidates.get(player_id)
            if previous is None or gap < previous[0]:
                candidates[player_id] = (gap, frame, player)

    output = list(current_players)
    for player_id, (_, _, player) in sorted(candidates.items()):
        if len(output) >= 22:
            break
        lineup = lineup_index.get(player_id, {})
        position = _lineup_position(lineup, None)
        base = (
            (calibration_by_player or {}).get(player_id)
            or calibration_for_position(position, config)
        )
        calibration = PlayerCalibration(
            reaction_time=base.reaction_time,
            effective_speed=base.effective_speed * 0.7,
            source=base.source,
            position_name=base.position_name,
            position_group=base.position_group,
            position_group_source=base.position_group_source,
            speed_sample_count=base.speed_sample_count,
            reaction_sample_count=base.reaction_sample_count,
            detected_sample_count=base.detected_sample_count,
            extrapolated_sample_count=base.extrapolated_sample_count,
            downgraded_reason=base.downgraded_reason,
            blend={
                **(base.blend or {
                    "match_samples": {
                        "effective_speed": base.speed_sample_count,
                        "reaction_time": base.reaction_sample_count,
                    },
                    "prior_samples": 0.0,
                    "library_position_group": None,
                    "library_used": False,
                    "library_medians": {
                        "effective_speed": None,
                        "reaction_time": None,
                    },
                    "prior_source": None,
                    "prior_group_fallback": None,
                }),
                "imputation_speed_discount": 0.7,
            },
        )
        output.append(
            {
                "id": player_id,
                "name": player.player_name,
                "jersey_number": lineup.get("jersey_number"),
                "team": player.team_name,
                "x": player.x,
                "y": player.y,
                "actor": False,
                "keeper": position == "Goalkeeper",
                "imputed": True,
                "observed": False,
                "stable_identity": True,
                "calibration": calibration.to_dict(),
                "reaction_time": calibration.reaction_time,
                "effective_speed": calibration.effective_speed,
            }
        )
    return output, len(output) - len(current_players)


def _discount_imputed_calibration(
    base: PlayerCalibration,
    discount: float,
) -> PlayerCalibration:
    """Apply the existing explicit movement discount to an imputed position."""
    return PlayerCalibration(
        reaction_time=base.reaction_time,
        effective_speed=base.effective_speed * discount,
        source=base.source,
        position_name=base.position_name,
        position_group=base.position_group,
        position_group_source=base.position_group_source,
        speed_sample_count=base.speed_sample_count,
        reaction_sample_count=base.reaction_sample_count,
        detected_sample_count=base.detected_sample_count,
        extrapolated_sample_count=base.extrapolated_sample_count,
        downgraded_reason=base.downgraded_reason,
        blend={
            **(base.blend or {
                "match_samples": {
                    "effective_speed": base.speed_sample_count,
                    "reaction_time": base.reaction_sample_count,
                },
                "prior_samples": 0.0,
                "library_position_group": None,
                "library_used": False,
                "library_medians": {
                    "effective_speed": None,
                    "reaction_time": None,
                },
                "prior_source": None,
                "prior_group_fallback": None,
            }),
            "imputation_speed_discount": discount,
        },
    )


def _compute_v1_single_frame(
    players: list[dict[str, Any]],
    match: MatchInfo,
    config: InteractionFieldConfig,
) -> dict[str, Any]:
    """Compute one unmodified v1 Gaussian frame for endpoint comparison."""
    x_values = np.linspace(0, config.pitch_length, config.grid_x)
    y_values = np.linspace(0, config.pitch_width, config.grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    home = np.zeros_like(x_grid)
    away = np.zeros_like(x_grid)
    layers = []
    for player in players:
        layer = gaussian_player_influence(
            x_grid, y_grid, float(player["x"]), float(player["y"]), config
        )
        layers.append(layer)
        if player["team"] == match.home_team:
            home += layer
        elif player["team"] == match.away_team:
            away += layer
    advantage = (home - away) / (home + away + config.epsilon)
    return {
        "x": x_values,
        "y": y_values,
        "player_layers": layers,
        "home_field": home,
        "away_field": away,
        "advantage_field": np.clip(advantage, -1, 1),
    }


def _players_from_snapshot(
    snapshot: dict[str, Any],
    event: pd.Series,
    match: MatchInfo,
    lineup_index: dict[str, dict[str, Any]],
    config: InteractionFieldConfig,
) -> tuple[list[dict[str, Any]], str, dict[str, float] | None]:
    """Convert one provider snapshot without inventing anonymous identities."""
    event_team = str(event.get("team"))
    mirror = event_team == match.away_team
    actor_id = _optional_int(event.get("player_id"))
    actor_key = str(actor_id) if actor_id is not None else None
    actor_lineup = lineup_index.get(actor_key or "", {})
    actor_position = _lineup_position(actor_lineup, event)
    output: list[dict[str, Any]] = []
    for index, row in enumerate(snapshot.get("freeze_frame", [])):
        location = row.get("location")
        if not _has_xy(location):
            continue
        x, y = float(location[0]), float(location[1])
        if mirror:
            x, y = config.pitch_length - x, config.pitch_width - y
        actor = bool(row.get("actor"))
        keeper = bool(row.get("keeper"))
        team = event_team if bool(row.get("teammate")) else _opponent(event_team, match)
        position = actor_position if actor else ("Goalkeeper" if keeper else None)
        calibration = calibration_for_position(position, config)
        output.append(
            {
                "id": actor_key if actor and actor_key else f"anonymous:{event['event_id']}:{index}",
                "name": _optional_text(event.get("player")) if actor else None,
                "jersey_number": actor_lineup.get("jersey_number") if actor else None,
                "team": team,
                "x": x,
                "y": y,
                "actor": actor,
                "keeper": keeper,
                "imputed": False,
                "observed": True,
                "stable_identity": bool(actor and actor_key),
                "calibration": calibration.to_dict(),
                "reaction_time": calibration.reaction_time,
                "effective_speed": calibration.effective_speed,
            }
        )
    ball = _oriented_point(event.get("location_x"), event.get("location_y"), mirror, config)
    return output, str(snapshot.get("source") or "event_snapshot"), ball


def _players_from_tracking(
    frame: TrackingFrame,
    match: MatchInfo,
    lineup_index: dict[str, dict[str, Any]],
    event: pd.Series,
    config: InteractionFieldConfig,
) -> tuple[list[dict[str, Any]], str, dict[str, float] | None]:
    """Convert one aligned continuous-tracking frame with calibrated identities."""
    output = []
    for player in frame.players:
        if not player.position_valid:
            continue
        lineup = lineup_index.get(str(player.player_id), {})
        position = _lineup_position(lineup, event)
        base = calibration_for_position(position, config)
        speed = player.speed if player.speed is not None and player.speed > 0 else base.effective_speed
        calibration = PlayerCalibration(
            reaction_time=base.reaction_time,
            effective_speed=float(speed),
            source="tracking",
            position_name=base.position_name,
            position_group=base.position_group,
            position_group_source=base.position_group_source,
            speed_sample_count=1 if player.speed is not None else 0,
        )
        output.append(
            {
                "id": str(player.player_id),
                "name": player.player_name,
                "jersey_number": lineup.get("jersey_number"),
                "team": player.team_name,
                "x": player.x,
                "y": player.y,
                "actor": str(player.player_id) == str(event.get("player_id")),
                "keeper": position == "Goalkeeper",
                "imputed": False,
                "observed": player.is_provider_extrapolated is not True,
                "stable_identity": True,
                "calibration": calibration.to_dict(),
                "reaction_time": calibration.reaction_time,
                "effective_speed": calibration.effective_speed,
            }
        )
    for player in output:
        player.setdefault("reaction_time", player["calibration"]["reaction_time"])
        player.setdefault("effective_speed", player["calibration"]["effective_speed"])
    ball = frame.ball.to_dict() if frame.ball and frame.ball.position_valid else None
    return output, "tracking", ball


def _nearest_tracking_frame(
    tracking: TrackingSequence | None,
    event: pd.Series,
) -> TrackingFrame | None:
    """Return a closely aligned observed tracking frame, never a loose guess."""
    if tracking is None or tracking.mode != "continuous_tracking":
        return None
    period = _optional_int(event.get("period"))
    elapsed = float(event.get("elapsed_seconds") or 0)
    candidates = [
        frame
        for frame in tracking.frames
        if frame.is_observed and frame.period == period
    ]
    if not candidates:
        return None
    nearest = min(candidates, key=lambda frame: abs(frame.timestamp - elapsed))
    return nearest if abs(nearest.timestamp - elapsed) <= 0.5 else None


def _reaction_samples(values: list[tuple[float, float]]) -> list[float]:
    """Find observed low-speed to movement-onset durations."""
    samples: list[float] = []
    for index, (timestamp, speed) in enumerate(values[:-1]):
        if speed >= 0.5:
            continue
        for later_time, later_speed in values[index + 1 :]:
            delta = later_time - timestamp
            if delta > 3.0:
                break
            if later_speed > 2.0:
                if delta > 0:
                    samples.append(float(delta))
                break
    return samples


def _detected_speed_samples(
    values: list[tuple[int, float, float, float]],
    max_speed: float,
    max_gap_seconds: float = 0.2,
) -> list[tuple[float, float]]:
    """Derive speed only within contiguous detected-position segments."""
    ordered = sorted(values, key=lambda item: (item[0], item[1]))
    segments: list[list[tuple[int, float, float, float]]] = []
    for item in ordered:
        if (
            not segments
            or item[0] != segments[-1][-1][0]
            or item[1] - segments[-1][-1][1] > max_gap_seconds
        ):
            segments.append([item])
        elif item[1] > segments[-1][-1][1]:
            segments[-1].append(item)

    samples: list[tuple[float, float]] = []
    for segment in segments:
        if len(segment) < 2:
            continue
        times = np.asarray([item[1] for item in segment], dtype=float)
        xs = pd.Series([item[2] for item in segment]).rolling(
            3, center=True, min_periods=1
        ).mean().to_numpy(dtype=float)
        ys = pd.Series([item[3] for item in segment]).rolling(
            3, center=True, min_periods=1
        ).mean().to_numpy(dtype=float)
        period_offset = float(segment[0][0]) * 10_000.0
        for index in range(1, len(segment)):
            delta = times[index] - times[index - 1]
            if not 0 < delta <= max_gap_seconds:
                continue
            speed = float(
                np.hypot(xs[index] - xs[index - 1], ys[index] - ys[index - 1])
                / delta
            )
            if np.isfinite(speed) and 0 <= speed <= max_speed:
                samples.append((period_offset + float(times[index]), speed))
    return samples


def _build_lineup_index(lineups: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index provider lineup rows by stable player ID."""
    index: dict[str, dict[str, Any]] = {}
    for team in lineups:
        for player in team.get("lineup", []):
            player_id = player.get("player_id")
            if player_id is None:
                continue
            index[str(player_id)] = {**player, "team_name": team.get("team_name")}
    return index


def _lineup_position(player: dict[str, Any], event: pd.Series | None) -> str | None:
    """Choose an active lineup position, falling back to the first listed role."""
    positions = player.get("positions")
    if not isinstance(positions, list) or not positions:
        return None
    if event is None:
        return _optional_text(positions[0].get("position"))
    period = _optional_int(event.get("period"))
    elapsed = float(event.get("elapsed_seconds") or 0)
    for item in positions:
        from_period = _optional_int(item.get("from_period"))
        to_period = _optional_int(item.get("to_period"))
        if from_period is not None and period is not None and period < from_period:
            continue
        if to_period is not None and period is not None and period > to_period:
            continue
        start = _clock_seconds(item.get("from"))
        end = _clock_seconds(item.get("to"))
        if start is not None and elapsed < start:
            continue
        if end is not None and elapsed > end:
            continue
        return _optional_text(item.get("position"))
    return _optional_text(positions[0].get("position"))


def _clock_seconds(value: Any) -> float | None:
    """Parse provider minute:second lineup clocks."""
    if not isinstance(value, str) or ":" not in value:
        return None
    try:
        minute, second = value.split(":", 1)
        return float(minute) * 60 + float(second)
    except ValueError:
        return None


def _overall_calibration_source(players: list[dict[str, Any]]) -> str:
    """Return the strongest evidence tier represented in a snapshot."""
    sources = {player["calibration"]["source"] for player in players}
    if "tracking" in sources:
        return "tracking"
    if "position_prior" in sources:
        return "position_prior"
    return "global_default"


def _calibration_from_player(player: dict[str, Any]) -> PlayerCalibration:
    """Rehydrate one calibration already attached to a player payload."""
    payload = dict(player.get("calibration") or {})
    return PlayerCalibration(
        reaction_time=float(
            player.get("reaction_time", payload.get("reaction_time", 0.4))
        ),
        effective_speed=float(
            player.get("effective_speed", payload.get("effective_speed", 6.0))
        ),
        source=str(payload.get("source") or "global_default"),
        position_name=payload.get("position_name"),
        position_group=payload.get("position_group"),
        position_group_source=payload.get("position_group_source"),
        speed_sample_count=int(payload.get("speed_sample_count") or 0),
        reaction_sample_count=int(payload.get("reaction_sample_count") or 0),
        detected_sample_count=int(payload.get("detected_sample_count") or 0),
        extrapolated_sample_count=int(
            payload.get("extrapolated_sample_count") or 0
        ),
        downgraded_reason=payload.get("downgraded_reason"),
        blend=payload.get("blend"),
    )


def _oriented_point(
    x: Any,
    y: Any,
    mirror: bool,
    config: InteractionFieldConfig,
) -> dict[str, float] | None:
    """Return one valid point in the shared home-team attacking orientation."""
    try:
        x_value, y_value = float(x), float(y)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(x_value) or not np.isfinite(y_value):
        return None
    if mirror:
        x_value, y_value = config.pitch_length - x_value, config.pitch_width - y_value
    return {"x": round(x_value, 4), "y": round(y_value, 4)}


def _opponent(team: str, match: MatchInfo) -> str:
    """Return the other match team."""
    return match.away_team if team == match.home_team else match.home_team


def _has_xy(value: Any) -> bool:
    """Return whether a provider location has two finite numeric values."""
    return (
        isinstance(value, list)
        and len(value) >= 2
        and all(isinstance(item, (int, float)) and np.isfinite(item) for item in value[:2])
    )


def _optional_int(value: Any) -> int | None:
    """Return an optional integer without raising on missing pandas values."""
    try:
        return int(value) if value is not None and not pd.isna(value) else None
    except (TypeError, ValueError):
        return None


def _optional_text(value: Any) -> str | None:
    """Return a stripped optional string."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _insufficient_payload(
    event_id: str,
    config: InteractionFieldConfig,
    reason: str,
) -> dict[str, Any]:
    """Return a stable insufficient-data response."""
    return {
        "available": False,
        "status": "insufficient_data",
        "event_id": str(event_id),
        "model_version": config.model_version,
        "frames": [],
        "players": [],
        "home_field": [],
        "away_field": [],
        "advantage_field": [],
        "calibration_source": "global_default",
        "visible_player_count": 0,
        "observed_player_count": 0,
        "total_expected": 22,
        "parameters": config.to_dict(),
        "reason": reason,
        "limitations": [reason],
    }
