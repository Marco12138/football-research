"""Read-only measurement diagnostics; never fit, relabel, or promote a model."""

from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
from typing import Any, Mapping

import numpy as np

from .defensive_forces_phase2 import phase2_force_features, _decay, _unit
from .wide_pressure import WidePressureConfig


@dataclass(frozen=True)
class MeasurementAuditConfig:
    """Predeclared engineering probes, not calibrated error distributions."""

    seed: int = 20261009
    rank_rows_per_match: int = 600
    perturbation_metres: float = 0.10
    timestamp_tolerance_seconds: float = 1e-6
    ball_jump_warning_mps: float = 45.0

    def to_dict(self) -> dict[str, Any]:
        """Return serializable probe parameters."""
        return asdict(self)


def numeric_hash(values: np.ndarray) -> str:
    """Hash shape and canonical float64 content; not a collision-free proof."""
    a = np.array(values, dtype="<f8", order="C", copy=True)
    a[a == 0] = 0.0
    a[np.isnan(a)] = np.nan
    header = json.dumps({"shape": a.shape, "dtype": "<f8"}, sort_keys=True).encode()
    return hashlib.sha256(header+b"\n"+a.tobytes()).hexdigest()


def paired_array_audit(before: np.ndarray, after: np.ndarray) -> dict[str, Any]:
    """Compare every element, treating matching NaNs as missing in both arrays."""
    a, b = np.asarray(before, float), np.asarray(after, float)
    if a.shape != b.shape:
        return {"equal": False, "status": "shape_mismatch", "before_shape": a.shape, "after_shape": b.shape}
    same = (a == b) | (np.isnan(a) & np.isnan(b))
    finite = np.isfinite(a) & np.isfinite(b)
    difference = np.where(finite, np.abs(np.subtract(a, b, where=finite, out=np.zeros_like(a))), 0.)
    return {"equal": bool(same.all()), "status": "ok", "different_elements": int((~same).sum()),
            "max_finite_difference": float(difference.max()) if difference.size else None,
            "first_difference": np.argwhere(~same)[0].tolist() if not same.all() else None,
            "before_content_sha256": numeric_hash(a), "after_content_sha256": numeric_hash(b)}


def select_probe_rows(match_id: str, frames: np.ndarray, player_ids: np.ndarray,
                      config: MeasurementAuditConfig) -> np.ndarray:
    """Select by identity only; errors, scores and future outcomes are not read."""
    keys = [hashlib.sha256(json.dumps([config.seed, match_id, int(f), str(p)],
                                    separators=(",", ":")).encode()).hexdigest()
            for f, p in zip(frames, player_ids)]
    return np.array(sorted(range(len(keys)), key=lambda i: (keys[i], int(frames[i]), str(player_ids[i])))
                    [:config.rank_rows_per_match], dtype=int)


def endpoint_observation_audit(game: Any, samples: Any, horizon: float,
                               tolerance: float = 1e-6) -> dict[str, Any]:
    """Check the requested native endpoint rather than trusting a cached flag."""
    f, j = samples.frame_indices, samples.player_indices
    end = f+int(round(horizon*game.fps))
    safe = np.minimum(end, len(game.frame)-1)
    clock = ((end < len(game.frame)) & (game.period[f] == game.period[safe])
             & np.isclose(game.timestamp[safe]-game.timestamp[f], horizon, atol=tolerance, rtol=0))
    finite = np.all(np.isfinite(game.xy[safe, j]), axis=1) & np.all(np.isfinite(game.xy[f, j]), axis=1)
    valid = clock & finite
    result = {"horizon_seconds": horizon, "rows": len(f), "valid_native_endpoints": int(valid.sum()),
              "invalid_clock_rows": int((~clock).sum()), "missing_coordinate_rows": int((~finite).sum()),
              "cached_true_count": int(samples.target_observed.sum()), "supplier_smoothing": "unknown",
              "supplier_reconstruction_algorithm": "unknown", "filter_applied_to_old_results": False}
    if game.observed_mask is None:
        return result | {"status": "unknown_detection_flags", "actual_pair_detected": None,
                         "flag_mismatches": None, "note": "Legacy True default is not detection evidence"}
    actual = game.observed_mask[f, j] & game.observed_mask[safe, j]
    cached = samples.target_observed.astype(bool)
    return result | {"status": "audited", "actual_pair_detected": int((actual & valid).sum()),
                     "flag_mismatches": int(((actual != cached) & valid).sum()),
                     "cached_true_actual_false": int((cached & ~actual & valid).sum()),
                     "cached_false_actual_true": int((~cached & actual & valid).sum()),
                     "actual_pair_detected_share": float(actual[valid].mean()) if valid.any() else None,
                     "actual_flag_hash": numeric_hash(actual[valid]), "cached_flag_hash": numeric_hash(cached[valid])}


