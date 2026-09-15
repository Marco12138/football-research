"""Additive, source-isolated diagnostics; no default model or gate changes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from typing import Any

import numpy as np

from . import strong_kinematic_null as skn

SEED = 20260914
REVIEW_CATEGORIES = (
    "data_identity", "smoothing_derivative", "abrupt_motion", "state_uncertain",
    "anchor_bias", "interaction_bias", "unobserved_context", "undetermined",
)


def metadata_goal_sides(metadata_path: Path, periods: np.ndarray) -> dict[tuple[str, int], float]:
    """Prefer explicitly declared EPTS attack directions to geometric calibration."""
    if not metadata_path.exists():
        return {}
    root = ET.parse(metadata_path).getroot()
    score = root.find(".//Score")
    if score is None:
        return {}
    names = {score.get("idLocalTeam"): "Home", score.get("idVisitingTeam"): "Away"}
    output = {}
    for team in root.findall(".//Teams/Team"):
        name = names.get(team.get("id"))
        if name is None:
            continue
        for parameter in team.findall(".//ProviderParameter"):
            if parameter.findtext("Name") != "attack_direction_first_half":
                continue
            direction = parameter.findtext("Value")
            if direction not in ("right_to_left", "left_to_right"):
                continue
            first_goal = 105. if direction == "right_to_left" else 0.
            for period in np.unique(periods):
                output[(name, int(period))] = first_goal if int(period)%2 else 105.-first_goal
    return output


def content_hash(value: Any) -> str:
    """Hash canonical JSON without depending on dictionary insertion order."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def row_hash(frames: np.ndarray, players: np.ndarray) -> str:
    """Hash the ordered paired evaluation rows, not just their count."""
    return hashlib.sha256(np.column_stack((frames, players)).astype("<i8").tobytes()).hexdigest()


def orient(values: np.ndarray, sign: np.ndarray, *, points: bool = False) -> np.ndarray:
    """Rotate native metric coordinates toward the defended goal; preserve norms.

    The lateral axis is the positive 90-degree perpendicular in native array
    coordinates. Unknown goal signs propagate NaN rather than being guessed.
    """
    values = np.asarray(values, dtype=float)
    signs = np.asarray(sign, dtype=float)
    if np.any(np.isfinite(signs) & ~np.isin(signs, [-1, 1])):
        raise ValueError("Goal direction must be -1, +1 or unknown (NaN).")
    centered = values - [52.5, 34.0] if points else values
    return centered * signs.reshape((-1,) + (1,) * (values.ndim - 1))


def direction_metrics(baseline: np.ndarray, candidate: np.ndarray) -> dict[str, Any]:
    """Summarize paired prediction-minus-truth errors in m and square metres."""
    b, c = np.asarray(baseline), np.asarray(candidate)
    if b.shape != c.shape or b.ndim != 2 or b.shape[1] != 2:
        raise ValueError("Both errors must have the same (N, 2) shape.")
    if not len(b):
        return {"sample_count": 0, "status": "insufficient"}
    if not np.all(np.isfinite(b)) or not np.all(np.isfinite(c)):
        raise ValueError("Filter a common finite-row mask before comparison.")
    bm, cm = np.mean(b*b, axis=0), np.mean(c*c, axis=0)
    gain = bm-cm
    total_gain = float(gain.sum())
    output: dict[str, Any] = {"sample_count": len(b), "status": "ok" if len(b) >= 200 else "insufficient"}
    for name, error, mse in (("baseline", b, bm), ("candidate", c, cm)):
        output.update({f"{name}_mse_x": float(mse[0]), f"{name}_mse_y": float(mse[1]),
                       f"{name}_mse_2d": float(mse.sum()),
                       f"{name}_bias_x": float(error[:, 0].mean()),
                       f"{name}_bias_y": float(error[:, 1].mean()),
                       f"{name}_rmse_2d": float(np.sqrt(mse.sum()))})
    output.update({"gain_mse_x": float(gain[0]), "gain_mse_y": float(gain[1]),
                   "gain_mse_2d": total_gain,
                   "gain_mse_rate": total_gain / float(bm.sum()) if bm.sum() else None,
                   "gain_rmse_rate": 1-float(np.sqrt(cm.sum()/bm.sum())) if bm.sum() else None,
                   "x_share_of_total_gain": float(gain[0]/total_gain) if abs(total_gain) > 1e-15 else None,
                   "y_share_of_total_gain": float(gain[1]/total_gain) if abs(total_gain) > 1e-15 else None,
                   "contribution_status": "ok" if abs(total_gain) > 1e-15 else "zero_denominator"})
    return output


def paired_block_interval(errors_b: np.ndarray, errors_c: np.ndarray, times: np.ndarray,
                          periods: np.ndarray, *, repeats: int = 2000, seed: int = SEED) -> dict[str, Any]:
    """Resample intact period-aware 10s blocks; all same-frame players co-move."""
    if not len(times):
        return {"time_blocks": 0, "interval_status": "insufficient"}
    keys = np.column_stack((periods, np.floor(np.asarray(times)/10).astype(int)))
    _, inverse = np.unique(keys, axis=0, return_inverse=True)
    count = np.bincount(inverse)
    paired = errors_b**2-errors_c**2
    sums = np.stack([np.bincount(inverse, weights=paired[:, k]) for k in range(2)], axis=1)
    if len(count) < 2:
        return {"time_blocks": len(count), "interval_status": "insufficient"}
    rng = np.random.default_rng(seed)
    estimates = np.empty((repeats, 2))
    for i in range(repeats):
        selected = rng.integers(0, len(count), size=len(count))
        estimates[i] = sums[selected].sum(axis=0)/count[selected].sum()
    estimates = np.column_stack((estimates, estimates.sum(axis=1)))
    output: dict[str, Any] = {"time_blocks": len(count), "interval_status": "descriptive_time_blocks"}
    for k, name in enumerate(("x", "y", "2d")):
        output[f"gain_mse_{name}_ci_low"], output[f"gain_mse_{name}_ci_high"] = np.quantile(estimates[:, k], [.025, .975]).tolist()
    return output


