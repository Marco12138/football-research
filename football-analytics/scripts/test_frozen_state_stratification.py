"""Exploratory holdout diagnostic over the reused defensive-state partition.

NOT confirmatory, and a pre-existing partition does not make it so.
``DEFENSIVE_STATES`` was frozen before this question was asked, which avoids
picking spatial thresholds to taste, but the stratification hypothesis, the
metric, the aggregation and the comparison target are all analysis choices made
after seeing pooled results.

Three comparisons, kept permanently separate
--------------------------------------------
With ``D(M0, M1) = 100 * (RMSE(M0) - RMSE(M1)) / RMSE(M0)``:

  A  D(group-only null, published full)      how much the original spec gained
  B  D(state-conditioned null, published full)  whether the published model beats
                                                a stronger baseline
  C  D(state-conditioned null, refitted full)   what fine-grained interaction adds
                                                once both sides share state info

None of the three is a decomposition of A. B - A is a descriptive change under a
different baseline, not an identified confounded share.

Naming
------
The stronger baseline is a **state-conditioned kinematic baseline**, not a pure
kinematic one: ``classify_defensive_state`` keys off the goal-oriented ball
x-position (<=22 box_defense, >=68 high_press, else mid_low_block) plus a turnover
window, so the baseline already carries football context. It does not test lateral
penalty-area bounds, local opponent count, or pressing behaviour -- ``box_defense``
means *the ball is in a longitudinal band near the defending goal*, nothing more.

Local geometry is measured, not inferred from labels, and is reported separately
for provider-detected and provider-reconstructed positions where the source
carries a detection flag.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
sys.path.insert(0, str(ROOT / "scripts"))

from football_analytics import strong_kinematic_null as skn  # noqa: E402
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    DEFENSIVE_STATES,
    POSITION_GROUPS,
)
from football_analytics.strong_kinematic_null import (  # noqa: E402
    concatenate_strong_samples,
    endpoint_residual,
    fit_strong_model_suite,
    kinematic_features,
    predict_strong_model_suite,
)

import evaluate_strong_kinematic_null as strong_null  # noqa: E402

OUTPUT = ROOT / "outputs" / "frozen_state_stratification"
BLOCK_SECONDS = 10.0
MIN_STATE_ROWS = 200
DENSITY_RADII = (5.0, 10.0, 15.0)
COMPARISONS = ("A_group_null_vs_published", "B_state_null_vs_published", "C_state_null_vs_refit")


def _aligned_errors(train: Any, test: Any, alpha: float = 10.0) -> dict[str, Any]:
    """State-conditioned baseline, plus a full model refitted on its residual."""
    train_motion = kinematic_features(train)
    train_target = endpoint_residual(train)
    null_model = skn._fit_state_ridge(
        train_motion, train_target, train.phase2.groups, train.phase2.states,
        skn.KINEMATIC_TERM_NAMES, alpha, skn.MIN_STATE_SAMPLES,
    )
    null_train = skn._predict_state_ridge(
        train_motion, train.phase2.groups, train.phase2.states, null_model
    )
    duration = train.phase2.prediction_duration
    interaction_model = skn._fit_state_ridge(
        train.phase2.phase2_features[:, 1:] * duration,
        train_target - null_train,
        train.phase2.groups, train.phase2.states,
        tuple(skn.INTERACTION_TERM_NAMES), alpha, skn.MIN_STATE_SAMPLES,
    )

    test_motion = kinematic_features(test)
    anchor = test.phase2.positions + test.phase2.prediction_duration * test.phase2.velocities
    null_test = skn._predict_state_ridge(
        test_motion, test.phase2.groups, test.phase2.states, null_model
    )
    interaction_test = skn._predict_state_ridge(
        test.phase2.phase2_features[:, 1:] * test.phase2.prediction_duration,
        test.phase2.groups, test.phase2.states, interaction_model,
    )
    truth = test.phase2.true_positions
    cell_rows = {
        f"{group}|{state}": int(np.sum((train.phase2.groups == group) & (train.phase2.states == state)))
        for group in POSITION_GROUPS for state in DEFENSIVE_STATES
    }
    return {
        "null_error": np.linalg.norm(anchor + null_test - truth, axis=1),
        "full_error": np.linalg.norm(anchor + null_test + interaction_test - truth, axis=1),
        "null_fallbacks": [f["group_state"] for f in null_model.get("fallbacks", [])],
        "interaction_fallbacks": [f["group_state"] for f in interaction_model.get("fallbacks", [])],
        "train_rows_per_cell": cell_rows,
    }


def _local_geometry(loaded: Any, test: Any) -> dict[str, np.ndarray]:
    """Opponent counts and carrier-proxy distance, split by detection status."""
    game = loaded.game
    teams = np.asarray(game.teams)
    has_flag = game.observed_mask is not None
    frames = test.phase2.frame_indices.astype(int)
    players = test.phase2.player_indices.astype(int)
    size = len(frames)
    counts = {radius: np.full(size, np.nan) for radius in DENSITY_RADII}
    detected_counts = {radius: np.full(size, np.nan) for radius in DENSITY_RADII}
    reconstructed_counts = {radius: np.full(size, np.nan) for radius in DENSITY_RADII}
    carrier_distance = np.full(size, np.nan)
    detected_share = np.full(size, np.nan)

    for index in range(size):
        frame, player = frames[index], players[index]
        opponent_mask = teams != teams[player]
        positions = game.xy[frame][opponent_mask]
        finite = np.isfinite(positions[:, 0]) & np.isfinite(positions[:, 1])
        if not np.any(finite):
            continue
        flags = (
            game.observed_mask[frame][opponent_mask][finite]
            if has_flag else None
        )
        positions = positions[finite]
        offsets = np.linalg.norm(positions - test.phase2.positions[index], axis=1)
        for radius in DENSITY_RADII:
            inside = offsets <= radius
            counts[radius][index] = float(inside.sum())
            if flags is not None:
                detected_counts[radius][index] = float(np.sum(inside & flags))
                reconstructed_counts[radius][index] = float(np.sum(inside & ~flags))
        if flags is not None:
            detected_share[index] = float(flags.mean())
        ball = game.ball[frame]
        if np.all(np.isfinite(ball)):
            carrier_distance[index] = float(offsets[int(np.argmin(np.linalg.norm(positions - ball, axis=1)))])

    output: dict[str, np.ndarray] = {"opponent_detected_share": detected_share}
    for radius in DENSITY_RADII:
        output[f"opponents_within_{int(radius)}m"] = counts[radius]
        output[f"detected_opponents_within_{int(radius)}m"] = detected_counts[radius]
        output[f"reconstructed_opponents_within_{int(radius)}m"] = reconstructed_counts[radius]
    output["distance_to_ball_nearest_opponent"] = carrier_distance
    return output


def _time_blocks(loaded: Any, test: Any, mask: np.ndarray) -> int:
    """Distinct (period, 10s) time blocks from native timestamps.

    These are time blocks, not blocks proven to be statistically independent.
    """
    frames = test.phase2.frame_indices.astype(int)[mask]
    if not len(frames):
        return 0
    stamps = np.asarray(loaded.game.timestamp)[frames]
    periods = np.asarray(loaded.game.period)[frames]
    keys = periods.astype(np.int64) * 10**9 + (stamps / BLOCK_SECONDS).astype(np.int64)
    return int(len(np.unique(keys)))


def _comparison(baseline: np.ndarray, candidate: np.ndarray) -> dict[str, float]:
    """Endpoint RMSE improvement plus the per-anchor paired squared improvement."""
    baseline_rmse = float(np.sqrt(np.mean(baseline**2)))
    candidate_rmse = float(np.sqrt(np.mean(candidate**2)))
    return {
        "baseline_rmse": round(baseline_rmse, 6),
        "candidate_rmse": round(candidate_rmse, 6),
        "gain_pct": round((baseline_rmse - candidate_rmse) / baseline_rmse * 100.0, 4),
        "absolute_gain_metres": round(baseline_rmse - candidate_rmse, 6),
        "mean_paired_sq_improvement": round(float(np.mean(baseline**2 - candidate**2)), 8),
    }


def run(
    source: str, *, horizon: float = 1.0, scale_index: int = 2,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Score all three comparisons per fold, then group holdout rows by state."""
    started = time.time()
    destination = Path(output_dir) if output_dir is not None else (
        OUTPUT / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    )
    # Reserve a fresh run directory before fitting; never overwrite old evidence.
    destination.mkdir(parents=True, exist_ok=False)
    config = strong_null.StrongKinematicNullConfig()
    config.validate()
    matches = strong_null._load_source(source, config)
    cache = strong_null.SampleCache(matches, config)
    match_ids = sorted(matches)

    rows: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    for held_out in match_ids:
        train = concatenate_strong_samples(
            [cache.get(m, horizon, scale_index) for m in match_ids if m != held_out]
        )
        test = cache.get(held_out, horizon, scale_index)
        suite = fit_strong_model_suite(train)
        published = predict_strong_model_suite(test, suite)
        truth = test.phase2.true_positions
        errors = {
            "group_null": np.linalg.norm(published["general_kinematic"] - truth, axis=1),
            "published_full": np.linalg.norm(published["phase2_interaction"] - truth, axis=1),
        }
        aligned = _aligned_errors(train, test)
        errors["state_null"] = aligned["null_error"]
        errors["refit_full"] = aligned["full_error"]
        diagnostics.append(
            {
                "source": source, "test_match": held_out,
                "null_fallback_cells": ";".join(aligned["null_fallbacks"]) or "none",
                "interaction_fallback_cells": ";".join(aligned["interaction_fallbacks"]) or "none",
                "min_train_rows_per_cell": min(aligned["train_rows_per_cell"].values()),
                "median_train_rows_per_cell": int(
                    np.median(list(aligned["train_rows_per_cell"].values()))
                ),
                **{f"train_rows_{k}": v for k, v in aligned["train_rows_per_cell"].items()},
            }
        )
        geometry = _local_geometry(matches[held_out], test)
        states = test.phase2.states
        pairs = {
            "A_group_null_vs_published": ("group_null", "published_full"),
            "B_state_null_vs_published": ("state_null", "published_full"),
            "C_state_null_vs_refit": ("state_null", "refit_full"),
        }

        for state in ("__all__",) + tuple(DEFENSIVE_STATES):
            mask = np.ones(len(states), dtype=bool) if state == "__all__" else states == state
            count = int(mask.sum())
            base: dict[str, Any] = {
                "source": source, "test_match": held_out, "state": state, "rows": count,
                "coverage": round(count / len(states), 4) if len(states) else 0.0,
                "detection_status": (
                    "provider_reported" if matches[held_out].game.observed_mask is not None
                    else "unavailable"
                ),
            }
            if count < MIN_STATE_ROWS:
                rows.append({**base, "comparison": "all", "status": "insufficient"})
                continue
            block_count = _time_blocks(matches[held_out], test, mask)
            geometry_fields: dict[str, Any] = {}
            for name, values in geometry.items():
                finite = values[mask][np.isfinite(values[mask])]
                geometry_fields[f"mean_{name}"] = (
                    round(float(finite.mean()), 4) if len(finite) else None
                )
            for label, (baseline_key, candidate_key) in pairs.items():
                rows.append(
                    {
                        **base, "comparison": label, "status": "ok",
                        "time_blocks": block_count,
                        **_comparison(errors[baseline_key][mask], errors[candidate_key][mask]),
                        **geometry_fields,
                    }
                )
        shown = {
            r["comparison"]: r for r in rows
            if r["test_match"] == held_out and r.get("state") == "__all__" and r["status"] == "ok"
        }
        print(
            f"{held_out}: "
            + "  ".join(f"{k[0]}={v['gain_pct']:.3f}%" for k, v in shown.items()),
            flush=True,
        )

    summary: dict[str, Any] = {
        "source": source, "horizon_seconds": horizon, "folds": len(match_ids),
        "scale_index": scale_index,
        "geometry_definition_version": "2_missing_detection_is_unknown",
        "geometry_limitations": [
            "Missing detection flags imply unknown status, not 100% detection.",
            "Reconstructed counts require explicit provider flags; the reconstruction algorithm is unknown.",
            "The ball-nearest opponent is a coordinate proxy, not a verified ball carrier.",
        ],
        "block_seconds": BLOCK_SECONDS, "min_state_rows": MIN_STATE_ROWS,
        "baseline_naming": (
            "The stronger baseline is state-CONDITIONED kinematic, not pure "
            "kinematic: states encode goal-oriented ball x and turnover recency."
        ),
        "comparison_definitions": {
            "A_group_null_vs_published": "gain of the published model under its original baseline",
            "B_state_null_vs_published": "does the published model beat a state-conditioned baseline",
            "C_state_null_vs_refit": "what interaction adds once both sides share state information",
            "caution": (
                "B minus A is a descriptive change under a different baseline, "
                "not an identified confounded share of A."
            ),
        },
        "comparisons": {},
        "status": (
            "exploratory holdout diagnostic over a reused partition; "
            "not confirmatory and not preregistered"
        ),
    }
    for label in COMPARISONS:
        summary["comparisons"][label] = {}
        for state in ("__all__",) + tuple(DEFENSIVE_STATES):
            scored = [
                r for r in rows
                if r["state"] == state and r.get("comparison") == label and r["status"] == "ok"
            ]
            skipped = [
                r for r in rows
                if r["state"] == state and r["status"] == "insufficient"
            ]
            if not scored:
                summary["comparisons"][label][state] = {
                    "folds_scored": 0, "folds_insufficient": len(skipped)
                }
                continue
            gains = np.asarray([r["gain_pct"] for r in scored])
            entry: dict[str, Any] = {
                "folds_scored": len(scored), "folds_insufficient": len(skipped),
                "mean_gain_pct": round(float(gains.mean()), 4),
                "median_gain_pct": round(float(np.median(gains)), 4),
                "min_gain_pct": round(float(gains.min()), 4),
                "folds_positive": int((gains > 0).sum()),
                "mean_coverage": round(float(np.mean([r["coverage"] for r in scored])), 4),
                "mean_baseline_rmse": round(
                    float(np.mean([r["baseline_rmse"] for r in scored])), 5
                ),
                "mean_absolute_gain_metres": round(
                    float(np.mean([r["absolute_gain_metres"] for r in scored])), 6
                ),
                "mean_paired_sq_improvement": round(
                    float(np.mean([r["mean_paired_sq_improvement"] for r in scored])), 8
                ),
                "total_time_blocks": int(sum(r["time_blocks"] for r in scored)),
                "min_fold_rows": int(min(r["rows"] for r in scored)),
            }
            for key in scored[0]:
                if key.startswith("mean_opponents") or key.startswith("mean_detected_opponents") \
                        or key.startswith("mean_reconstructed_opponents") \
                        or key.startswith("mean_distance_to") or key == "mean_opponent_detected_share":
                    values = [r[key] for r in scored if r[key] is not None]
                    entry[key] = round(float(np.mean(values)), 4) if values else None
            summary["comparisons"][label][state] = entry

    stem = f"{source.lower()}_h{horizon:g}"
    summary["runtime_seconds"] = round(time.time() - started, 1)
    (destination / f"summary_{stem}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    for name, payload in (("folds", rows), ("cell_diagnostics", diagnostics)):
        fieldnames: list[str] = []
        for row in payload:
            for key in row:
                if key not in fieldnames:
                    fieldnames.append(key)
        with (destination / f"{name}_{stem}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(payload)
    return summary


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "Metrica")
