"""Strictly causal kinematic null and nested interaction evaluation.

The module deliberately separates pure motion history from football context.
It fits a two-parameter kinematic correction first, then asks whether current-
frame spatial interaction terms explain additional held-out endpoint residual.
No future frame is used to estimate velocity or past acceleration.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping, Sequence

import numpy as np

from .defensive_forces import FORCE_SCALES, POSITION_GROUPS
from .defensive_forces_phase2 import (
    DEFENSIVE_STATES,
    MIN_STATE_SAMPLES,
    PHASE1_FORCE_NAMES,
    PHASE2_FORCE_NAMES,
    Phase2Samples,
    subset_samples,
)


KINEMATIC_TERM_NAMES = ("velocity_shrinkage", "past_acceleration")
INTERACTION_TERM_NAMES = tuple(PHASE2_FORCE_NAMES[1:])
SINGLE_FACTOR_MODELS = {
    f"factor_{name}": (name,) for name in INTERACTION_TERM_NAMES
}


@dataclass(frozen=True)
class StrongKinematicSamples:
    """Phase-2 rows paired with a strictly historical acceleration estimate."""

    phase2: Phase2Samples
    accelerations: np.ndarray

    @property
    def size(self) -> int:
        """Return the number of identical-row evaluation samples."""
        return self.phase2.size


def derive_causal_accelerations(
    velocities: np.ndarray,
    timestamps: np.ndarray,
    periods: np.ndarray,
    *,
    history_seconds: float = 1.0,
    max_acceleration: float = 8.0,
    min_samples: int = 3,
) -> np.ndarray:
    """Estimate acceleration from a trailing velocity window by centred OLS.

    Duplicate timestamps receive no leverage, missing observations are ignored,
    and acceleration is clipped by vector magnitude. Each estimate at time
    ``t`` uses observations in ``[t-history_seconds, t]`` only.
    """
    values = np.asarray(velocities, dtype=float)
    time = np.asarray(timestamps, dtype=float)
    period = np.asarray(periods)
    if values.ndim != 3 or values.shape[2] != 2:
        raise ValueError("velocities must have shape (frames, players, 2)")
    if time.shape != (values.shape[0],) or period.shape != time.shape:
        raise ValueError("timestamps and periods must match the frame axis")
    if history_seconds <= 0 or max_acceleration <= 0 or min_samples < 2:
        raise ValueError("Causal acceleration settings are invalid")

    output = np.full_like(values, np.nan, dtype=float)
    for period_value in np.unique(period):
        frame_indices = np.flatnonzero(period == period_value)
        if frame_indices.size < min_samples:
            continue
        period_time = time[frame_indices]
        if np.any(~np.isfinite(period_time)) or np.any(np.diff(period_time) < 0):
            raise ValueError("Timestamps must be finite and ordered within periods")
        centred = period_time - period_time[0]
        starts = np.searchsorted(
            centred, centred - history_seconds - 1e-12, side="left"
        )
        period_values = values[frame_indices]
        valid = np.all(np.isfinite(period_values), axis=2)
        weights = valid.astype(float)
        time_column = centred[:, None]

        def window_sum(array: np.ndarray) -> np.ndarray:
            prefix = np.concatenate(
                [np.zeros((1, array.shape[1])), np.cumsum(array, axis=0)], axis=0
            )
            ends = np.arange(array.shape[0]) + 1
            return prefix[ends] - prefix[starts]

        count = window_sum(weights)
        sum_t = window_sum(weights * time_column)
        sum_t2 = window_sum(weights * time_column**2)
        denominator = count * sum_t2 - sum_t**2
        eligible = (count >= min_samples) & (denominator > 1e-12)
        components: list[np.ndarray] = []
        for axis in range(2):
            filled = np.where(valid, period_values[:, :, axis], 0.0)
            sum_value = window_sum(filled)
            sum_tv = window_sum(filled * time_column)
            slope = np.full_like(denominator, np.nan)
            slope[eligible] = (
                count[eligible] * sum_tv[eligible]
                - sum_t[eligible] * sum_value[eligible]
            ) / denominator[eligible]
            components.append(slope)
        acceleration = np.stack(components, axis=2)
        magnitude = np.linalg.norm(acceleration, axis=2)
        scale = np.ones_like(magnitude)
        clipped = np.isfinite(magnitude) & (magnitude > max_acceleration)
        scale[clipped] = max_acceleration / magnitude[clipped]
        output[frame_indices] = acceleration * scale[:, :, None]
    return output


def prepare_strong_samples(
    samples: Phase2Samples,
    acceleration_grid: np.ndarray,
) -> StrongKinematicSamples:
    """Attach causal acceleration and drop only rows where it is unavailable."""
    acceleration = np.asarray(acceleration_grid, dtype=float)
    if acceleration.ndim != 3 or acceleration.shape[2] != 2:
        raise ValueError("acceleration_grid must have shape (frames, players, 2)")
    selected = acceleration[samples.frame_indices, samples.player_indices]
    valid = np.all(np.isfinite(selected), axis=1)
    return StrongKinematicSamples(subset_samples(samples, valid), selected[valid])


def concatenate_strong_samples(
    items: Sequence[StrongKinematicSamples],
) -> StrongKinematicSamples:
    """Concatenate same-horizon strong-null samples across training matches."""
    from .defensive_forces_phase2 import concatenate_samples

    if not items:
        raise ValueError("At least one sample set is required")
    return StrongKinematicSamples(
        concatenate_samples([item.phase2 for item in items]),
        np.concatenate([item.accelerations for item in items], axis=0),
    )


def subset_strong_samples(
    samples: StrongKinematicSamples,
    mask: np.ndarray,
) -> StrongKinematicSamples:
    """Return a deterministic row subset of strong-null samples."""
    selected = np.asarray(mask, dtype=bool)
    return StrongKinematicSamples(
        subset_samples(samples.phase2, selected), samples.accelerations[selected]
    )


def relabel_prediction_horizon(
    samples: StrongKinematicSamples,
    *,
    game_positions: np.ndarray,
    game_periods: np.ndarray,
    fps: float,
    horizon_seconds: float,
) -> StrongKinematicSamples:
    """Reuse anchor features while replacing only future endpoint labels.

    Spatial and kinematic features are functions of the anchor and its history,
    so they are invariant to prediction horizon. Building them once at the
    longest horizon both speeds evaluation and guarantees a common anchor set
    for the horizon-scaling diagnostic.
    """
    if fps <= 0 or horizon_seconds <= 0:
        raise ValueError("fps and horizon_seconds must be positive")
    horizon_frames = max(1, int(round(horizon_seconds * fps)))
    phase2 = samples.phase2
    target_frames = phase2.frame_indices + horizon_frames
    within = target_frames < len(game_positions)
    safe_targets = np.minimum(target_frames, len(game_positions) - 1)
    within &= game_periods[phase2.frame_indices] == game_periods[safe_targets]
    truth = game_positions[safe_targets, phase2.player_indices]
    within &= np.all(np.isfinite(truth), axis=1)
    selected = subset_strong_samples(samples, within)
    selected_truth = truth[within]
    duration = horizon_frames / fps
    updated_phase2 = replace(
        selected.phase2,
        horizon_frames=horizon_frames,
        duration_seconds=duration,
        true_positions=selected_truth,
        target_dv=(selected_truth - selected.phase2.positions) / duration
        - selected.phase2.velocities,
    )
    return StrongKinematicSamples(updated_phase2, selected.accelerations)


def kinematic_features(samples: StrongKinematicSamples) -> np.ndarray:
    """Return ``[h*v, h^2*a/2]`` vector terms for every sample."""
    duration = samples.phase2.prediction_duration
    return np.stack(
        [
            duration * samples.phase2.velocities,
            0.5 * duration**2 * samples.accelerations,
        ],
        axis=1,
    )


def endpoint_residual(samples: StrongKinematicSamples) -> np.ndarray:
    """Return ground-truth endpoint residual relative to causal CV."""
    phase2 = samples.phase2
    return (
        phase2.true_positions
        - phase2.positions
        - phase2.prediction_duration * phase2.velocities
    )


def fit_strong_model_suite(
    samples: StrongKinematicSamples,
    *,
    alpha: float = 10.0,
    min_state_samples: int = MIN_STATE_SAMPLES,
) -> dict[str, Any]:
    """Fit nested kinematic, Phase-1, Phase-2, and single-factor models."""
    target = endpoint_residual(samples)
    motion = kinematic_features(samples)
    groups = samples.phase2.groups
    kinematic_models = {
        "damping_only": _fit_group_ridge(
            motion[:, :1], target, groups, (KINEMATIC_TERM_NAMES[0],), alpha
        ),
        "shrunk_ca": _fit_group_ridge(
            motion[:, 1:], target, groups, (KINEMATIC_TERM_NAMES[1],), alpha
        ),
        "general_kinematic": _fit_group_ridge(
            motion, target, groups, KINEMATIC_TERM_NAMES, alpha
        ),
    }
    kinematic_prediction = _predict_group_ridge(
        motion, groups, kinematic_models["general_kinematic"]
    )
    interaction_target = target - kinematic_prediction
    duration = samples.phase2.prediction_duration
    phase2_features = samples.phase2.phase2_features[:, 1:] * duration
    phase1_features = samples.phase2.phase1_features[:, 1:] * duration
    interaction_models: dict[str, Any] = {
        "phase1_interaction": _fit_state_ridge(
            phase1_features,
            interaction_target,
            groups,
            samples.phase2.states,
            tuple(PHASE1_FORCE_NAMES[1:]),
            alpha,
            min_state_samples,
        ),
        "phase2_interaction": _fit_state_ridge(
            phase2_features,
            interaction_target,
            groups,
            samples.phase2.states,
            INTERACTION_TERM_NAMES,
            alpha,
            min_state_samples,
        ),
    }
    for model_name, names in SINGLE_FACTOR_MODELS.items():
        indices = [INTERACTION_TERM_NAMES.index(name) for name in names]
        interaction_models[model_name] = _fit_state_ridge(
            phase2_features[:, indices],
            interaction_target,
            groups,
            samples.phase2.states,
            names,
            alpha,
            min_state_samples,
        )
    return {
        "kinematic_models": kinematic_models,
        "interaction_models": interaction_models,
        "metadata": {
            "training_games": samples.phase2.game_id.split("+"),
            "horizon_seconds": duration,
            "ridge_alpha": alpha,
            "target": "endpoint_residual_relative_to_causal_cv_metres",
            "motion_terms": list(KINEMATIC_TERM_NAMES),
            "interaction_terms": list(INTERACTION_TERM_NAMES),
            "damping_excluded_from_interaction_block": True,
        },
    }


def predict_strong_model_suite(
    samples: StrongKinematicSamples,
    suite: Mapping[str, Any],
) -> dict[str, np.ndarray]:
    """Predict endpoints for every registered model on identical rows."""
    phase2 = samples.phase2
    duration = phase2.prediction_duration
    cv = phase2.positions + duration * phase2.velocities
    motion = kinematic_features(samples)
    residuals: dict[str, np.ndarray] = {
        "constant_velocity": np.zeros((samples.size, 2), dtype=float),
        "raw_ca": motion[:, 1].copy(),
    }
    for name in ("damping_only", "shrunk_ca", "general_kinematic"):
        residuals[name] = _predict_group_ridge(
            motion[:, :1] if name == "damping_only" else motion[:, 1:] if name == "shrunk_ca" else motion,
            phase2.groups,
            suite["kinematic_models"][name],
        )
    general = residuals["general_kinematic"]
    phase2_features = phase2.phase2_features[:, 1:] * duration
    phase1_features = phase2.phase1_features[:, 1:] * duration
    residuals["phase1_interaction"] = general + _predict_state_ridge(
        phase1_features, phase2.groups, phase2.states,
        suite["interaction_models"]["phase1_interaction"],
    )
    residuals["phase2_interaction"] = general + _predict_state_ridge(
        phase2_features, phase2.groups, phase2.states,
        suite["interaction_models"]["phase2_interaction"],
    )
    for model_name, names in SINGLE_FACTOR_MODELS.items():
        indices = [INTERACTION_TERM_NAMES.index(name) for name in names]
        residuals[model_name] = general + _predict_state_ridge(
            phase2_features[:, indices], phase2.groups, phase2.states,
            suite["interaction_models"][model_name],
        )
    return {name: cv + correction for name, correction in residuals.items()}


def evaluate_strong_model_suite(
    samples: StrongKinematicSamples,
    suite: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return endpoint and directional residual metrics on identical rows."""
    predictions = predict_strong_model_suite(samples, suite)
    truth = samples.phase2.true_positions
    baseline_error = np.linalg.norm(
        predictions["general_kinematic"] - truth, axis=1
    )
    baseline_rmse = float(np.sqrt(np.mean(baseline_error**2)))
    rows: list[dict[str, Any]] = []
    for model_name, prediction in predictions.items():
        error_vector = prediction - truth
        error = np.linalg.norm(error_vector, axis=1)
        tangent, normal = decompose_error_by_velocity(
            error_vector, samples.phase2.velocities
        )
        rmse = float(np.sqrt(np.mean(error**2)))
        rows.append(
            {
                "game_id": samples.phase2.game_id,
                "horizon_seconds": round(samples.phase2.prediction_duration, 3),
                "model": model_name,
                "sample_count": samples.size,
                "position_rmse": round(rmse, 6),
                "position_mae": round(float(np.mean(error)), 6),
                "tangential_rmse": round(float(np.sqrt(np.mean(tangent**2))), 6),
                "normal_rmse": round(float(np.sqrt(np.mean(normal**2))), 6),
                "improvement_vs_general_kinematic": round(
                    (baseline_rmse - rmse) / baseline_rmse, 6
                ) if baseline_rmse > 0 else None,
            }
        )
    return rows


