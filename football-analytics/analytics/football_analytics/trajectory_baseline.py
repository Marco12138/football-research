"""Deterministic trajectory baselines and empirical uncertainty utilities.

All calculations use provider-native metric coordinates and timestamps. Pitch
clipping is exposed only as a display helper and is never applied to evaluation
errors or empirical residual calibration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np

from .config import TrajectoryBaselineConfig


@dataclass(frozen=True)
class KinematicFit:
    """Centered-time kinematic fit at one observed trajectory endpoint."""

    position: np.ndarray
    velocity: np.ndarray
    acceleration: np.ndarray
    sample_count: int
    duplicate_count: int
    irregular_intervals: bool


@dataclass(frozen=True)
class TrajectoryForecast:
    """Raw, unbounded predictions for one entity and a set of horizons."""

    times: np.ndarray
    predictions: Mapping[str, np.ndarray]
    fit_quality: Mapping[str, Any]


def validate_timestamps(timestamps: Sequence[float]) -> dict[str, Any]:
    """Describe duplicate, non-finite, unordered, and irregular timestamps."""
    values = np.asarray(timestamps, dtype=float)
    finite = values[np.isfinite(values)]
    if finite.size < 2:
        return {
            "finite_count": int(finite.size),
            "duplicate_count": 0,
            "unordered": False,
            "irregular_intervals": False,
        }
    diffs = np.diff(finite)
    positive = diffs[diffs > 0]
    median = float(np.median(positive)) if positive.size else np.nan
    irregular = bool(
        positive.size > 1
        and np.any(np.abs(positive - median) > max(1e-6, 0.2 * median))
    )
    return {
        "finite_count": int(finite.size),
        "duplicate_count": int(np.sum(diffs == 0)),
        "unordered": bool(np.any(diffs < 0)),
        "irregular_intervals": irregular,
    }


def fit_centered_kinematics(
    timestamps: Sequence[float],
    positions: Sequence[Sequence[float]],
    *,
    degree: int,
    max_speed: float,
    max_acceleration: float,
) -> KinematicFit:
    """Fit a centered linear or quadratic trajectory with vector-norm caps."""
    if degree not in {1, 2}:
        raise ValueError("degree must be 1 or 2")
    times = np.asarray(timestamps, dtype=float)
    xy = np.asarray(positions, dtype=float)
    if xy.ndim != 2 or xy.shape[1] != 2 or times.shape[0] != xy.shape[0]:
        raise ValueError("timestamps and positions must align as (N,) and (N, 2)")
    valid = np.isfinite(times) & np.all(np.isfinite(xy), axis=1)
    times = times[valid]
    xy = xy[valid]
    if times.size < degree + 1:
        raise ValueError("Insufficient finite history for the requested fit")
    order = np.argsort(times, kind="stable")
    times = times[order]
    xy = xy[order]
    unique_times, first = np.unique(times[::-1], return_index=True)
    keep = (times.size - 1 - first)[np.argsort(unique_times)]
    duplicate_count = int(times.size - keep.size)
    times = times[keep]
    xy = xy[keep]
    if times.size < degree + 1:
        raise ValueError("Insufficient unique timestamps for the requested fit")
    quality = validate_timestamps(times)
    centered = times - times[-1]
    design_columns = [np.ones_like(centered), centered]
    if degree == 2:
        design_columns.append(centered**2)
    design = np.column_stack(design_columns)
    coefficients, *_ = np.linalg.lstsq(design, xy, rcond=None)
    velocity = _cap_vector(coefficients[1], max_speed)
    acceleration = (
        _cap_vector(2.0 * coefficients[2], max_acceleration)
        if degree == 2
        else np.zeros(2, dtype=float)
    )
    return KinematicFit(
        position=xy[-1].copy(),
        velocity=velocity,
        acceleration=acceleration,
        sample_count=int(times.size),
        duplicate_count=duplicate_count,
        irregular_intervals=bool(quality["irregular_intervals"]),
    )


def forecast_trajectory(
    timestamps: Sequence[float],
    positions: Sequence[Sequence[float]],
    horizons_seconds: Sequence[float],
    *,
    entity_type: str,
    config: TrajectoryBaselineConfig | None = None,
) -> TrajectoryForecast:
    """Predict stationary, CV, CA, and one-second linear-fit trajectories."""
    settings = config or TrajectoryBaselineConfig()
    settings.validate()
    if entity_type not in {"player", "ball"}:
        raise ValueError("entity_type must be 'player' or 'ball'")
    times = np.asarray(timestamps, dtype=float)
    xy = np.asarray(positions, dtype=float)
    valid = np.isfinite(times) & np.all(np.isfinite(xy), axis=1)
    times = times[valid]
    xy = xy[valid]
    if times.size < 3:
        raise ValueError("At least three finite history observations are required")
    now = float(np.max(times))
    order = np.argsort(times, kind="stable")
    times = times[order]
    xy = xy[order]
    full_mask = times >= now - settings.history_seconds - 1e-9
    cv_mask = times >= now - settings.cv_history_seconds - 1e-9
    max_speed = settings.player_max_speed if entity_type == "player" else settings.ball_max_speed
    max_accel = (
        settings.player_max_acceleration
        if entity_type == "player"
        else settings.ball_max_acceleration
    )
    linear = fit_centered_kinematics(
        times[full_mask], xy[full_mask], degree=1,
        max_speed=max_speed, max_acceleration=max_accel,
    )
    cv = fit_centered_kinematics(
        times[cv_mask], xy[cv_mask], degree=1,
        max_speed=max_speed, max_acceleration=max_accel,
    )
    try:
        ca = fit_centered_kinematics(
            times[full_mask], xy[full_mask], degree=2,
            max_speed=max_speed, max_acceleration=max_accel,
        )
    except ValueError:
        ca = KinematicFit(
            position=linear.position,
            velocity=linear.velocity,
            acceleration=np.zeros(2),
            sample_count=linear.sample_count,
            duplicate_count=linear.duplicate_count,
            irregular_intervals=linear.irregular_intervals,
        )
    horizons = np.asarray(horizons_seconds, dtype=float)
    if horizons.ndim != 1 or np.any(horizons <= 0):
        raise ValueError("horizons_seconds must be a positive one-dimensional sequence")
    origin = xy[-1]
    stationary = np.repeat(origin[None, :], horizons.size, axis=0)
    cv_pred = origin + horizons[:, None] * cv.velocity
    linear_pred = origin + horizons[:, None] * linear.velocity
    ca_pred = np.vstack([
        _predict_ca(origin, ca.velocity, ca.acceleration, float(horizon), max_speed)
        for horizon in horizons
    ])
    return TrajectoryForecast(
        times=horizons,
        predictions={
            "stationary": stationary,
            "constant_velocity": cv_pred,
            "constant_acceleration": ca_pred,
            "linear_fit_1s": linear_pred,
        },
        fit_quality={
            "timestamp": validate_timestamps(times[full_mask]),
            "linear_sample_count": linear.sample_count,
            "cv_sample_count": cv.sample_count,
            "ca_sample_count": ca.sample_count,
            "ca_acceleration_magnitude": float(np.linalg.norm(ca.acceleration)),
        },
    )


def empirical_prediction_radii(
    residuals: Sequence[float],
    quantiles: Sequence[float] = (0.5, 0.8, 0.95),
) -> dict[str, float]:
    """Estimate empirical radial prediction ranges from finite training errors."""
    values = np.asarray(residuals, dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return {}
    return {
        f"p{int(round(level * 100))}": float(np.quantile(values, level))
        for level in quantiles
    }


def empirical_coverage(residuals: Sequence[float], radius: float) -> float | None:
    """Return the fraction of finite residuals inside one empirical radius."""
    values = np.asarray(residuals, dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0 or not np.isfinite(radius):
        return None
    return float(np.mean(values <= radius))


def trajectory_metrics(
    actual: np.ndarray,
    predicted: np.ndarray,
    times: Sequence[float],
    *,
    miss_threshold: float,
) -> dict[str, float | int | None]:
    """Compute trajectory-level ADE/FDE and explicitly separated miss metrics."""
    truth = np.asarray(actual, dtype=float)
    forecast = np.asarray(predicted, dtype=float)
    horizons = np.asarray(times, dtype=float)
    if truth.shape != forecast.shape or truth.ndim != 3 or truth.shape[2] != 2:
        raise ValueError("actual and predicted must share shape (N, T, 2)")
    if horizons.shape != (truth.shape[1],):
        raise ValueError("times must match the trajectory time dimension")
    valid_steps = np.all(np.isfinite(truth), axis=2) & np.all(np.isfinite(forecast), axis=2)
    complete = np.all(valid_steps, axis=1)
    if not np.any(complete):
        return {key: None for key in (
            "ade", "fde", "rmse", "direction_angle_error_degrees", "speed_mae",
            "trajectory_miss_rate", "step_exceedance_rate", "out_of_bounds_rate",
        )} | {"sample_count": 0}
    truth = truth[complete]
    forecast = forecast[complete]
    errors = np.linalg.norm(forecast - truth, axis=2)
    start_truth = truth[:, 0] if horizons[0] == 0 else None
    actual_disp = truth[:, -1] - truth[:, 0] if start_truth is not None else None
    if actual_disp is None:
        actual_disp = truth[:, -1] - truth[:, 0]
        predicted_disp = forecast[:, -1] - forecast[:, 0]
        duration = max(float(horizons[-1] - horizons[0]), 1e-9)
    else:
        predicted_disp = forecast[:, -1] - forecast[:, 0]
        duration = max(float(horizons[-1]), 1e-9)
    angles = _angle_errors(predicted_disp, actual_disp)
    predicted_speed = np.linalg.norm(predicted_disp, axis=1) / duration
    actual_speed = np.linalg.norm(actual_disp, axis=1) / duration
    final_raw = forecast[:, -1]
    out_of_bounds = (
        (final_raw[:, 0] < 0) | (final_raw[:, 0] > 105)
        | (final_raw[:, 1] < 0) | (final_raw[:, 1] > 68)
    )
    return {
        "sample_count": int(errors.shape[0]),
        "ade": float(np.mean(errors)),
        "fde": float(np.mean(errors[:, -1])),
        "rmse": float(np.sqrt(np.mean(errors[:, -1] ** 2))),
        "direction_angle_error_degrees": float(np.mean(angles)) if angles.size else None,
        "speed_mae": float(np.mean(np.abs(predicted_speed - actual_speed))),
        "trajectory_miss_rate": float(np.mean(errors[:, -1] > miss_threshold)),
        "step_exceedance_rate": float(np.mean(errors > miss_threshold)),
        "out_of_bounds_rate": float(np.mean(out_of_bounds)),
    }


def display_point(
    raw_point: Sequence[float],
    *,
    pitch_length: float = 105.0,
    pitch_width: float = 68.0,
    display_length: float = 120.0,
    display_width: float = 80.0,
) -> dict[str, float | bool]:
    """Return raw boundary evidence and separately clipped display coordinates."""
    point = np.asarray(raw_point, dtype=float)
    if point.shape != (2,):
        raise ValueError("raw_point must contain x and y")
    out = bool(point[0] < 0 or point[0] > pitch_length or point[1] < 0 or point[1] > pitch_width)
    clipped = np.clip(point, [0.0, 0.0], [pitch_length, pitch_width])
    return {
        "x": float(point[0]),
        "y": float(point[1]),
        "out_of_bounds": out,
        "display_x": float(clipped[0] / pitch_length * display_length),
        "display_y": float(clipped[1] / pitch_width * display_width),
    }


def build_comparison_payload(
    game: Any,
    *,
    start_index: int,
    entity_type: str,
    entity_index: int | None,
    horizon_seconds: float,
    config: TrajectoryBaselineConfig | None = None,
    interaction_context: Mapping[str, Any] | None = None,
    empirical_ranges: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one API-ready raw/display trajectory comparison.

    ``interaction_context`` may provide ``groups``, ``possession``, ``scales``
    and fitted ``suites`` keyed by horizon. When unavailable, Phase 1/2 are
    explicitly omitted rather than synthesized.
    """
    settings = config or TrajectoryBaselineConfig()
    settings.validate()
    if horizon_seconds not in settings.horizons_seconds:
        raise ValueError("Unsupported trajectory horizon")
    if entity_type == "player":
        if entity_index is None or not 0 <= entity_index < len(game.player_ids):
            raise ValueError("A valid player index is required")
        series = game.xy[:, entity_index]
        entity_id = game.player_ids[entity_index]
        team = game.teams[entity_index]
    elif entity_type == "ball":
        series = game.ball
        entity_id = "ball"
        team = None
    else:
        raise ValueError("entity_type must be 'player' or 'ball'")
    checkpoints = np.asarray(
        [value for value in settings.horizons_seconds if value <= horizon_seconds + 1e-9],
        dtype=float,
    )
    target_indices = _comparison_target_indices(game, start_index, checkpoints, settings)
    if target_indices is None:
        raise ValueError("The requested future trajectory is not fully observed")
    origin = series[start_index]
    truth = series[target_indices]
    if not np.all(np.isfinite(origin)) or not np.all(np.isfinite(truth)):
        raise ValueError("The selected entity lacks a complete observed trajectory")
    history_start = int(np.searchsorted(
        game.timestamp,
        game.timestamp[start_index] - settings.history_seconds - 1e-9,
        side="left",
    ))
    forecast = forecast_trajectory(
        game.timestamp[history_start : start_index + 1],
        series[history_start : start_index + 1],
        checkpoints,
        entity_type=entity_type,
        config=settings,
    )
    paths: dict[str, np.ndarray] = {
        model: np.vstack([origin, values])
        for model, values in forecast.predictions.items()
    }
    phase_limitations: list[str] = []
    if entity_type == "player" and horizon_seconds <= 1.0 and interaction_context:
        from .defensive_forces_phase2 import (
            build_phase2_samples,
            predict_model_positions,
        )

        groups = interaction_context.get("groups")
        possession = interaction_context.get("possession")
        suites = interaction_context.get("suites") or {}
        causal_suites = interaction_context.get("causal_suites") or {}
        causal_velocity = interaction_context.get("causal_velocity")
        scales = interaction_context.get("scales")
        phase_paths: dict[str, list[np.ndarray]] = {
            "phase1": [origin],
            "phase2": [origin],
        }
        for checkpoint in checkpoints:
            suite = suites.get(float(checkpoint))
            if suite is None:
                phase_limitations.append(
                    f"Interaction model unavailable at {checkpoint:.1f}s."
                )
                phase_paths = {}
                break
            samples = build_phase2_samples(
                game,
                groups,
                possession,
                horizon_frames=int(round(float(checkpoint) * game.fps)),
                step=1,
                scales=scales,
                frame_indices=[start_index],
            )
            matches = np.where(samples.player_indices == int(entity_index))[0]
            if matches.size != 1:
                phase_limitations.append(
                    "Selected player is not an eligible defending Phase-2 sample."
                )
                phase_paths = {}
                break
            row = int(matches[0])
            for model in ("phase1", "phase2"):
                endpoint = predict_model_positions(samples, suite, model)[row]
                phase_paths[model].append(endpoint)
        for model, values in phase_paths.items():
            paths[model] = np.asarray(values, dtype=float)
        if causal_suites:
            causal_path: list[np.ndarray] = [origin]
            for checkpoint in checkpoints:
                suite = causal_suites.get(float(checkpoint))
                if suite is None:
                    phase_limitations.append(
                        f"Causal Phase 2 unavailable at {checkpoint:.1f}s."
                    )
                    causal_path = []
                    break
                samples = build_phase2_samples(
                    game,
                    groups,
                    possession,
                    horizon_frames=int(round(float(checkpoint) * game.fps)),
                    step=1,
                    scales=scales,
                    frame_indices=[start_index],
                    velocity_mode="causal_history",
                    velocity_history_seconds=0.2,
                    velocity_override=causal_velocity,
                )
                matches = np.where(samples.player_indices == int(entity_index))[0]
                if matches.size != 1:
                    phase_limitations.append(
                        "Selected player is not an eligible causal Phase-2 sample."
                    )
                    causal_path = []
                    break
                endpoint = predict_model_positions(
                    samples, suite, "phase2"
                )[int(matches[0])]
                causal_path.append(endpoint)
            if causal_path:
                paths["phase2_causal"] = np.asarray(causal_path, dtype=float)
    times = np.concatenate([[0.0], checkpoints])
    actual = np.vstack([origin, truth])
    serialized_paths = {
        model: [_serialize_point(point) for point in values]
        for model, values in paths.items()
    }
    ranges = dict(empirical_ranges or {})
    return {
        "schema_version": 1,
        "data_mode": "continuous_tracking",
        "timebase": "provider_native_timestamps",
        "fps": float(game.fps),
        "start_frame": int(game.frame[start_index]),
        "start_index": int(start_index),
        "start_timestamp": float(game.timestamp[start_index]),
        "entity_type": entity_type,
        "entity_id": entity_id,
        "team": team,
        "horizon_seconds": float(horizon_seconds),
        "times": times.tolist(),
        "actual": [_serialize_point(point) for point in actual],
        "predictions": serialized_paths,
        "empirical_ranges": ranges,
        "fit_quality": dict(forecast.fit_quality),
        "available_models": list(serialized_paths),
        "limitations": [
            "Raw predictions are not clipped for evaluation; display coordinates are clipped separately.",
            "Empirical radial ranges come from complete-match training residuals, not parametric confidence intervals.",
            "Ball forecasts can become invalid immediately after a touch.",
            *phase_limitations,
        ],
    }


