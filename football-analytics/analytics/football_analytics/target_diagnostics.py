"""Additive exploratory diagnostics; never change the deployed target model."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from scipy.optimize import minimize

from .defensive_forces import derive_causal_velocities
from .defensive_forces_phase2 import DEFENSIVE_STATES, POSITION_GROUPS
from .target_dynamics import TargetDynamicsConfig, equal_match_weights, frozen_prediction, transition

SEED = 20260916
HORIZONS = np.array([1., 2., 3.])


def simplex_grid(divisions: int = 4) -> np.ndarray:
    """Return a deterministic feasible grid including all three vertices."""
    if divisions < 1:
        raise ValueError("Positive divisions required")
    return np.array([(a, b, divisions-a-b) for a in range(divisions+1)
                     for b in range(divisions-a+1)], dtype=float)/divisions


def fit_diagnostic_cell(position: np.ndarray, velocity: np.ndarray, anchors: np.ndarray,
                        truth: np.ndarray, matches: np.ndarray, config: TargetDynamicsConfig,
                        horizon_weights: np.ndarray | None = None,
                        fixed_weights: np.ndarray | None = None) -> dict[str, Any]:
    """Fit sufficient-statistic loss with train-only horizon scales or fixed simplex weights."""
    count = anchors.shape[1]
    hweights = np.ones(len(config.horizons)) if horizon_weights is None else np.asarray(horizon_weights)
    if hweights.shape != (len(config.horizons),) or not np.all(np.isfinite(hweights)) or np.any(hweights <= 0):
        raise ValueError("Positive finite horizon weights required")
    if truth.shape != (len(position), len(config.horizons), 2):
        raise ValueError("Horizon labels do not match")
    if fixed_weights is not None:
        fixed_weights = np.asarray(fixed_weights, dtype=float)
        if fixed_weights.shape != (count,) or np.any(fixed_weights < 0) or not np.isclose(fixed_weights.sum(), 1):
            raise ValueError("Weights must lie on the simplex")
    arrays = (position, velocity, anchors, truth)
    if not len(position) or not all(np.all(np.isfinite(x)) for x in arrays):
        raise ValueError("Finite nonempty training data required")
    design = np.concatenate((position[:, None], velocity[:, None], anchors), axis=1)
    rw = equal_match_weights(matches)
    gram = np.einsum("n,nic,njc->ij", rw, design, design)
    cross = np.einsum("n,nic,nhc->hi", rw, design, truth)
    yy = np.einsum("n,nhc,nhc->h", rw, truth, truth)

    def objective(parameters: np.ndarray) -> float:
        """Evaluate the same metric loss without reading any held-out outcome."""
        c, d = transition(config.horizons, *parameters[:2])
        w = fixed_weights if fixed_weights is not None else parameters[2:]
        coefficients = np.column_stack((c, d, (1-c)[:, None]*w[None]))
        loss = np.einsum("hi,ij,hj->h", coefficients, gram, coefficients)-2*np.sum(coefficients*cross, axis=1)+yy
        return float(np.mean(hweights*loss))

    def simplex(parameters: np.ndarray) -> float:
        """Keep free anchor weights nonnegative and unit-sum."""
        return float(parameters[2:].sum()-1)

    trials = []
    for g, k in config.starts:
        free = fixed_weights is None
        result = minimize(objective, [g, k]+([1/count]*count if free else []), method="SLSQP",
                          bounds=[(0., config.gamma_max), (0., config.kappa_max)]+([(0., 1.)]*count if free else []),
                          constraints=[{"type": "eq", "fun": simplex}] if free else [],
                          options={"maxiter": config.max_iterations, "ftol": config.tolerance})
        valid = bool(result.success and np.isfinite(result.fun) and (not free or abs(simplex(result.x)) < 1e-6))
        trials.append({"success": valid, "message": str(result.message), "parameters": result.x.tolist(),
                       "loss": float(result.fun) if np.isfinite(result.fun) else None})
    valid = [r for r in trials if r["success"]]
    if not valid:
        return {"status": "optimization_failed", "sample_count": len(position), "trials": trials}
    best = min(valid, key=lambda r: r["loss"])
    w = fixed_weights.tolist() if fixed_weights is not None else best["parameters"][2:]
    return {"status": "ok", "gamma": best["parameters"][0], "kappa": best["parameters"][1],
            "weights": w, "training_mse": best["loss"], "horizon_weights": hweights.tolist(),
            "sample_count": len(position), "anchor_indices": list(range(count)), "trials": trials}


def fit_diagnostic_model(position: np.ndarray, velocity: np.ndarray, anchors: np.ndarray,
                         truth: np.ndarray, groups: np.ndarray, states: np.ndarray,
                         matches: np.ndarray, config: TargetDynamicsConfig,
                         horizon_weights: np.ndarray | None = None) -> dict[str, Any]:
    """Reuse frozen group/state eligibility and fallback conventions for a new branch."""
    model: dict[str, Any] = {"horizons": list(config.horizons), "cells": {}, "fallbacks": []}
    for group in POSITION_GROUPS:
        for state in (None, *DEFENSIVE_STATES):
            mask = (groups == group) & (True if state is None else states == state)
            key = group if state is None else f"{group}|{state}"
            if mask.sum() < (config.min_group if state is None else config.min_state):
                model["fallbacks"].append({"cell": key, "sample_count": int(mask.sum()), "reason": "insufficient"})
                continue
            model["cells"][key] = fit_diagnostic_cell(position[mask], velocity[mask], anchors[mask], truth[mask],
                                                     matches[mask], config, horizon_weights)
    return model


def weight_displacement(gamma: float, kappa: float, anchors: np.ndarray) -> np.ndarray:
    """Return exact endpoint displacement contrasts to the formation vertex, in metres."""
    c, _ = transition(HORIZONS, gamma, kappa)
    return np.abs(1-c)[None, :, None]*np.linalg.norm(anchors-anchors[:, :1], axis=2)[:, None]


def constant_target_step(position: np.ndarray, velocity: np.ndarray, target: np.ndarray,
                         duration: float, gamma: float, kappa: float) -> tuple[np.ndarray, np.ndarray]:
    """Advance a zero-order-held target exactly, retaining position and velocity state."""
    c, d = transition(duration, gamma, kappa)
    offset = position-target
    return target+c*offset+d*velocity, -kappa*d*offset+(c-gamma*d)*velocity


def synthetic_recovery(position: np.ndarray, velocity: np.ndarray, anchors: np.ndarray,
                        matches: np.ndarray, fold: str, seed: int = SEED) -> list[dict[str, Any]]:
    """Stress-test known parameters on training geometry with causal noisy-history inputs."""
    rng = np.random.default_rng(seed)
    selected = np.sort(rng.choice(len(position), min(256, len(position)), replace=False))
    pos, vel, a, m = position[selected], velocity[selected], anchors[selected], matches[selected]
    times = np.arange(81)/25  # Historical origin through t0+3 seconds.
    rows = []
    for kappa in (.017, .2):
        for weights in ([.5, .3, .2], [1., 0., 0.]):
            target = np.einsum("nkc,k->nc", a, weights)
            clean = frozen_prediction(pos, vel, target, times, .4, kappa).transpose(1, 0, 2)
            _, exact_velocity = constant_target_step(pos, vel, target, .2, .4, kappa)
            for sigma in (0., .08):
                for repeat in range(8):
                    noise = np.zeros_like(clean)
                    if sigma:
                        noise[0] = rng.normal(0, sigma, noise[0].shape)
                        for j in range(1, len(times)):
                            noise[j] = .8*noise[j-1]+rng.normal(0, sigma*np.sqrt(1-.8**2), noise[j].shape)
                    measured = clean+noise
                    estimated_velocity = derive_causal_velocities(measured[:6], times[:6], np.ones(6))[5] if sigma else exact_velocity
                    labels = measured[[30, 55, 80]].transpose(1, 0, 2)
                    fit = fit_diagnostic_cell(measured[5], estimated_velocity, a, labels, m, TargetDynamicsConfig())
                    row = {"source": "synthetic_on_Metrica_training_geometry", "outer_test_match": fold,
                           "split": "synthetic_training", "gamma_true": .4, "kappa_true": kappa,
                           "weights_true": weights, "noise_sigma_m": sigma, "noise_rho": .8,
                           "repeat": repeat, "sample_count": len(pos), "status": fit["status"],
                           "measurement_claim": "prespecified_stress_test_not_provider_calibration"}
                    if fit["status"] == "ok":
                        predicted = frozen_prediction(measured[5], estimated_velocity, np.einsum("nkc,k->nc", a, fit["weights"]), HORIZONS, fit["gamma"], fit["kappa"])
                        row.update({"gamma_fit": fit["gamma"], "kappa_fit": fit["kappa"], "weights_fit": fit["weights"],
                                    "weight_l1_error": float(np.abs(np.array(weights)-fit["weights"]).sum()),
                                    "vertex_solution": max(fit["weights"]) >= .999,
                                    "clean_endpoint_rmse_m": float(np.sqrt(np.mean(np.sum((predicted-clean[[30, 55, 80]].transpose(1, 0, 2))**2, axis=2))))})
                    rows.append(row)
    return rows


def geometry_bins(opponent_count: np.ndarray, sideline_distance: np.ndarray,
                  goal_distance: np.ndarray) -> dict[str, np.ndarray]:
    """Assign the preregistered t0 geometric bins, without tactical labels or future data."""
    return {"opponents_within_10m": np.minimum(opponent_count, 2).astype(int),
            "sideline_distance_m": np.digitize(sideline_distance, [5., 15.]),
            "goal_distance_m": np.digitize(goal_distance, [20., 40.])}