def decompose_error_by_velocity(
    error_vectors: np.ndarray,
    velocities: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Project endpoint errors onto causal velocity tangent and normal axes."""
    error = np.asarray(error_vectors, dtype=float)
    velocity = np.asarray(velocities, dtype=float)
    speed = np.linalg.norm(velocity, axis=1)
    tangent_axis = np.zeros_like(velocity)
    moving = speed > 1e-6
    tangent_axis[moving] = velocity[moving] / speed[moving, None]
    tangent_axis[~moving] = np.array([1.0, 0.0])
    normal_axis = np.stack([-tangent_axis[:, 1], tangent_axis[:, 0]], axis=1)
    return (
        np.sum(error * tangent_axis, axis=1),
        np.sum(error * normal_axis, axis=1),
    )


def model_coefficient_rows(
    fold: str,
    source: str,
    suite: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Flatten all learned raw coefficients with explicit model provenance."""
    rows: list[dict[str, Any]] = []
    for family in ("kinematic_models", "interaction_models"):
        for model_name, model in suite[family].items():
            for level in ("group_coefficients", "state_coefficients"):
                for key, values in (model.get(level) or {}).items():
                    for term, value in zip(model["feature_names"], values):
                        rows.append(
                            {
                                "source": source,
                                "fold": fold,
                                "horizon_seconds": suite["metadata"]["horizon_seconds"],
                                "family": family,
                                "model": model_name,
                                "level": level,
                                "group_state": key,
                                "term": term,
                                "coefficient": float(value),
                            }
                        )
    return rows


def collinearity_diagnostics(
    samples: StrongKinematicSamples,
) -> list[dict[str, Any]]:
    """Report condition numbers and pairwise feature relationships on training rows."""
    duration = samples.phase2.prediction_duration
    names = KINEMATIC_TERM_NAMES + INTERACTION_TERM_NAMES
    features = np.concatenate(
        [kinematic_features(samples), samples.phase2.phase2_features[:, 1:] * duration],
        axis=1,
    )
    design = np.concatenate([features[:, :, 0], features[:, :, 1]], axis=0)
    rms = np.sqrt(np.mean(design**2, axis=0))
    valid = rms > 1e-12
    standardized = design[:, valid] / rms[valid]
    singular = np.linalg.svd(standardized, compute_uv=False)
    condition = float(singular[0] / singular[-1]) if singular[-1] > 1e-12 else float("inf")
    rows: list[dict[str, Any]] = [
        {
            "diagnostic": "condition_number",
            "term_a": "all",
            "term_b": "all",
            "value": condition,
            "sample_count": samples.size,
        }
    ]
    for left in range(len(names)):
        for right in range(left + 1, len(names)):
            left_flat = features[:, left].reshape(-1)
            right_flat = features[:, right].reshape(-1)
            correlation = float(np.corrcoef(left_flat, right_flat)[0, 1])
            dot = np.sum(features[:, left] * features[:, right], axis=1)
            denominator = np.linalg.norm(features[:, left], axis=1) * np.linalg.norm(
                features[:, right], axis=1
            )
            eligible = denominator > 1e-12
            cosine = float(np.mean(dot[eligible] / denominator[eligible])) if np.any(eligible) else None
            rows.extend(
                [
                    {
                        "diagnostic": "pearson_component_correlation",
                        "term_a": names[left],
                        "term_b": names[right],
                        "value": correlation,
                        "sample_count": samples.size,
                    },
                    {
                        "diagnostic": "mean_vector_cosine",
                        "term_a": names[left],
                        "term_b": names[right],
                        "value": cosine,
                        "sample_count": int(np.sum(eligible)),
                    },
                ]
            )
    return rows


def radial_profile_rows(
    samples: StrongKinematicSamples,
    suite: Mapping[str, Any],
    bins: Sequence[float],
) -> list[dict[str, Any]]:
    """Estimate a non-parametric nearest-opponent residual profile by distance."""
    features = samples.phase2.nearest_opponent_features
    magnitude = np.linalg.norm(features, axis=1)
    inverse_magnitude = np.zeros_like(magnitude)
    np.divide(
        1.0,
        magnitude,
        out=inverse_magnitude,
        where=magnitude > 1e-12,
    )
    distance = np.where(
        magnitude > 1e-12,
        FORCE_SCALES["opponent"] * (inverse_magnitude - 1.0),
        np.inf,
    )
    direction = np.divide(
        features,
        magnitude[:, None],
        out=np.zeros_like(features),
        where=magnitude[:, None] > 1e-12,
    )
    truth = endpoint_residual(samples)
    motion = _predict_group_ridge(
        kinematic_features(samples), samples.phase2.groups,
        suite["kinematic_models"]["general_kinematic"],
    )
    projection = np.sum((truth - motion) * direction, axis=1)
    rows: list[dict[str, Any]] = []
    for lower, upper in zip(bins[:-1], bins[1:]):
        mask = (distance >= lower) & (distance < upper)
        rows.append(
            {
                "distance_lower_metres": float(lower),
                "distance_upper_metres": (
                    "infinity" if upper >= 1.0e8 else float(upper)
                ),
                "sample_count": int(np.sum(mask)),
                "mean_radial_residual_metres": (
                    float(np.mean(projection[mask])) if np.any(mask) else None
                ),
                "median_radial_residual_metres": (
                    float(np.median(projection[mask])) if np.any(mask) else None
                ),
            }
        )
    return rows


def thin_by_anchor_frame(
    samples: StrongKinematicSamples,
    stride: int,
) -> StrongKinematicSamples:
    """Keep every ``stride``-th unique anchor without thinning its history."""
    if stride < 1:
        raise ValueError("stride must be at least one")
    if stride == 1 or samples.size == 0:
        return samples
    unique_frames = np.unique(samples.phase2.frame_indices)
    retained = unique_frames[::stride]
    return subset_strong_samples(
        samples, np.isin(samples.phase2.frame_indices, retained)
    )


def shifted_correction_permutation(
    samples: StrongKinematicSamples,
    kinematic_prediction: np.ndarray,
    full_prediction: np.ndarray,
    *,
    periods_by_frame: np.ndarray,
    timestamps_by_frame: np.ndarray,
    replicates: int,
    minimum_shift_seconds: float,
    seed: int,
) -> dict[str, Any]:
    """Test temporal alignment by circularly shifting fitted corrections.

    The same shift is used for all eligible rows of a player-period sequence,
    preserving each fitted correction's temporal smoothness. This is a cheaper
    *fitted-correction* null, not the preregistered raw attacking-environment
    permutation; callers must retain ``strict_protocol_compliant=False``.
    """
    if replicates < 1 or minimum_shift_seconds <= 0:
        raise ValueError("Permutation settings are invalid")
    phase2 = samples.phase2
    truth = phase2.true_positions
    base_error = np.linalg.norm(kinematic_prediction - truth, axis=1)
    full_error = np.linalg.norm(full_prediction - truth, axis=1)
    base_rmse = float(np.sqrt(np.mean(base_error**2)))
    observed_rmse = float(np.sqrt(np.mean(full_error**2)))
    observed = (base_rmse - observed_rmse) / base_rmse if base_rmse else 0.0
    correction = full_prediction - kinematic_prediction
    period = periods_by_frame[phase2.frame_indices]
    timestamp = timestamps_by_frame[phase2.frame_indices]
    sequences: list[np.ndarray] = []
    for player_id in np.unique(phase2.player_ids):
        for period_value in np.unique(period):
            indices = np.flatnonzero(
                (phase2.player_ids == player_id) & (period == period_value)
            )
            if indices.size > 1:
                indices = indices[np.argsort(timestamp[indices], kind="stable")]
                sequences.append(indices)
    rng = np.random.default_rng(seed)
    null_effects = np.zeros(replicates, dtype=float)
    for replicate in range(replicates):
        permuted = np.zeros_like(correction)
        assigned = np.zeros(samples.size, dtype=bool)
        for indices in sequences:
            local_time = timestamp[indices]
            candidate = np.flatnonzero(
                np.abs(local_time - local_time[0]) >= minimum_shift_seconds
            )
            minimum_rows = int(candidate[0]) if candidate.size else max(1, len(indices) // 3)
            if len(indices) <= 2 * minimum_rows:
                shift = max(1, len(indices) // 2)
            else:
                shift = int(rng.integers(minimum_rows, len(indices) - minimum_rows + 1))
            permuted[indices] = np.roll(correction[indices], shift, axis=0)
            assigned[indices] = True
        permuted[~assigned] = correction[~assigned]
        error = np.linalg.norm(kinematic_prediction + permuted - truth, axis=1)
        rmse = float(np.sqrt(np.mean(error**2)))
        null_effects[replicate] = (base_rmse - rmse) / base_rmse if base_rmse else 0.0
    percentile = float(np.quantile(null_effects, 0.95))
    p_value = float((1 + np.sum(null_effects >= observed)) / (replicates + 1))
    return {
        "observed_improvement": observed,
        "null_mean": float(np.mean(null_effects)),
        "null_p95": percentile,
        "permutation_p_value": p_value,
        "replicates": replicates,
        "minimum_shift_seconds": minimum_shift_seconds,
        "observed_exceeds_null_p95": bool(observed > percentile),
        "permutation_unit": "fitted_interaction_correction_by_player_period",
        "strict_protocol_compliant": False,
        "gate_status": "pending_raw_environment_permutation",
    }


def _fit_group_ridge(
    features: np.ndarray,
    target: np.ndarray,
    groups: np.ndarray,
    feature_names: Sequence[str],
    alpha: float,
) -> dict[str, Any]:
    models: dict[str, list[float]] = {}
    scales: dict[str, list[float]] = {}
    for group in POSITION_GROUPS:
        mask = groups == group
        if np.sum(mask) < 30:
            continue
        coefficients, feature_scale = _ridge_scaled(features[mask], target[mask], alpha)
        models[group] = coefficients.tolist()
        scales[group] = feature_scale.tolist()
    return {
        "feature_names": list(feature_names),
        "group_coefficients": models,
        "feature_rms": scales,
        "alpha": alpha,
    }


def _predict_group_ridge(
    features: np.ndarray,
    groups: np.ndarray,
    model: Mapping[str, Any],
) -> np.ndarray:
    output = np.zeros((features.shape[0], 2), dtype=float)
    for group, coefficients in (model.get("group_coefficients") or {}).items():
        mask = groups == group
        if np.any(mask):
            output[mask] = np.sum(
                features[mask] * np.asarray(coefficients)[:, None], axis=1
            )
    return output


def _fit_state_ridge(
    features: np.ndarray,
    target: np.ndarray,
    groups: np.ndarray,
    states: np.ndarray,
    feature_names: Sequence[str],
    alpha: float,
    min_state_samples: int,
) -> dict[str, Any]:
    base = _fit_group_ridge(features, target, groups, feature_names, alpha)
    state_coefficients: dict[str, list[float]] = {}
    state_scales: dict[str, list[float]] = {}
    fallbacks: list[dict[str, Any]] = []
    for group in POSITION_GROUPS:
        for state in DEFENSIVE_STATES:
            mask = (groups == group) & (states == state)
            key = f"{group}|{state}"
            if np.sum(mask) < min_state_samples:
                fallbacks.append({"group_state": key, "sample_count": int(np.sum(mask))})
                continue
            coefficients, scale = _ridge_scaled(features[mask], target[mask], alpha)
            state_coefficients[key] = coefficients.tolist()
            state_scales[key] = scale.tolist()
    return {
        **base,
        "state_coefficients": state_coefficients,
        "state_feature_rms": state_scales,
        "fallbacks": fallbacks,
        "state_gated": True,
    }


def _predict_state_ridge(
    features: np.ndarray,
    groups: np.ndarray,
    states: np.ndarray,
    model: Mapping[str, Any],
) -> np.ndarray:
    output = np.zeros((features.shape[0], 2), dtype=float)
    group_models = model.get("group_coefficients") or {}
    state_models = model.get("state_coefficients") or {}
    for group, values in group_models.items():
        mask = groups == group
        if np.any(mask):
            output[mask] = np.sum(
                features[mask] * np.asarray(values)[:, None], axis=1
            )
    for key, values in state_models.items():
        group, state = key.split("|", 1)
        mask = (groups == group) & (states == state)
        if np.any(mask):
            output[mask] = np.sum(
                features[mask] * np.asarray(values)[:, None], axis=1
            )
    return output


def _ridge_scaled(
    features: np.ndarray,
    target: np.ndarray,
    alpha: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Fit scalar vector-term coefficients after train-only RMS scaling."""
    terms = features.shape[1]
    design = np.concatenate([features[:, :, 0], features[:, :, 1]], axis=0)
    response = np.concatenate([target[:, 0], target[:, 1]], axis=0)
    scale = np.sqrt(np.mean(design**2, axis=0))
    scale = np.where(scale > 1e-12, scale, 1.0)
    standardized = design / scale
    gram = standardized.T @ standardized + alpha * np.eye(terms)
    scaled_coefficients = np.linalg.solve(gram, standardized.T @ response)
    return scaled_coefficients / scale, scale
