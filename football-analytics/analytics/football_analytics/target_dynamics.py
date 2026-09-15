"""Exploratory frozen-target dynamics, independent of deployed Phase 2 models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import minimize

from .defensive_forces_phase2 import DEFENSIVE_STATES, POSITION_GROUPS, ROLE_DEPTH, phase2_force_features


@dataclass(frozen=True)
class TargetDynamicsConfig:
    """Predeclared bounds and fitting settings; none are selected on holdouts."""

    horizons: tuple[float, ...] = (1., 2., 3.)
    starts: tuple[tuple[float, float], ...] = ((0., 0.), (.2, .02), (.8, .1), (2., .5))
    gamma_max: float = 4.
    kappa_max: float = 2.
    min_group: int = 30
    min_state: int = 250
    max_iterations: int = 200
    tolerance: float = 1e-10
    seed: int = 20260915


ANCHOR_NAMES = ("formation", "ball", "threat_opponent")
MODEL_ANCHORS = {"region": (0,), "ball_only": (1,), "opponent_only": (2,), "multi_anchor": (0, 1, 2)}


def transition(horizon: np.ndarray | float, gamma: float, kappa: float) -> tuple[np.ndarray, np.ndarray]:
    """Return exact frozen-target position coefficients in seconds, without clipping.

    x(t+h) = target + c(h)*(x(t)-target) + d(h)*v(t).
    Stable closed forms include free CV and critical damping.
    """
    h = np.asarray(horizon, dtype=float)
    if not np.all(np.isfinite(h)) or np.any(h < 0) or not np.isfinite(gamma+kappa) or min(gamma, kappa) < 0:
        raise ValueError("Finite nonnegative time, damping and stiffness required")
    half = gamma/2
    delta = half*half-kappa
    if abs(delta) < 1e-12:
        c, d = np.exp(-half*h)*(1+half*h), np.exp(-half*h)*h
    elif delta > 0:
        q = np.sqrt(delta)
        ep, em = np.exp((-half+q)*h), np.exp((-half-q)*h)
        d = (ep-em)/(2*q)
        c = (ep+em)/2+half*d
    else:
        q = np.sqrt(-delta)
        d = np.exp(-half*h)*np.sin(q*h)/q
        c = np.exp(-half*h)*np.cos(q*h)+half*d
    return c, d


def frozen_prediction(position: np.ndarray, velocity: np.ndarray, target: np.ndarray,
                      horizons: np.ndarray, gamma: float, kappa: float) -> np.ndarray:
    """Predict all horizons from initial state only; no future context is accepted."""
    c, d = transition(horizons, gamma, kappa)
    return target[:, None, :] + c[None, :, None]*(position-target)[:, None, :] + d[None, :, None]*velocity[:, None, :]


def scene_anchors(position: np.ndarray, velocity: np.ndarray, group: str,
                  teammates: np.ndarray, opponents: np.ndarray, ball: np.ndarray,
                  goal_x: float, scales: dict[str, float]) -> np.ndarray:
    """Build nonredundant anchors from one observed scene, reusing Phase 2 ranking."""
    mates = teammates[np.all(np.isfinite(teammates), axis=1)]
    opp = opponents[np.all(np.isfinite(opponents), axis=1)]
    result = phase2_force_features(position, velocity, group, mates, opp, ball, goal_x, scales)
    if result is None or not len(mates):
        raise ValueError("Incomplete anchor scene")
    depth = ROLE_DEPTH.get(group, .42)
    formation = np.array([depth*105 if goal_x == 0 else (1-depth)*105, np.median(mates[:, 1])])
    opponent = opp[result[1]["top_opponent_indices"][0]]
    return np.stack((formation, ball, opponent))


def equal_match_weights(matches: np.ndarray) -> np.ndarray:
    """Weight matches equally regardless of their number of eligible anchors."""
    _, labels, counts = np.unique(matches, return_inverse=True, return_counts=True)
    return 1./(len(counts)*counts[labels])


def fit_cell(position: np.ndarray, velocity: np.ndarray, anchors: np.ndarray,
             truth: np.ndarray, matches: np.ndarray, anchor_indices: tuple[int, ...],
             config: TargetDynamicsConfig) -> dict[str, Any]:
    """Fit shared multi-horizon parameters using small exact sufficient statistics."""
    selected = anchors[:, anchor_indices, :]
    design = np.concatenate((position[:, None], velocity[:, None], selected), axis=1)
    row_weights = equal_match_weights(matches)
    gram = np.einsum("n,nic,njc->ij", row_weights, design, design)
    cross = np.einsum("n,nic,nhc->hi", row_weights, design, truth)
    yy = np.einsum("n,nhc,nhc->h", row_weights, truth, truth)
    count = len(anchor_indices)

    def objective(parameters: np.ndarray) -> float:
        """Compute equal-match, equal-horizon two-dimensional MSE."""
        c, d = transition(config.horizons, *parameters[:2])
        coefficients = np.column_stack((c, d, (1-c)[:, None]*parameters[None, 2:]))
        loss = np.einsum("hi,ij,hj->h", coefficients, gram, coefficients)-2*np.sum(coefficients*cross, axis=1)+yy
        return float(np.mean(loss))

    def simplex(parameters: np.ndarray) -> float:
        """Enforce a unit-sum convex target without interpreting weights as attention."""
        return float(parameters[2:].sum()-1)

    trials = []
    for gamma, kappa in config.starts:
        initial = np.array([gamma, kappa]+[1/count]*count)
        fit = minimize(objective, initial, method="SLSQP",
                       bounds=[(0., config.gamma_max), (0., config.kappa_max)]+[(0., 1.)]*count,
                       constraints={"type": "eq", "fun": simplex},
                       options={"ftol": config.tolerance, "maxiter": config.max_iterations})
        valid = bool(fit.success and np.isfinite(fit.fun) and abs(simplex(fit.x)) < 1e-6)
        trials.append({"start": [gamma, kappa], "success": valid, "message": str(fit.message),
                       "loss": float(fit.fun) if np.isfinite(fit.fun) else None, "parameters": fit.x.tolist()})
    winners = [r for r in trials if r["success"]]
    if not winners:
        return {"status": "optimization_failed", "sample_count": len(position), "trials": trials}
    winner = min(winners, key=lambda r: r["loss"])
    gamma, kappa, *weights = winner["parameters"]
    contrasts = (selected[:, 1:]-selected[:, :1]).transpose(0, 2, 1).reshape(-1, count-1) if count > 1 else np.empty((0, 0))
    singular = np.linalg.svd(contrasts, compute_uv=False) if count > 1 else np.array([])
    condition = float(singular[0]/singular[-1]) if len(singular) and singular[-1] > 1e-10 else None
    return {"status": "ok", "sample_count": len(position), "training_matches": sorted(set(matches.tolist())),
            "gamma": gamma, "kappa": kappa, "weights": weights, "anchor_indices": list(anchor_indices),
            "training_mse": winner["loss"], "trials": trials,
            "anchor_rank": int(np.linalg.matrix_rank(contrasts)) if count > 1 else 0,
            "anchor_condition_number": condition,
            "weight_identification": "not_applicable" if count == 1 else "diagnostic_only_not_proven"}


def fit_target_model(position: np.ndarray, velocity: np.ndarray, anchors: np.ndarray,
                     truth: np.ndarray, groups: np.ndarray, states: np.ndarray,
                     matches: np.ndarray, model: str,
                     config: TargetDynamicsConfig | None = None) -> dict[str, Any]:
    """Fit group/state models with fixed fallback rules using training matches only."""
    config = config or TargetDynamicsConfig()
    if model not in MODEL_ANCHORS or len(position) == 0:
        raise ValueError("Unknown model or empty training data")
    if truth.shape != (len(position), len(config.horizons), 2):
        raise ValueError("All configured horizon targets are required")
    if not all(np.all(np.isfinite(v)) for v in (position, velocity, anchors, truth)):
        raise ValueError("Nonfinite training arrays")
    output: dict[str, Any] = {"model": model, "horizons": list(config.horizons), "cells": {}, "fallbacks": []}
    for group in POSITION_GROUPS:
        for state in (None, *DEFENSIVE_STATES):
            mask = groups == group
            if state is not None:
                mask &= states == state
            key = group if state is None else f"{group}|{state}"
            minimum = config.min_group if state is None else config.min_state
            if mask.sum() < minimum:
                output["fallbacks"].append({"cell": key, "rows": int(mask.sum()), "reason": "insufficient"})
                continue
            fit = fit_cell(position[mask], velocity[mask], anchors[mask], truth[mask], matches[mask], MODEL_ANCHORS[model], config)
            output["cells"][key] = fit
            if fit["status"] != "ok":
                output["fallbacks"].append({"cell": key, "rows": int(mask.sum()), "reason": fit["status"]})
    return output


def predict_target_model(position: np.ndarray, velocity: np.ndarray, anchors: np.ndarray,
                         groups: np.ndarray, states: np.ndarray, model: dict[str, Any],
                         horizons: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Predict without future targets; unresolved groups remain unavailable, never guessed."""
    h = np.asarray(model["horizons"] if horizons is None else horizons)
    output = np.full((len(position), len(h), 2), np.nan)
    status = np.full(len(position), "unavailable", dtype=object)
    for group in POSITION_GROUPS:
        for state in DEFENSIVE_STATES:
            mask = (groups == group) & (states == state)
            key = f"{group}|{state}"
            cell = model["cells"].get(key, {})
            fallback = cell.get("status") != "ok"
            if fallback:
                cell = model["cells"].get(group, {})
            if not mask.any() or cell.get("status") != "ok":
                continue
            target = np.einsum("nkc,k->nc", anchors[mask][:, cell["anchor_indices"]], cell["weights"])
            output[mask] = frozen_prediction(position[mask], velocity[mask], target, h, cell["gamma"], cell["kappa"])
            status[mask] = "group_fallback" if fallback else "group_state"
    return output, status
