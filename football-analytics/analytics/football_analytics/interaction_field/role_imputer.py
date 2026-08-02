"""L1 tactical-structure imputation with explicit uncertainty provenance."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np

from ..config import (
    POSITION_GROUP_BY_NAME,
    SKILLCORNER_POSITION_GROUP_MAP,
    ImputationConfig,
    InteractionFieldConfig,
)


ROLE_IMPUTER_SCHEMA_VERSION = 1


def position_group(
    position_name: str | None,
    provider_group: str | None = None,
) -> str | None:
    """Map StatsBomb or SkillCorner position labels to a shared broad group."""
    if position_name and position_name in POSITION_GROUP_BY_NAME:
        return POSITION_GROUP_BY_NAME[position_name]
    if provider_group and provider_group in SKILLCORNER_POSITION_GROUP_MAP:
        return SKILLCORNER_POSITION_GROUP_MAP[provider_group]
    if position_name and position_name in SKILLCORNER_POSITION_GROUP_MAP:
        return SKILLCORNER_POSITION_GROUP_MAP[position_name]
    return None


def tactical_lane(position_name: str | None) -> str:
    """Reduce explicit left/right role labels to a transparent lane feature."""
    label = str(position_name or "").lower()
    if "left" in label:
        return "left"
    if "right" in label:
        return "right"
    return "center"


def ball_zone(ball: Mapping[str, Any] | None, attack_direction: int) -> str:
    """Return a three-bin ball anchor in the team's attacking orientation."""
    if not ball:
        return "unknown"
    try:
        x = float(ball["x"])
    except (KeyError, TypeError, ValueError):
        return "unknown"
    oriented_x = x if attack_direction >= 0 else 120.0 - x
    if oriented_x < 40:
        return "defensive"
    if oriented_x < 80:
        return "middle"
    return "attacking"