def threat_ranking(pos: np.ndarray, opponents: np.ndarray, ball: np.ndarray,
                   own_goal_x: float, scales: Mapping[str, float]) -> tuple[np.ndarray, np.ndarray]:
    """Mirror frozen scores for audit only; caller checks production rank equality."""
    if not np.all(np.isfinite(opponents)):
        raise ValueError("Rank audit requires finite x and y for each supplied opponent")
    goal = np.array([own_goal_x, 34.])
    scores = []
    for opponent in opponents:
        d = float(np.linalg.norm(opponent-pos))
        score = _decay(d, scales["opponent"])*(
            .35+.20*_decay(float(np.linalg.norm(opponent-ball)), 15.)
            +.20*_decay(float(np.linalg.norm(opponent-goal)), 30.)
            +.15*min((1./(.4+d/6.))/2.5, 1.)
            +.10*float(np.linalg.norm(opponent-goal) < np.linalg.norm(pos-goal)))
        scores.append(score)
    q = np.array(scores)
    return q, np.argsort(-q, kind="stable")


def fixed_selection_terms(pos: np.ndarray, opponents: np.ndarray, scores: np.ndarray,
                          rank: np.ndarray, goal: float, scales: Mapping[str, float]) -> tuple[np.ndarray, np.ndarray]:
    """Hold original identities on changed geometry, without fixing their weights."""
    selected = rank[:3]
    weights = scores[selected]/(scores[selected].sum() or 1.)
    threat = sum((w*_unit(opponents[k]-pos)*_decay(float(np.linalg.norm(opponents[k]-pos)), scales["opponent"])
                  for w, k in zip(weights, selected)), np.zeros(2))
    target = np.array([goal, 34.])+.62*(opponents[rank[0]]-np.array([goal, 34.]))
    cover = _unit(target-pos)*_decay(float(np.linalg.norm(target-pos)), scales["goal"])
    return threat, cover


def rank_perturbations(pos: np.ndarray, vel: np.ndarray, group: str, mates: np.ndarray,
                       opponents: np.ndarray, ball: np.ndarray, goal: float,
                       scales: Mapping[str, float], epsilon: float) -> tuple[dict, list[dict], np.ndarray, np.ndarray]:
    """Probe one opponent/axis at a time, retaining full and rank-only deltas."""
    if epsilon <= 0 or not np.isfinite(epsilon) or len(opponents) < 4:
        raise ValueError("Need positive finite epsilon and four observed coordinate rows")
    original = phase2_force_features(pos, vel, group, mates, opponents, ball, goal, scales)
    if original is None or not np.all(np.isfinite(original[0])):
        raise ValueError("Production features unavailable")
    q, order = threat_ranking(pos, opponents, ball, goal, scales)
    if order[:3].tolist() != original[1]["top_opponent_indices"]:
        raise ValueError("Diagnostic rank differs from production")
    threat, cover = fixed_selection_terms(pos, opponents, q, order, goal, scales)
    np.testing.assert_allclose([threat, cover], original[0][[2, 4]], rtol=0, atol=1e-12)
    evidence = {"q1_minus_q2": float(q[order[0]]-q[order[1]]),
                "q3_minus_q4": float(q[order[2]]-q[order[3]]), "top1_index": int(order[0]),
                "top3_indices": order[:3].tolist()}
    rows, full_deltas, rank_deltas = [], [], []
    goal_point = np.array([goal, 34.])
    for rank_number, index in enumerate(order[:4], 1):
        for axis in (0, 1):
            for sign in (-1, 1):
                changed = opponents.copy()
                changed[index, axis] += sign*epsilon
                new = phase2_force_features(pos, vel, group, mates, changed, ball, goal, scales)
                if new is None or not np.all(np.isfinite(new[0])):
                    raise ValueError("Perturbed features unavailable; do not silently skip probes")
                nq, no = threat_ranking(pos, changed, ball, goal, scales)
                if no[:3].tolist() != new[1]["top_opponent_indices"]:
                    raise ValueError("Perturbed audit rank mismatch")
                frozen_threat, frozen_cover = fixed_selection_terms(pos, changed, nq, order, goal, scales)
                rank_delta = np.zeros_like(original[0])
                rank_delta[2] = new[0][2]-frozen_threat
                rank_delta[4] = new[0][4]-frozen_cover
                rows.append({"moved_original_rank": rank_number, "axis": "xy"[axis], "sign": sign,
                             "top1_changed": bool(no[0] != order[0]),
                             "top3_members_changed": set(no[:3]) != set(order[:3]),
                             "carrier_changed": new[1]["possessor_index"] != original[1]["possessor_index"],
                             "goal_indicator_changed": bool((np.linalg.norm(opponents[index]-goal_point) < np.linalg.norm(pos-goal_point))
                                                            != (np.linalg.norm(changed[index]-goal_point) < np.linalg.norm(pos-goal_point))),
                             "full_feature_delta_norm": float(np.linalg.norm(new[0]-original[0])),
                             "rank_only_feature_delta_norm": float(np.linalg.norm(rank_delta))})
                full_deltas.append(new[0]-original[0]); rank_deltas.append(rank_delta)
    return evidence, rows, np.array(full_deltas), np.array(rank_deltas)


