"""Source-isolated, shared-horizon residual diagnostics and t0 pairing audit."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np

from .defensive_forces_phase2 import DEFENSIVE_STATES, POSITION_GROUPS

HORIZONS = (1.0, 2.0, 3.0)
SEED = 20260919
RESPONSES = ("linear", "quadratic")


def time_response(horizons: Sequence[float], name: str) -> np.ndarray:
    """Return seconds or seconds squared, without changing frozen spatial features."""
    h = np.asarray(horizons, dtype=float)
    if h.ndim != 1 or not len(h) or not np.all(np.isfinite(h)) or np.any(h < 0):
        raise ValueError("Horizons must be finite, nonnegative and one-dimensional")
    if name not in RESPONSES:
        raise ValueError("Unknown temporal response")
    return h if name == "linear" else h*h/2


def damped_acceleration_response(horizons: Sequence[float], tau: float) -> np.ndarray:
    """Integrate constant acceleration under drag; the returned unit is seconds squared."""
    if not np.isfinite(tau) or tau <= 0:
        raise ValueError("tau must be positive and finite")
    h = time_response(horizons, "linear")
    return tau*(h+tau*np.expm1(-h/tau))


def fit_temporal_cell(features: np.ndarray, residual: np.ndarray, matches: np.ndarray,
                      horizons: Sequence[float], response: str, alpha: float = 10.) -> dict[str, Any]:
    """Fit shared scalar coefficients with train-only scaling and equal-match loss."""
    f, y, m = np.asarray(features, float), np.asarray(residual, float), np.asarray(matches)
    g = time_response(horizons, response)
    if f.ndim != 3 or f.shape[-1] != 2 or y.shape != (len(f), len(g), 2) or m.shape != (len(f),):
        raise ValueError("Expected features [origin,term,2] and residual [origin,horizon,2]")
    if not len(f) or not np.isfinite(alpha) or alpha <= 0 or not np.all(np.isfinite(f)) or not np.all(np.isfinite(y)):
        raise ValueError("Fit requires finite observations and a positive penalty")
    _, inv, count = np.unique(m, return_inverse=True, return_counts=True)
    weights = len(f)/(len(count)*count[inv])
    x = (f[:, None]*g[None, :, None, None]).transpose(0, 1, 3, 2).reshape(-1, f.shape[1])
    w = np.repeat(weights/len(g), len(g)*2)
    scale = np.sqrt(np.sum(w[:, None]*x*x, axis=0)/np.sum(w))
    scale = np.where(scale > 1e-12, scale, 1.)
    z = x/scale
    coef = np.linalg.solve(z.T@(w[:, None]*z)+alpha*np.eye(f.shape[1]), z.T@(w*y.reshape(-1)))/scale
    condition = float(np.linalg.cond(z*np.sqrt(w[:, None])))
    return {"coefficients": coef.tolist(), "feature_rms": scale.tolist(), "origins": len(f),
            "matches": sorted(str(v) for v in np.unique(m)), "status": "ok",
            "rank": int(np.linalg.matrix_rank(z)), "condition_number": condition if np.isfinite(condition) else None,
            "weighted_residual_mse_m2": float(np.sum(w*(x@coef-y.reshape(-1))**2)/len(f))}


def fit_temporal_model(features: np.ndarray, residual: np.ndarray, groups: np.ndarray,
                       states: np.ndarray, matches: np.ndarray, response: str,
                       horizons: Sequence[float] = HORIZONS, alpha: float = 10.) -> dict[str, Any]:
    """Keep origin-count fallback thresholds symmetric across both temporal forms."""
    cells = {}
    for group in POSITION_GROUPS:
        for state in (None, *DEFENSIVE_STATES):
            mask = groups == group
            if state is not None:
                mask &= states == state
            key = group if state is None else f"{group}|{state}"
            if mask.sum() < (30 if state is None else 250):
                cells[key] = {"status": "insufficient", "origins": int(mask.sum())}
            else:
                cells[key] = fit_temporal_cell(features[mask], residual[mask], matches[mask], horizons, response, alpha)
    return {"response": response, "horizons": list(horizons), "ridge_alpha": alpha, "cells": cells,
            "baseline": "K_gs,b", "residual_fit": "outer_training_in_sample_fixed_baseline",
            "coefficient_units": "displacement_per_feature_per_second" if response == "linear" else "displacement_per_feature_per_second_squared"}


def predict_temporal_model(features: np.ndarray, groups: np.ndarray, states: np.ndarray,
                           model: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Return only the added displacement, including explicit zero-correction fallback."""
    output = np.zeros((len(features), len(model["horizons"]), 2))
    status = np.full(len(features), "zero_fallback", dtype=object)
    g = time_response(model["horizons"], model["response"])
    for group in np.unique(groups):
        for state in np.unique(states[groups == group]):
            mask = (groups == group) & (states == state)
            cell = model["cells"].get(f"{group}|{state}", {})
            label = "state"
            if cell.get("status") != "ok":
                cell, label = model["cells"].get(str(group), {}), "group_fallback"
            if cell.get("status") == "ok":
                field = np.einsum("nkc,k->nc", features[mask], cell["coefficients"])
                output[mask] = g[None, :, None]*field[:, None]
                status[mask] = label
    return output, status


def select_offball_pair(position: np.ndarray, ball: np.ndarray, opponents: np.ndarray,
                        opponent_ids: Sequence[str]) -> dict[str, Any]:
    """Choose at most one nearby opponent from current coordinates, never future duration."""
    p, b, others = np.asarray(position, float), np.asarray(ball, float), np.asarray(opponents, float)
    if others.shape != (len(opponent_ids), 2):
        raise ValueError("Opponent identities and coordinates must align")
    empty = {"selected_index": None, "candidate_count": 0}
    if not np.all(np.isfinite(p)) or not np.all(np.isfinite(b)):
        return empty | {"reason": "missing_origin_coordinates"}
    ball_distance = float(np.linalg.norm(p-b))
    if ball_distance <= 15:
        return empty | {"reason": "defender_near_ball"}
    distances = np.linalg.norm(others-p, axis=1)
    ball_distances = np.linalg.norm(others-b, axis=1)
    valid = np.all(np.isfinite(others), axis=1) & (distances < 5) & (ball_distances > 15)
    candidates = np.flatnonzero(valid)
    if not len(candidates):
        return empty | {"reason": "no_eligible_nearby_opponent"}
    chosen = min(candidates, key=lambda i: (float(distances[i]), str(opponent_ids[i]), int(i)))
    return {"selected_index": int(chosen), "candidate_count": len(candidates), "reason": "eligible",
            "pair_distance_m": float(distances[chosen]), "defender_ball_distance_m": ball_distance,
            "opponent_ball_distance_m": float(ball_distances[chosen])}
