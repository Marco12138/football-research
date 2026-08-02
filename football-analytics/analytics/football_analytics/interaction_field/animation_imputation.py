"""Display-layer 22-player imputation for stored event-snapshot chunks."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd

from ..config import ImputationConfig, InteractionFieldConfig
from ..domain import MatchInfo
from .imputation import (
    active_lineup_players,
    build_statsbomb_actor_history,
    impute_statsbomb_players,
)
from .model import gaussian_player_influence
from .pitch_control import (
    _discount_imputed_calibration,
    blend_player_calibration,
    calibration_for_position,
    compute_arrival_time_pitch_control,
)


ANIMATION_IMPUTATION_SCHEMA_VERSION = 1


def impute_event_snapshot_chunk_frames(
    frames: list[dict[str, Any]],
    events: pd.DataFrame,
    three_sixty: dict[str, dict[str, Any]],
    lineups: list[dict[str, Any]],
    match: MatchInfo,
    config: InteractionFieldConfig,
    *,
    role_imputer: dict[str, Any] | None,
    role_imputer_limitations: list[str] | None = None,
    calibration_library: dict[str, Any] | None = None,
    calibration_library_limitations: list[str] | None = None,
    actor_history: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Return chunk frames augmented with explicitly marked imputed players.

    The stored chunk payload is never mutated. Imputation follows the same
    L1/L0 policy as the key-frame endpoint: a gated role model fills
    unrepresented lineup slots, a recent identity-supported actor observation
    remains the stronger temporal anchor, and a missing role library falls
    back to L0 dead reckoning. Frames whose lineups cannot confirm two
    complete 11-player teams are returned unchanged. When at least one player
    is added, the scalar difference layer is recomputed with the discounted
    (0.7x speed) imputed players included.
    """
    config.validate()
    discount = ImputationConfig().imputed_speed_discount
    history = (
        actor_history
        if actor_history is not None
        else build_statsbomb_actor_history(events, three_sixty, match, config)
    )
    event_lookup: dict[str, Any] = {}
    if "event_id" in events.columns:
        indexed = events.set_index("event_id", drop=False)
        for event_id in indexed.index:
            event_lookup.setdefault(str(event_id), indexed.loc[event_id])

    output_frames: list[dict[str, Any]] = []
    frames_imputed = 0
    unchanged_frames = 0
    imputed_player_total = 0
    method_counts: dict[str, int] = defaultdict(int)

    for frame in frames:
        event_id = str(
            frame.get("frame_id")
            or (frame.get("event") or {}).get("event_id")
            or ""
        )
        event = event_lookup.get(event_id)
        visible_players = [
            player
            for player in frame.get("players", [])
            if player.get("position_valid", True) is not False
        ]
        if event is None or not visible_players:
            unchanged_frames += 1
            output_frames.append(frame)
            continue

        active_players = active_lineup_players(lineups, event)
        active_counts: dict[str, int] = defaultdict(int)
        for active_player in active_players:
            active_counts[str(active_player.get("team"))] += 1
        complete_active_lineup = (
            len(active_counts) == 2
            and all(count == 11 for count in active_counts.values())
        )
        if not complete_active_lineup:
            unchanged_frames += 1
            output_frames.append(
                {
                    **frame,
                    "visible_player_count": len(visible_players),
                    "imputed_player_count": 0,
                    "total_expected": 22,
                }
            )
            continue

        visible_rows = _visible_imputation_rows(visible_players, event)
        imputed_rows, provenance = impute_statsbomb_players(
            visible_rows,
            active_players,
            history,
            event=event,
            match=match,
            ball=frame.get("ball"),
            field_config=config,
            role_model=role_imputer,
        )
        imputed_players = [
            _imputed_chunk_player(row, config, calibration_library, discount)
            for row in imputed_rows
        ]
        players_out = [*frame.get("players", []), *imputed_players]
        scalar_fields = frame.get("scalar_fields")
        if imputed_players and isinstance(scalar_fields, dict):
            scalar_fields = {
                **scalar_fields,
                "difference": _recompute_difference_field(
                    players_out, match, config
                ),
            }
        if imputed_players:
            frames_imputed += 1
            imputed_player_total += len(imputed_players)
            method = str(provenance.get("primary_method") or "unknown")
            method_counts[method] += 1
        else:
            unchanged_frames += 1
        output_frames.append(
            {
                **frame,
                "players": players_out,
                "scalar_fields": scalar_fields,
                "visible_player_count": len(visible_players),
                "imputed_player_count": len(imputed_players),
                "total_expected": 22,
            }
        )

    limitations = list(calibration_library_limitations or [])
    limitations.extend(role_imputer_limitations or [])
    if frames_imputed:
        limitations.append(
            "Missing StatsBomb players are tactical position estimates; "
            "they are not observed off-camera locations."
        )
    if unchanged_frames:
        limitations.append(
            f"{unchanged_frames} frames were left unchanged because two "
            "complete 11-player lineups or identity evidence could not be "
            "confirmed."
        )
    primary_method = (
        max(method_counts.items(), key=lambda item: (item[1], item[0]))[0]
        if method_counts
        else None
    )
    return {
        "frames": output_frames,
        "imputation": {
            "requested": True,
            "applied": frames_imputed > 0,
            "primary_method": primary_method,
            "frames_imputed": frames_imputed,
            "frames_unchanged": unchanged_frames,
            "imputed_player_total": imputed_player_total,
            "role_model_generated_at": (
                role_imputer.get("generated_at") if role_imputer else None
            ),
            "role_model_detected_only": (
                bool(role_imputer.get("detected_only")) if role_imputer else None
            ),
            "interpretation": (
                "Tactical plausibility estimate, not reconstruction of a "
                "true off-camera position."
            ),
        },
        "limitations": list(dict.fromkeys(limitations)),
    }


