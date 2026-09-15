"""Additive A/B/C/D and clean intercept E comparisons; frozen models stay untouched."""

from __future__ import annotations

from typing import Any

import numpy as np

from . import strong_kinematic_null as skn
from .defensive_forces_phase2 import DEFENSIVE_STATES, POSITION_GROUPS


def intercept_features(samples: skn.StrongKinematicSamples, signs: np.ndarray) -> np.ndarray:
    """Append longitudinal/lateral unit vectors oriented toward each defended goal."""
    signs = np.asarray(signs)
    if signs.shape != (samples.size,) or not np.all(np.isin(signs, [-1, 1])):
        raise ValueError("Every evaluated player needs a verified goal direction")
    axes = signs[:, None, None]*np.broadcast_to(np.eye(2), (samples.size, 2, 2))
    return np.concatenate((skn.kinematic_features(samples), axes), axis=1)


def fit_intercept_null(samples: skn.StrongKinematicSamples, signs: np.ndarray,
                       alpha: float = 10., min_state: int = 250) -> dict[str, Any]:
    """Jointly fit train-only motion slopes and unpenalized directional intercepts."""
    features, response = intercept_features(samples, signs), skn.endpoint_residual(samples)
    p = samples.phase2
    model: dict[str, Any] = {"feature_names": [*skn.KINEMATIC_TERM_NAMES, "goal_intercept", "lateral_intercept"],
                             "group_coefficients": {}, "state_coefficients": {}, "fallbacks": [], "diagnostics": [], "alpha": alpha}
    for group in POSITION_GROUPS:
        for state in (None, *DEFENSIVE_STATES):
            mask = p.groups == group
            if state is not None:
                mask &= p.states == state
            key = group if state is None else f"{group}|{state}"
            if mask.sum() < (30 if state is None else min_state):
                model["fallbacks"].append({"cell": key, "sample_count": int(mask.sum())})
                continue
            x = np.concatenate((features[mask, :, 0], features[mask, :, 1]))
            y = np.concatenate((response[mask, 0], response[mask, 1]))
            scale = np.sqrt(np.mean(x*x, axis=0))
            scale = np.where(scale > 1e-12, scale, 1.)
            z = x/scale
            coef = np.linalg.solve(z.T@z+alpha*np.diag([1., 1., 0., 0.]), z.T@y)/scale
            field = "group_coefficients" if state is None else "state_coefficients"
            model[field][key] = coef.tolist()
            condition = float(np.linalg.cond(z))
            model["diagnostics"].append({"cell": key, "rows": int(mask.sum()), "rank": int(np.linalg.matrix_rank(z)),
                                          "condition_number": condition if np.isfinite(condition) else None})
    return model


def predict_intercept_null(samples: skn.StrongKinematicSamples, signs: np.ndarray, model: dict[str, Any]) -> np.ndarray:
    """Apply the joint fit in native metric coordinates without clipping endpoints."""
    p = samples.phase2
    return p.positions+p.prediction_duration*p.velocities+skn._predict_state_ridge(intercept_features(samples, signs), p.groups, p.states, model)


def fit_closeout(train: skn.StrongKinematicSamples, train_signs: np.ndarray,
                 test: skn.StrongKinematicSamples, test_signs: np.ndarray) -> dict[str, Any]:
    """Evaluate all comparisons on identical rows, refitting each residual arm."""
    tp, vp = train.phase2, test.phase2
    motion, target = skn.kinematic_features(train), skn.endpoint_residual(train)
    group = skn._fit_group_ridge(motion, target, tp.groups, skn.KINEMATIC_TERM_NAMES, 10.)
    state = skn._fit_state_ridge(motion, target, tp.groups, tp.states, skn.KINEMATIC_TERM_NAMES, 10., 250)
    intercept = fit_intercept_null(train, train_signs)
    models = {"g": group, "gs": state, "gsb": intercept}
    predictions, corrections, fits = {}, {}, {}
    for name, null in models.items():
        if name == "gsb":
            train_base = predict_intercept_null(train, train_signs, null)
            test_base = predict_intercept_null(test, test_signs, null)
        else:
            def apply(samples: skn.StrongKinematicSamples) -> np.ndarray:
                """Apply one explicitly named historical/state-conditioned model."""
                p = samples.phase2
                if name == "g":
                    error = skn._predict_group_ridge(skn.kinematic_features(samples), p.groups, null)
                else:
                    error = skn._predict_state_ridge(skn.kinematic_features(samples), p.groups, p.states, null)
                return p.positions+p.prediction_duration*p.velocities+error
            train_base, test_base = apply(train), apply(test)
        interaction = skn._fit_state_ridge(tp.phase2_features[:, 1:]*tp.prediction_duration,
                                          tp.true_positions-train_base, tp.groups, tp.states,
                                          skn.INTERACTION_TERM_NAMES, 10., 250)
        correction = skn._predict_state_ridge(vp.phase2_features[:, 1:]*vp.prediction_duration, vp.groups, vp.states, interaction)
        predictions[name], corrections[name] = test_base, correction
        fits[name] = {"null": null, "interaction": interaction}
    return {"fits": fits, "comparisons": {
        "A": (predictions["g"], predictions["g"]+corrections["g"]),
        "B": (predictions["gs"], predictions["g"]+corrections["g"]),
        "C": (predictions["gs"], predictions["gs"]+corrections["gs"]),
        "D": (predictions["gs"], predictions["gs"]+corrections["g"]),
        "E": (predictions["gsb"], predictions["gsb"]+corrections["gsb"]),
    }}
