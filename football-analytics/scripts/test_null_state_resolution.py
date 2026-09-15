"""Give the kinematic null the same state resolution the interaction model has.

``fit_strong_model_suite`` fits the general kinematic null with
``_fit_group_ridge(..., groups, ...)`` -- position group only -- and then fits the
interaction terms with ``_fit_state_ridge(..., groups, states, ...)`` -- position
group crossed with defensive state. The interaction model therefore carries
strictly more conditioning than the baseline it is scored against, so part of its
reported gain can be scenario-conditional kinematics rather than opponent
interaction.

This script refits the null at group x state resolution and remeasures the gain
against it, holding every other setting fixed. The difference between the two
gains is the share of the published number that a state-aware kinematic baseline
already explains.

Exploratory. No preregistered criterion applies.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
sys.path.insert(0, str(ROOT / "scripts"))

from football_analytics import strong_kinematic_null as skn  # noqa: E402
from football_analytics.strong_kinematic_null import (  # noqa: E402
    concatenate_strong_samples,
    endpoint_residual,
    kinematic_features,
)

import evaluate_strong_kinematic_null as strong_null  # noqa: E402

OUTPUT = ROOT / "outputs" / "null_state_resolution"


def _rmse(prediction: np.ndarray, truth: np.ndarray) -> float:
    """Endpoint RMSE in metres."""
    return float(np.sqrt(np.mean(np.linalg.norm(prediction - truth, axis=1) ** 2)))


def _fit_and_score(
    train: Any,
    test: Any,
    *,
    state_aware_null: bool,
    alpha: float,
    min_state_samples: int,
) -> dict[str, float]:
    """Fit null then interaction on the null's residual; score on held-out rows."""
    train_motion = kinematic_features(train)
    train_target = endpoint_residual(train)

    if state_aware_null:
        null_model = skn._fit_state_ridge(
            train_motion, train_target, train.phase2.groups, train.phase2.states,
            skn.KINEMATIC_TERM_NAMES, alpha, min_state_samples,
        )
        null_train = skn._predict_state_ridge(
            train_motion, train.phase2.groups, train.phase2.states, null_model
        )
    else:
        null_model = skn._fit_group_ridge(
            train_motion, train_target, train.phase2.groups,
            skn.KINEMATIC_TERM_NAMES, alpha,
        )
        null_train = skn._predict_group_ridge(
            train_motion, train.phase2.groups, null_model
        )

    duration = train.phase2.prediction_duration
    interaction_model = skn._fit_state_ridge(
        train.phase2.phase2_features[:, 1:] * duration,
        train_target - null_train,
        train.phase2.groups,
        train.phase2.states,
        tuple(skn.INTERACTION_TERM_NAMES),
        alpha,
        min_state_samples,
    )

    test_motion = kinematic_features(test)
    anchor = test.phase2.positions + test.phase2.prediction_duration * test.phase2.velocities
    if state_aware_null:
        null_test = skn._predict_state_ridge(
            test_motion, test.phase2.groups, test.phase2.states, null_model
        )
    else:
        null_test = skn._predict_group_ridge(test_motion, test.phase2.groups, null_model)
    interaction_test = skn._predict_state_ridge(
        test.phase2.phase2_features[:, 1:] * test.phase2.prediction_duration,
        test.phase2.groups,
        test.phase2.states,
        interaction_model,
    )

    truth = test.phase2.true_positions
    null_rmse = _rmse(anchor + null_test, truth)
    full_rmse = _rmse(anchor + null_test + interaction_test, truth)
    return {
        "null_rmse": null_rmse,
        "full_rmse": full_rmse,
        "absolute_gain_metres": null_rmse - full_rmse,
        "interaction_gain_pct": (null_rmse - full_rmse) / null_rmse * 100.0,
    }