def _visible_imputation_rows(
    visible_players: list[dict[str, Any]],
    event: Any,
) -> list[dict[str, Any]]:
    """Map stored chunk players to the key-frame imputation input schema."""
    actor_id = _optional_event_player_id(event.get("player_id"))
    rows: list[dict[str, Any]] = []
    for index, player in enumerate(visible_players):
        actor = bool(player.get("actor"))
        stable_identity = bool(actor and actor_id)
        rows.append(
            {
                "id": (
                    actor_id
                    if stable_identity
                    else f"anonymous:{event.get('event_id')}:{index}"
                ),
                "team": player.get("team_name"),
                "x": float(player["x"]),
                "y": float(player["y"]),
                "actor": actor,
                "keeper": bool(player.get("keeper")),
                "stable_identity": stable_identity,
            }
        )
    return rows


def _imputed_chunk_player(
    row: dict[str, Any],
    config: InteractionFieldConfig,
    calibration_library: dict[str, Any] | None,
    discount: float,
) -> dict[str, Any]:
    """Convert one role-slot row to the unified chunk player schema."""
    base = blend_player_calibration(
        calibration_for_position(row.get("position_name"), config),
        calibration_library,
        config.prior_strength,
    )
    calibration = _discount_imputed_calibration(base, discount)
    return {
        "player_id": str(row.get("player_id")),
        "source_point_index": None,
        "player_name": row.get("name"),
        "team_id": None,
        "team_name": row.get("team"),
        "x": float(row["x"]),
        "y": float(row["y"]),
        "vx": None,
        "vy": None,
        "speed": None,
        "orientation": None,
        "identity_source": "imputed_role_slot",
        "kinematics_source": None,
        "is_interpolated": False,
        "abnormal_speed": False,
        "position_valid": True,
        "actor": False,
        "keeper": row.get("position_group") == "goalkeeper",
        "imputed": True,
        "observed": False,
        "stable_identity": True,
        "imputation_method": row.get("imputation_method"),
        "reference_frame_gap_seconds": row.get("reference_frame_gap_seconds"),
        "uncertainty_radius": row.get("uncertainty_radius"),
        "imputation_profile": row.get("imputation_profile"),
        "identity_assignment": row.get("identity_assignment"),
        "l1_selection": row.get("l1_selection"),
        "calibration": calibration.to_dict(),
        "reaction_time": calibration.reaction_time,
        "effective_speed": calibration.effective_speed,
    }


def _recompute_difference_field(
    players: list[dict[str, Any]],
    match: MatchInfo,
    config: InteractionFieldConfig,
) -> list[list[float]]:
    """Recompute the animation difference layer with imputed players included."""
    if config.model_version == "v2":
        calibrated = []
        for player in players:
            keeper = bool(player.get("keeper"))
            calibrated.append(
                {
                    "team": player.get("team_name"),
                    "x": float(player["x"]),
                    "y": float(player["y"]),
                    "reaction_time": (
                        player.get("reaction_time")
                        if player.get("reaction_time") is not None
                        else (0.5 if keeper else config.reaction_time)
                    ),
                    "effective_speed": (
                        player.get("effective_speed")
                        if player.get("effective_speed") is not None
                        else (5.0 if keeper else config.effective_speed)
                    ),
                }
            )
        control = compute_arrival_time_pitch_control(
            calibrated, match.home_team, match.away_team, config
        )
        return np.round(
            np.clip(control["advantage_field"], -1.0, 1.0), 4
        ).tolist()

    x_values = np.linspace(0, config.pitch_length, config.grid_x)
    y_values = np.linspace(0, config.pitch_width, config.grid_y)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    home_field = np.zeros_like(x_grid, dtype=float)
    away_field = np.zeros_like(x_grid, dtype=float)
    for player in players:
        influence = gaussian_player_influence(
            x_grid,
            y_grid,
            float(player["x"]),
            float(player["y"]),
            config,
        )
        if player.get("team_name") == match.home_team:
            home_field += influence
        elif player.get("team_name") == match.away_team:
            away_field += influence
    advantage = (home_field - away_field) / (
        home_field + away_field + config.epsilon
    )
    return np.round(np.clip(advantage, -1.0, 1.0), 4).tolist()


def _optional_event_player_id(value: Any) -> str | None:
    """Return a stable integer-like event player identifier."""
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return str(int(numeric)) if np.isfinite(numeric) else None