def frame_identity_audit(case: dict, frame: dict, previous: dict | None = None) -> dict[str, Any]:
    """Expose geometry at this observation, never actions or future-derived labels."""
    cfg, probe = WidePressureConfig(), MeasurementAuditConfig()
    players = {p["id"]: p for p in frame.get("players", [])
               if np.all(np.isfinite([p.get("x", np.nan), p.get("y", np.nan)]))}
    carrier = players.get(case.get("player_id"))
    result: dict[str, Any] = {"timestamp": frame.get("timestamp"), "status": "observed",
                             "fixed_defender_id": case.get("defender_id"), "nearest_defender_id": None,
                             "defender_margin_m": None, "defender_rank_sensitive": None,
                             "nearest_differs_from_fixed": None, "geometric_owner_id": None,
                             "ball_status": "missing", "ball_margin_m": None,
                             "probe_metres": probe.perturbation_metres}
    if carrier is None:
        result["status"] = "carrier_missing"
    else:
        opp = [(float(np.hypot(p["x"]-carrier["x"], p["y"]-carrier["y"])), pid)
               for pid, p in players.items() if p["team"] != carrier["team"]]
        opp.sort(key=lambda value: (value[0], value[1]))
        if opp:
            result.update(nearest_defender_id=opp[0][1], nearest_defender_distance_m=opp[0][0],
                          nearest_differs_from_fixed=opp[0][1] != case.get("defender_id"))
        if len(opp) > 1:
            margin = opp[1][0]-opp[0][0]
            result.update(second_defender_id=opp[1][1], defender_margin_m=margin,
                          defender_rank_sensitive=margin <= 4*probe.perturbation_metres)
    ball = frame.get("ball")
    if ball is None or not np.all(np.isfinite(ball)):
        return result
    result["ball_status"] = "observed" if 0 <= ball[0] <= 105 and 0 <= ball[1] <= 68 else "outside_pitch"
    if previous and previous.get("ball") is not None and np.all(np.isfinite(previous["ball"])):
        dt = frame["timestamp"]-previous["timestamp"]
        if dt <= 0 or dt > cfg.maximum_gap_seconds:
            result["ball_status"] = "clock_gap"
        elif np.linalg.norm(np.asarray(ball)-previous["ball"])/dt > probe.ball_jump_warning_mps:
            result["ball_status"] = "jump_warning"
    distances = sorted((float(np.linalg.norm(np.array([p["x"], p["y"]])-ball)), pid)
                       for pid, p in players.items() if 0 <= p["x"] <= 105 and 0 <= p["y"] <= 68)
    if len(distances) > 1:
        margin = distances[1][0]-distances[0][0]
        result.update(ball_nearest_id=distances[0][1], ball_margin_m=margin,
                      ball_rank_sensitive=margin <= 4*probe.perturbation_metres)
        if result["ball_status"] == "observed" and distances[0][0] <= cfg.possession_radius_m and margin >= cfg.possession_margin_m:
            result["geometric_owner_id"] = distances[0][1]
    return result


def case_identity_audit(case: dict) -> dict[str, Any]:
    """Keep fixed identities separate from current nearest-player observations."""
    frames = case.get("frames", [])
    rows = [frame_identity_audit(case, f, frames[i-1] if i else None) for i, f in enumerate(frames)]
    return {"audit_version": "20261009-measurement-v1", "interpretation": "geometry_not_verified_marking",
            "window_summary_is_retrospective": True, "rows": rows,
            "summary": {"frame_count": len(rows), "nearest_differs_frames": sum(r["nearest_differs_from_fixed"] is True for r in rows),
                        "rank_sensitive_frames": sum(r["defender_rank_sensitive"] is True for r in rows),
                        "missing_ball_frames": sum(r["ball_status"] == "missing" for r in rows),
                        "ball_jump_warnings": sum(r["ball_status"] == "jump_warning" for r in rows)},
            "human_review": "pending_not_inferred"}
