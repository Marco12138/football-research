"""Additive cross-fitted residual construction; never change the outer null model."""

from __future__ import annotations

from typing import Any, Callable

import numpy as np

from .temporal_response import HORIZONS, fit_temporal_model, predict_temporal_model

MODES = ("in_sample", "leave_half_out", "leave_match_out")


def inner_splits(matches: np.ndarray, periods: np.ndarray, mode: str) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Build disjoint native-period folds, with exactly one held-out prediction per row."""
    m, p = np.asarray(matches), np.asarray(periods)
    if m.ndim != 1 or p.shape != m.shape or not len(m) or mode not in MODES[1:]:
        raise ValueError("Invalid grouped cross-fitting request")
    labels = m.astype(str) if mode == "leave_match_out" else np.array([f"{a}|{int(b)}" for a, b in zip(m, p)])
    folds = []
    coverage = np.zeros(len(m), int)
    for label in sorted(np.unique(labels)):
        held = labels == label
        train = ~held
        if not train.any():
            raise ValueError("Inner fitting requires at least two independent blocks")
        folds.append((str(label), train, held))
        coverage += held
    if not np.all(coverage == 1):
        raise ValueError("Every residual must have exactly one fold-excluded null prediction")
    return folds


def cross_fit(matches: np.ndarray, periods: np.ndarray, mode: str,
              fit_predict: Callable[[np.ndarray, np.ndarray, str], np.ndarray], shape: tuple[int, ...]) -> np.ndarray:
    """Assign inner predictions without admitting the held rows into the fitter."""
    result = np.full(shape, np.nan)
    if shape[0] != len(matches):
        raise ValueError("Cross-fitting shape does not match membership")
    for name, train, held in inner_splits(matches, periods, mode):
        values = fit_predict(train, held, name)
        if values.shape != result[held].shape or not np.all(np.isfinite(values)):
            raise ValueError(f"Invalid inner prediction: {name}")
        result[held] = values
    return result


def fit_independent(features: np.ndarray, residual: np.ndarray, groups: np.ndarray,
                    states: np.ndarray, matches: np.ndarray) -> dict[str, Any]:
    """Fit each horizon with the same match weighting, RMS scaling and cell fallbacks."""
    return {"response": "per_horizon", "horizons": list(HORIZONS),
            "models": [fit_temporal_model(features, residual[:, j:j+1], groups, states, matches,
                                          "linear", horizons=(1.,)) for j in range(len(HORIZONS))]}


def predict_independent(features: np.ndarray, groups: np.ndarray, states: np.ndarray,
                        model: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Return native-metre displacements, not coefficient-space angular comparisons."""
    outputs = [predict_temporal_model(features, groups, states, item) for item in model["models"]]
    return np.concatenate([v[0] for v in outputs], axis=1), np.stack([v[1] for v in outputs], axis=1)


def correction_alignment(first: np.ndarray, second: np.ndarray, threshold: float = .01) -> dict[str, Any]:
    """Report correction-vector direction only where both changes exceed one centimetre."""
    a, b = np.asarray(first, float), np.asarray(second, float)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 2 or not np.all(np.isfinite(a)) or not np.all(np.isfinite(b)):
        raise ValueError("Corrections must be finite paired two-dimensional displacements")
    n1, n2 = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    valid = (n1 >= threshold) & (n2 >= threshold)
    result = {"sample_count": len(a), "included": int(valid.sum()), "excluded": int((~valid).sum()),
              "coverage": float(valid.mean()) if len(a) else None,
              "first_rms_m": float(np.sqrt(np.mean(n1*n1))) if len(a) else None,
              "second_rms_m": float(np.sqrt(np.mean(n2*n2))) if len(a) else None,
              "status": "ok" if valid.any() else "insufficient", "threshold_m": threshold,
              "mean_cosine": None, "median_angle_degrees": None, "median_norm_ratio": None}
    if valid.any():
        cosine = np.clip(np.sum(a[valid]*b[valid], axis=1)/(n1[valid]*n2[valid]), -1, 1)
        result.update(mean_cosine=float(cosine.mean()), median_angle_degrees=float(np.median(np.degrees(np.arccos(cosine)))),
                      median_norm_ratio=float(np.median(n2[valid]/n1[valid])))
    return result
