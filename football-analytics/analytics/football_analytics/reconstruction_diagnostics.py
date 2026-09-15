"""Controlled offline reconstruction and separately labelled causal extrapolation."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.interpolate import CubicSpline, make_smoothing_spline


def time_audit(times: np.ndarray, periods: np.ndarray) -> dict[str, Any]:
    """Audit native time steps without calling ordinary low-rate samples gaps."""
    diffs = np.concatenate([np.diff(times[periods == p]) for p in np.unique(periods)])
    positive = diffs[np.isfinite(diffs) & (diffs > 0)]
    dt = float(np.median(positive)) if len(positive) else None
    return {"nonfinite_timestamps": int(np.sum(~np.isfinite(times))),
            "duplicates": int(np.sum(diffs == 0)), "unordered": int(np.sum(diffs < 0)),
            "median_native_interval": dt, "estimated_fps": 1/dt if dt else None,
            "native_large_gaps": int(np.sum(positive > 1.5*dt)) if dt else None}


def reconstruct(times: np.ndarray, points: np.ndarray, mask: np.ndarray, method: str,
                *, lam: float = .01, window: float = .4) -> dict[str, Any]:
    """Fit masked coordinates; causal fits read only times before the first gap.

    Time is centered but not scaled, so derivative units remain m/s and m/s².
    ``make_smoothing_spline`` solves sum(w*r²) + lambda*integral(f''²).
    """
    times, points, mask = np.asarray(times, float), np.asarray(points, float), np.asarray(mask, bool)
    mode = "causal_prediction" if method == "causal_local" else "offline_reconstruction"
    if not np.any(mask) or not np.all(np.isfinite(times)) or np.any(np.diff(times) <= 0):
        return {"status": "invalid_time_or_mask", "mode": mode}
    query = times[mask]
    keep = ~mask & np.all(np.isfinite(points), axis=1)
    if method == "causal_local":
        keep &= (times < query[0]) & (times >= query[0]-window-1e-9)
    if np.sum(keep) < (5 if method == "smoothing" else 3):
        return {"status": "insufficient_support", "mode": mode}
    origin = query[0]
    t, q, z = times[keep]-origin, query-origin, points[keep]
    if method != "causal_local" and (q.min() < t.min() or q.max() > t.max()):
        return {"status": "unbracketed_gap", "mode": mode}
    out = np.empty((len(q), 2, 3))
    try:
        for axis in range(2):
            if method == "linear":
                out[:, axis, 0] = np.interp(q, t, z[:, axis])
                idx = np.clip(np.searchsorted(t, q)-1, 0, len(t)-2)
                out[:, axis, 1] = np.diff(z[:, axis])[idx]/np.diff(t)[idx]
                out[:, axis, 2] = 0
            elif method == "causal_local":
                coef = np.polynomial.polynomial.polyfit(t, z[:, axis], 2)
                for order in range(3):
                    out[:, axis, order] = np.polynomial.polynomial.polyval(q, np.polynomial.polynomial.polyder(coef, order))
            else:
                fit = CubicSpline(t, z[:, axis]) if method == "cubic" else make_smoothing_spline(t, z[:, axis], lam=lam)
                for order in range(3):
                    out[:, axis, order] = fit(q, nu=order)
        if not np.all(np.isfinite(out)):
            raise ValueError("Non-finite reconstruction")
        return {"status": "ok", "mode": mode, "position": out[:, :, 0],
                "velocity": out[:, :, 1], "acceleration": out[:, :, 2]}
    except (ValueError, np.linalg.LinAlgError) as exc:
        return {"status": "fit_failed", "reason": str(exc), "mode": mode}


def reference_derivatives(times: np.ndarray, points: np.ndarray, queries: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Offline local quadratic reference, not independent measured derivatives."""
    velocity, acceleration = [], []
    for q in queries:
        take = (np.abs(times-q) <= .2+1e-9) & np.all(np.isfinite(points), axis=1)
        if np.sum(take) < 3:
            velocity.append([np.nan, np.nan]); acceleration.append([np.nan, np.nan])
            continue
        coef = np.polynomial.polynomial.polyfit(times[take]-q, points[take], 2)
        velocity.append(coef[1]); acceleration.append(2*coef[2])
    return np.array(velocity), np.array(acceleration)


def reconstruction_score(result: dict[str, Any], truth: np.ndarray,
                         velocity: np.ndarray, acceleration: np.ndarray) -> dict[str, Any]:
    """Preserve failures and signed derivative bias; never smooth truth."""
    base = {"status": result["status"], "mode": result["mode"], "failed": int(result["status"] != "ok")}
    if result["status"] != "ok":
        return base
    error = result["position"]-truth
    base["position_mse"] = float(np.mean(np.sum(error**2, axis=1)))
    base["position_rmse"] = float(np.sqrt(base["position_mse"]))
    for name, ref in (("velocity", velocity), ("acceleration", acceleration)):
        e = result[name]-ref
        base[f"{name}_reference_rmse"] = float(np.sqrt(np.mean(np.sum(e**2, axis=1))))
        base[f"{name}_bias_x"], base[f"{name}_bias_y"] = np.mean(e, axis=0).tolist()
    return base