def fit_comparisons(train: skn.StrongKinematicSamples, test: skn.StrongKinematicSamples,
                    alpha: float = 10.0) -> dict[str, Any]:
    """Refit A and exploratory aligned C on training residuals, never mixed arms."""
    motion = skn.kinematic_features(train)
    target = skn.endpoint_residual(train)
    group_null = skn._fit_group_ridge(motion, target, train.phase2.groups, skn.KINEMATIC_TERM_NAMES, alpha)
    state_null = skn._fit_state_ridge(motion, target, train.phase2.groups, train.phase2.states,
                                     skn.KINEMATIC_TERM_NAMES, alpha, skn.MIN_STATE_SAMPLES)
    out: dict[str, Any] = {}
    for label, null in (("A", group_null), ("C_exploratory", state_null)):
        def predict_null(samples: skn.StrongKinematicSamples) -> np.ndarray:
            """Apply one fitted null with its exact declared conditioning."""
            features = skn.kinematic_features(samples)
            if label == "A":
                return skn._predict_group_ridge(features, samples.phase2.groups, null)
            return skn._predict_state_ridge(features, samples.phase2.groups, samples.phase2.states, null)
        features = train.phase2.phase2_features[:, 1:] * train.phase2.prediction_duration
        interaction = skn._fit_state_ridge(features, target-predict_null(train), train.phase2.groups,
                                          train.phase2.states, skn.INTERACTION_TERM_NAMES, alpha, skn.MIN_STATE_SAMPLES)
        base = test.phase2.positions + test.phase2.prediction_duration*test.phase2.velocities + predict_null(test)
        test_features = test.phase2.phase2_features[:, 1:] * test.phase2.prediction_duration
        contributions = np.zeros_like(test_features)
        for i, (group, state) in enumerate(zip(test.phase2.groups, test.phase2.states)):
            coef = interaction["state_coefficients"].get(f"{group}|{state}", interaction["group_coefficients"].get(group, [0]*len(skn.INTERACTION_TERM_NAMES)))
            contributions[i] = test_features[i] * np.asarray(coef)[:, None]
        out[label] = {"baseline": base, "candidate": base+contributions.sum(axis=1),
                      "contributions": contributions, "null_model": null, "interaction_model": interaction}
    return out


def choose_cases(candidates: list[dict[str, Any]], *, extreme: bool = False,
                 excluded: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply frozen quotas, seed-based order and match-time overlap exclusion."""
    selected: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    taken = list(excluded or [])
    states = ("high_press", "mid_low_block", "defensive_transition", "box_defense")
    for source in sorted({r["source"] for r in candidates}):
        source_rows = [r for r in candidates if r["source"] == source]
        quotas: dict[str, int] = {}
        slots = ("largest", "smallest", "largest", "smallest") if extreme else tuple(s for s in states for _ in range(2))
        for slot in slots:
            pool = source_rows if extreme else [r for r in source_rows if r["state"] == slot]
            pool = sorted(pool, key=(lambda r: ((-1 if slot == "largest" else 1)*r["paired_gain"],
                                                 r["match_id"], r["start_time"], r["player_id"])) if extreme
                          else (lambda r: content_hash([SEED, r["case_id"]])))
            eligible = [r for r in pool if quotas.get(r["match_id"], 0) < (2 if extreme else 3)
                        and not any(q["source"] == source and q["match_id"] == r["match_id"]
                                    and q["period"] == r["period"] and r["start_time"] < q["end_time"]
                                    and q["start_time"] < r["end_time"] for q in taken)]
            if not eligible:
                missing.append({"source": source, "stratum": slot, "status": "insufficient"})
                continue
            row = {**eligible[0], "sampling_group": slot if extreme else "representative"}
            selected.append(row)
            taken.append(row)
            quotas[row["match_id"]] = quotas.get(row["match_id"], 0)+1
    return selected, missing


def review_agreement(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize real first reviews only; absence never becomes agreement."""
    by_case: dict[str, dict[str, str]] = {}
    for r in records:
        by_case.setdefault(r["case_id"], {}).setdefault(r["reviewer_id"], r["category"])
    pairs = [[r[key] for key in sorted(r)] for r in by_case.values() if len(r) == 2]
    if not pairs:
        return {"status": "pending", "paired_cases": 0, "agreement": None, "cohen_kappa": None}
    a, b = np.array(pairs).T
    observed = float(np.mean(a == b))
    expected = sum(float(np.mean(a == c)*np.mean(b == c)) for c in REVIEW_CATEGORIES)
    return {"status": "descriptive_small_sample", "paired_cases": len(pairs), "agreement": observed,
            "cohen_kappa": (observed-expected)/(1-expected) if expected < 1 else None,
            "disagreement_cases": [key for key, r in by_case.items() if len(r) == 2 and len(set(r.values())) > 1]}