def fit_role_imputer(
    samples: Iterable[Mapping[str, Any]],
    *,
    training_sources: list[dict[str, Any]],
    visibility_distribution: Mapping[str, Any],
    config: ImputationConfig | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Fit median/covariance offset profiles from masked observed positions."""
    settings = config or ImputationConfig()
    settings.validate()
    rows = [dict(sample) for sample in samples]
    profiles: dict[str, dict[str, Any]] = {}
    keys: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        group = row.get("position_group")
        if not group:
            continue
        zone = str(row.get("ball_zone") or "unknown")
        lane = str(row.get("tactical_lane") or "center")
        role_name = str(row.get("position_name") or "").strip()
        candidates = [
            f"group:{group}:zone:{zone}:lane:{lane}",
            f"group:{group}:lane:{lane}",
            f"group:{group}:zone:{zone}",
            f"group:{group}",
        ]
        if role_name:
            candidates.insert(0, f"role:{role_name}:zone:{zone}")
            candidates.insert(1, f"role:{role_name}")
        for key in candidates:
            keys.setdefault(key, []).append(row)

    for key, selected in sorted(keys.items()):
        if len(selected) < settings.min_profile_samples:
            continue
        offsets = np.asarray(
            [[float(row["offset_x"]), float(row["offset_y"])] for row in selected],
            dtype=float,
        )
        median = np.median(offsets, axis=0)
        features = np.asarray([_training_features(row) for row in selected], dtype=float)
        ridge = np.eye(features.shape[1], dtype=float) * 1e-3
        ridge[0, 0] = 0.0
        coefficients = np.linalg.solve(
            features.T @ features + ridge,
            features.T @ offsets,
        )
        conditional_offsets = features @ coefficients
        residual_matrix = offsets - conditional_offsets
        covariance = (
            np.cov(residual_matrix, rowvar=False)
            if len(residual_matrix) > 1
            else np.zeros((2, 2), dtype=float)
        )
        residuals = np.linalg.norm(residual_matrix, axis=1)
        profiles[key] = {
            "sample_count": len(selected),
            "median_offset": np.round(median, 6).tolist(),
            "conditional_mean": {
                "feature_order": [
                    "intercept",
                    "centroid_x_ratio",
                    "centroid_y_ratio",
                    "ball_x_ratio",
                    "ball_y_ratio",
                    "ball_available",
                ],
                "coefficients": np.round(coefficients, 8).tolist(),
                "ridge": 0.001,
            },
            "kernel_context": {
                "feature_order": [
                    "centroid_x_ratio",
                    "centroid_y_ratio",
                    "ball_x_ratio",
                    "ball_y_ratio",
                    "ball_available",
                    "spread_x_ratio",
                    "spread_y_ratio",
                    "visible_count_ratio",
                ],
                "neighbor_count": 5,
                "samples": [
                    {
                        "features": np.round(_kernel_training_features(row), 6).tolist(),
                        "offset": [round(float(row["offset_x"]), 4), round(float(row["offset_y"]), 4)],
                    }
                    for row in _bounded_profile_rows(selected, 500)
                ],
            },
            "covariance": np.round(covariance, 6).tolist(),
            "covariance_trace": round(float(np.trace(covariance)), 6),
            "uncertainty_radius": round(float(np.percentile(residuals, 75)), 4),
            "detected_only": True,
        }

    return {
        "schema_version": ROLE_IMPUTER_SCHEMA_VERSION,
        "model_name": "role_centroid_offset_l1",
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
        "detected_only": True,
        "training_sources": training_sources,
        "training_sample_count": len(rows),
        "visibility_distribution": dict(visibility_distribution),
        "parameters": settings.to_dict(),
        "profiles": profiles,
        "validation": {},
        "provenance": {
            "truth_policy": "SkillCorner is_detected=true observations only",
            "prediction_formula": (
                "oriented visible-team centroid + conditional role offset; the "
                "offset mean uses visible centroid and observed ball anchors, "
                "with median/covariance retained as explicit fallback"
            ),
            "interpretation": (
                "Tactical plausibility estimate; not reconstruction of a true "
                "off-camera location."
            ),
        },
    }


def predict_role_position(
    model: Mapping[str, Any],
    visible_team_players: Iterable[Mapping[str, Any]],
    *,
    position_name: str | None,
    provider_group: str | None = None,
    ball: Mapping[str, Any] | None = None,
    attack_direction: int = 1,
    field_config: InteractionFieldConfig | None = None,
) -> dict[str, Any] | None:
    """Predict one role slot from the visible team centroid and learned offset."""
    config = field_config or InteractionFieldConfig()
    located = [row for row in visible_team_players if _finite_xy(row)]
    if not located:
        return None
    group = position_group(position_name, provider_group)
    if group is None:
        return None
    oriented = np.asarray(
        [
            _orient_point(float(row["x"]), float(row["y"]), attack_direction, config)
            for row in located
        ],
        dtype=float,
    )
    centroid = np.mean(oriented, axis=0)
    zone = ball_zone(ball, attack_direction)
    lane = tactical_lane(position_name)
    role_name = str(position_name or "").strip()
    keys = []
    if role_name:
        keys.extend([f"role:{role_name}:zone:{zone}", f"role:{role_name}"])
    keys.extend(
        [
            f"group:{group}:zone:{zone}:lane:{lane}",
            f"group:{group}:lane:{lane}",
            f"group:{group}:zone:{zone}",
            f"group:{group}",
        ]
    )
    profiles = model.get("profiles") if isinstance(model, Mapping) else None
    if not isinstance(profiles, Mapping):
        return None
    profile_key = next((key for key in keys if key in profiles), None)
    if profile_key is None:
        return None
    profile = profiles[profile_key]
    conditional = profile.get("conditional_mean") or {}
    coefficients = conditional.get("coefficients")
    oriented_ball = None
    if ball:
        try:
            oriented_ball = _orient_point(
                float(ball["x"]), float(ball["y"]), attack_direction, config
            )
        except (KeyError, TypeError, ValueError):
            oriented_ball = None
    kernel = profile.get("kernel_context") or {}
    kernel_samples = kernel.get("samples")
    if isinstance(kernel_samples, list) and kernel_samples:
        spread = np.std(oriented, axis=0)
        feature = np.asarray(
            _kernel_prediction_features(
                centroid, oriented_ball, spread, len(located)
            ),
            dtype=float,
        )
        sample_features = np.asarray(
            [row["features"] for row in kernel_samples], dtype=float
        )
        distances = np.linalg.norm(sample_features - feature[None, :], axis=1)
        neighbor_count = max(
            1, min(int(kernel.get("neighbor_count") or 5), len(kernel_samples))
        )
        neighbors = np.argpartition(distances, neighbor_count - 1)[:neighbor_count]
        offsets = np.asarray(
            [kernel_samples[index]["offset"] for index in neighbors], dtype=float
        )
        offset = np.median(offsets, axis=0)
    elif isinstance(coefficients, list):
        feature = np.asarray(
            _prediction_features(centroid, oriented_ball), dtype=float
        )
        offset = feature @ np.asarray(coefficients, dtype=float)
    else:
        offset = np.asarray(profile["median_offset"], dtype=float)
    predicted = centroid + offset
    x, y = _deorient_point(
        float(predicted[0]), float(predicted[1]), attack_direction, config
    )
    return {
        "x": round(float(np.clip(x, 0, config.pitch_length)), 4),
        "y": round(float(np.clip(y, 0, config.pitch_width)), 4),
        "uncertainty_radius": round(float(profile["uncertainty_radius"]), 4),
        "profile_key": profile_key,
        "position_group": group,
        "tactical_lane": lane,
        "ball_zone": zone,
        "visible_team_centroid": {
            "x": round(float(centroid[0]), 4),
            "y": round(float(centroid[1]), 4),
            "orientation": "team_attacks_left_to_right",
        },
        "profile_sample_count": int(profile["sample_count"]),
    }


def impute_role_slots(
    model: Mapping[str, Any],
    visible_players: list[dict[str, Any]],
    active_players: list[dict[str, Any]],
    *,
    event_team: str,
    ball: Mapping[str, Any] | None,
    field_config: InteractionFieldConfig,
    expected_per_team: int = 11,
) -> list[dict[str, Any]]:
    """Fill inferred unrepresented lineup slots without relabelling visible points."""
    output: list[dict[str, Any]] = []
    teams = sorted({str(row.get("team")) for row in active_players if row.get("team")})
    for team in teams:
        visible = [row for row in visible_players if row.get("team") == team]
        active = [row for row in active_players if row.get("team") == team]
        if not active or len(visible) >= expected_per_team:
            continue
        attack_direction = 1 if team == event_team else -1
        predictions: dict[str, dict[str, Any]] = {}
        for player in active:
            prediction = predict_role_position(
                model,
                visible,
                position_name=player.get("position_name"),
                ball=ball,
                attack_direction=attack_direction,
                field_config=field_config,
            )
            if prediction:
                predictions[str(player["player_id"])] = prediction

        stable_visible_ids = {
            str(row["id"])
            for row in visible
            if row.get("stable_identity") and row.get("id") is not None
        }
        candidates = [
            player
            for player in active
            if str(player["player_id"]) not in stable_visible_ids
            and str(player["player_id"]) in predictions
        ]
        anonymous = [row for row in visible if not row.get("stable_identity")]
        assigned = _assign_anonymous_visible_slots(anonymous, candidates, predictions)
        missing = [
            player for player in candidates if str(player["player_id"]) not in assigned
        ]
        needed = max(0, expected_per_team - len(visible))
        for player in sorted(
            missing,
            key=lambda row: (
                position_group(row.get("position_name")) or "zz",
                tactical_lane(row.get("position_name")),
                str(row.get("player_id")),
            ),
        )[:needed]:
            prediction = predictions[str(player["player_id"])]
            output.append(
                {
                    "player_id": str(player["player_id"]),
                    "name": player.get("player_name"),
                    "jersey_number": player.get("jersey_number"),
                    "team": team,
                    "position_name": player.get("position_name"),
                    "position_group": prediction["position_group"],
                    "x": prediction["x"],
                    "y": prediction["y"],
                    "imputed": True,
                    "observed": False,
                    "imputation_method": "role_model",
                    "reference_frame_gap_seconds": None,
                    "uncertainty_radius": prediction["uncertainty_radius"],
                    "imputation_profile": prediction["profile_key"],
                    "profile_sample_count": prediction["profile_sample_count"],
                    "identity_assignment": "inferred_unrepresented_role_slot",
                }
            )
    return output


def load_role_imputer(path: str | Path) -> tuple[dict[str, Any] | None, list[str]]:
    """Load a validated local role model or return explicit fallback warnings."""
    source = Path(path)
    if not source.exists():
        return None, ["Role imputer library is unavailable; L0 fallback is required."]
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"Role imputer library is invalid: {exc}"]
    if payload.get("schema_version") != ROLE_IMPUTER_SCHEMA_VERSION:
        return None, ["Role imputer schema is unsupported; L0 fallback is required."]
    if not payload.get("detected_only") or not isinstance(payload.get("profiles"), dict):
        return None, ["Role imputer provenance is incomplete; L0 fallback is required."]
    validation = payload.get("validation") or {}
    if validation.get("gate_passed") is not True:
        return None, ["Role imputer failed its offline evidence gate; L0 fallback is required."]
    if validation.get("downstream_gate_passed") is not True:
        return None, [
            "Role imputer has not passed the StatsBomb downstream gate; L0 fallback is required."
        ]
    return payload, []


def write_role_imputer(path: str | Path, payload: Mapping[str, Any]) -> None:
    """Persist a local role model atomically without publishing training data."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(destination)


def _assign_anonymous_visible_slots(
    anonymous: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    predictions: Mapping[str, Mapping[str, Any]],
) -> set[str]:
    """Greedily reserve nearest tactical slots without naming visible points."""
    pairs: list[tuple[float, str, int]] = []
    for index, visible in enumerate(anonymous):
        for player in candidates:
            player_id = str(player["player_id"])
            prediction = predictions[player_id]
            distance = float(np.hypot(
                float(visible["x"]) - float(prediction["x"]),
                float(visible["y"]) - float(prediction["y"]),
            ))
            visible_keeper = bool(visible.get("keeper"))
            candidate_keeper = position_group(player.get("position_name")) == "goalkeeper"
            if visible_keeper != candidate_keeper:
                distance += 1000.0
            pairs.append((distance, player_id, index))
    assigned_players: set[str] = set()
    assigned_visible: set[int] = set()
    for _, player_id, index in sorted(pairs, key=lambda item: (item[0], item[1], item[2])):
        if player_id in assigned_players or index in assigned_visible:
            continue
        assigned_players.add(player_id)
        assigned_visible.add(index)
    return assigned_players


def _orient_point(
    x: float,
    y: float,
    attack_direction: int,
    config: InteractionFieldConfig,
) -> tuple[float, float]:
    """Rotate a team attacking right-to-left into a left-to-right frame."""
    if attack_direction >= 0:
        return x, y
    return config.pitch_length - x, config.pitch_width - y


def _deorient_point(
    x: float,
    y: float,
    attack_direction: int,
    config: InteractionFieldConfig,
) -> tuple[float, float]:
    """Return an oriented prediction to the shared key-frame coordinates."""
    return _orient_point(x, y, attack_direction, config)


def _finite_xy(row: Mapping[str, Any]) -> bool:
    """Return whether one mapping has finite pitch coordinates."""
    try:
        return bool(np.isfinite(float(row["x"])) and np.isfinite(float(row["y"])))
    except (KeyError, TypeError, ValueError):
        return False


def _training_features(row: Mapping[str, Any]) -> list[float]:
    """Return normalized conditional-mean features for one training offset."""
    return [
        1.0,
        float(row.get("visible_centroid_x") or 0) / 120.0,
        float(row.get("visible_centroid_y") or 0) / 80.0,
        float(row.get("ball_x") or row.get("visible_centroid_x") or 0) / 120.0,
        float(row.get("ball_y") or row.get("visible_centroid_y") or 0) / 80.0,
        1.0 if row.get("ball_available") else 0.0,
    ]


def _kernel_training_features(row: Mapping[str, Any]) -> np.ndarray:
    """Return normalized local-context features for kernel median lookup."""
    return np.asarray(
        [
            float(row.get("visible_centroid_x") or 0) / 120.0,
            float(row.get("visible_centroid_y") or 0) / 80.0,
            float(row.get("ball_x") or row.get("visible_centroid_x") or 0) / 120.0,
            float(row.get("ball_y") or row.get("visible_centroid_y") or 0) / 80.0,
            1.0 if row.get("ball_available") else 0.0,
            float(row.get("visible_spread_x") or 0) / 30.0,
            float(row.get("visible_spread_y") or 0) / 20.0,
            float(row.get("visible_player_count") or 0) / 11.0,
        ],
        dtype=float,
    )


def _kernel_prediction_features(
    centroid: np.ndarray,
    oriented_ball: tuple[float, float] | None,
    spread: np.ndarray,
    visible_count: int,
) -> list[float]:
    """Return the inference counterpart of local kernel context features."""
    ball_x, ball_y = oriented_ball or (float(centroid[0]), float(centroid[1]))
    return [
        float(centroid[0]) / 120.0,
        float(centroid[1]) / 80.0,
        float(ball_x) / 120.0,
        float(ball_y) / 80.0,
        1.0 if oriented_ball is not None else 0.0,
        float(spread[0]) / 30.0,
        float(spread[1]) / 20.0,
        float(visible_count) / 11.0,
    ]


def _bounded_profile_rows(
    rows: list[dict[str, Any]],
    maximum: int,
) -> list[dict[str, Any]]:
    """Deterministically bound local kernel evidence without random dropping."""
    if len(rows) <= maximum:
        return rows
    indices = np.linspace(0, len(rows) - 1, maximum, dtype=int)
    return [rows[int(index)] for index in indices]


def _prediction_features(
    centroid: np.ndarray,
    oriented_ball: tuple[float, float] | None,
) -> list[float]:
    """Return inference features with centroid fallback for a missing ball."""
    ball_x, ball_y = oriented_ball or (float(centroid[0]), float(centroid[1]))
    return [
        1.0,
        float(centroid[0]) / 120.0,
        float(centroid[1]) / 80.0,
        float(ball_x) / 120.0,
        float(ball_y) / 80.0,
        1.0 if oriented_ball is not None else 0.0,
    ]