def _serialize_point(point: Sequence[float]) -> dict[str, float | bool]:
    """Serialize one raw metric point with separate 120x80 display values."""
    return display_point(point)


def _comparison_target_indices(
    game: Any,
    start: int,
    checkpoints: np.ndarray,
    config: TrajectoryBaselineConfig,
) -> np.ndarray | None:
    """Resolve comparison targets from native timestamps without interpolation."""
    indices: list[int] = []
    for horizon in checkpoints:
        target_time = float(game.timestamp[start] + horizon)
        right = int(np.searchsorted(game.timestamp, target_time, side="left"))
        candidates = [value for value in (right - 1, right) if start < value < len(game.timestamp)]
        if not candidates:
            return None
        chosen = min(candidates, key=lambda value: abs(float(game.timestamp[value] - target_time)))
        if abs(float(game.timestamp[chosen] - target_time)) > config.timestamp_tolerance_frames / game.fps:
            return None
        if game.period[chosen] != game.period[start]:
            return None
        indices.append(chosen)
    return np.asarray(indices, dtype=int)


def _cap_vector(vector: np.ndarray, maximum: float) -> np.ndarray:
    """Clip a vector by Euclidean magnitude without changing direction."""
    value = np.asarray(vector, dtype=float)
    norm = float(np.linalg.norm(value))
    if norm <= maximum or norm < 1e-12:
        return value.copy()
    return value * (maximum / norm)


def _predict_ca(
    origin: np.ndarray,
    velocity: np.ndarray,
    acceleration: np.ndarray,
    horizon: float,
    max_speed: float,
) -> np.ndarray:
    """Integrate capped constant acceleration using capped terminal velocity."""
    terminal = _cap_vector(velocity + acceleration * horizon, max_speed)
    return origin + 0.5 * (velocity + terminal) * horizon


def _angle_errors(predicted: np.ndarray, actual: np.ndarray) -> np.ndarray:
    """Return angular errors for non-degenerate displacement pairs."""
    predicted_norm = np.linalg.norm(predicted, axis=1)
    actual_norm = np.linalg.norm(actual, axis=1)
    valid = (predicted_norm > 0.05) & (actual_norm > 0.05)
    if not np.any(valid):
        return np.empty(0, dtype=float)
    dot = np.sum(predicted[valid] * actual[valid], axis=1)
    cosine = dot / (predicted_norm[valid] * actual_norm[valid])
    return np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))