def run(source: str, *, horizon: float, scale_index: int, alpha: float) -> dict[str, Any]:
    """Compare interaction gain over a group-only versus a group-by-state null."""
    started = time.time()
    config = strong_null.StrongKinematicNullConfig()
    config.validate()
    matches = strong_null._load_source(source, config)
    cache = strong_null.SampleCache(matches, config)
    match_ids = sorted(matches)

    rows: list[dict[str, Any]] = []
    for held_out in match_ids:
        train = concatenate_strong_samples(
            [cache.get(m, horizon, scale_index) for m in match_ids if m != held_out]
        )
        test = cache.get(held_out, horizon, scale_index)
        for label, state_aware in (("group_only_null", False), ("group_x_state_null", True)):
            metrics = _fit_and_score(
                train, test,
                state_aware_null=state_aware,
                alpha=alpha,
                min_state_samples=skn.MIN_STATE_SAMPLES,
            )
            rows.append(
                {
                    "source": source, "test_match": held_out, "null_variant": label,
                    "test_rows": int(test.phase2.size),
                    **{k: round(v, 6) for k, v in metrics.items()},
                }
            )
        published, state_aware_row = rows[-2], rows[-1]
        print(
            f"{held_out}: group_only={published['interaction_gain_pct']:.3f}%  "
            f"group_x_state={state_aware_row['interaction_gain_pct']:.3f}%  "
            f"null_rmse {published['null_rmse']:.5f} -> {state_aware_row['null_rmse']:.5f}",
            flush=True,
        )

    summary: dict[str, Any] = {
        "source": source, "horizon_seconds": horizon, "scale_index": scale_index,
        "folds": len(match_ids), "variants": {},
        "status": "exploratory; no preregistered criterion applies",
    }
    for label in ("group_only_null", "group_x_state_null"):
        scored = [r for r in rows if r["null_variant"] == label]
        gains = np.asarray([r["interaction_gain_pct"] for r in scored])
        summary["variants"][label] = {
            "mean_gain_pct": round(float(gains.mean()), 4),
            "median_gain_pct": round(float(np.median(gains)), 4),
            "min_gain_pct": round(float(gains.min()), 4),
            "folds_positive": int((gains > 0).sum()),
            "folds": len(scored),
            "mean_null_rmse": round(float(np.mean([r["null_rmse"] for r in scored])), 5),
            "mean_absolute_gain_metres": round(
                float(np.mean([r["absolute_gain_metres"] for r in scored])), 6
            ),
        }
    before = summary["variants"]["group_only_null"]["mean_gain_pct"]
    after = summary["variants"]["group_x_state_null"]["mean_gain_pct"]
    summary["gain_difference_pp_not_a_decomposition"] = round(before - after, 4)
    summary["remaining_share_of_published"] = (
        round(after / before, 4) if before else None
    )
    summary["note"] = (
        "Both variants refit the null AND the interaction terms, and each gain "
        "carries its own denominator, so the difference is a model-specification "
        "sensitivity result -- NOT a decomposition of the published gain and NOT "
        "an identified confounded share. The stronger baseline is state-CONDITIONED "
        "kinematic, not pure kinematic: states encode goal-oriented ball x and "
        "turnover recency. For the three comparisons kept separate, and per-state "
        "results, see scripts/test_frozen_state_stratification.py."
    )

    OUTPUT.mkdir(parents=True, exist_ok=True)
    stem = f"{source.lower()}_h{horizon:g}"
    (OUTPUT / f"summary_{stem}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (OUTPUT / f"folds_{stem}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def main() -> None:
    """Parse arguments and run the null-resolution comparison."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="Metrica", choices=("Metrica", "SkillCorner"))
    parser.add_argument("--horizon", type=float, default=1.0)
    parser.add_argument("--scale-index", type=int, default=2)
    parser.add_argument("--alpha", type=float, default=10.0)
    args = parser.parse_args()
    run(args.source, horizon=args.horizon, scale_index=args.scale_index, alpha=args.alpha)


if __name__ == "__main__":
    main()
