"""Separate the scoring-sample effect from the refit effect in anchor filtering.

``scripts/test_observed_anchor_sensitivity.py`` filtered the training set and the
test set together and refit, so the 0.931 -> 1.184 move confounded three things:
which rows were scored, which rows the coefficients came from, and the
coefficients themselves. This script crosses the two factors explicitly.

Factors
-------
coefficients : ``theta_all``  fitted on the unfiltered training matches
               ``theta_obs``  fitted on detected-target rows only
test rows    : ``all`` / ``target_detected`` / ``target_not_detected``

The published configuration is (``theta_all``, ``all``). Holding coefficients at
``theta_all`` and moving only the test rows isolates the scoring-sample effect;
holding test rows fixed and moving the coefficients isolates the refit effect.

Reporting note
--------------
The gain is a ratio whose denominator is the kinematic-null RMSE **on that same
subset**. Subsets differ in difficulty, so gains are not comparable in isolation
and absolute RMSEs are reported alongside every ratio.

Terminology: rows without a provider detection flag are called *not detected*,
not *interpolated* -- the provider's reconstruction algorithm is unknown.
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

from football_analytics.strong_kinematic_null import (  # noqa: E402
    concatenate_strong_samples,
    evaluate_strong_model_suite,
    fit_strong_model_suite,
    subset_strong_samples,
)

import evaluate_strong_kinematic_null as strong_null  # noqa: E402

OUTPUT = ROOT / "outputs" / "anchor_effect_decomposition"
COEFFICIENT_SETS = ("theta_all", "theta_obs")
TEST_SETS = ("all", "target_detected", "target_not_detected")
MIN_TEST_ROWS = 1000
MIN_TRAIN_ROWS = 5000


def _metrics(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Pull kinematic-null and Phase-2 RMSE plus their ratio from metric rows."""
    by_model = {row["model"]: row for row in rows}
    baseline = float(by_model["general_kinematic"]["position_rmse"])
    full = float(by_model["phase2_interaction"]["position_rmse"])
    return {
        "general_kinematic_rmse": baseline,
        "phase2_rmse": full,
        "absolute_gain_metres": baseline - full,
        "interaction_gain_pct": (baseline - full) / baseline * 100.0,
    }


def run(source: str, *, horizon: float, scale_index: int) -> dict[str, Any]:
    """Cross coefficient origin with test-row definition on identical folds."""
    started = time.time()
    config = strong_null.StrongKinematicNullConfig()
    config.validate()
    matches = strong_null._load_source(source, config)
    cache = strong_null.SampleCache(matches, config)
    match_ids = sorted(matches)

    for match_id in match_ids:
        if matches[match_id].game.observed_mask is None:
            raise SystemExit(
                f"{source}/{match_id} carries no provider detection flag; "
                "target_detected is then a convention rather than a measurement "
                "and this decomposition is not defined. Run on a source whose "
                "loader populates observed_mask."
            )

    rows: list[dict[str, Any]] = []
    for held_out in match_ids:
        train_ids = [m for m in match_ids if m != held_out]
        train_all = concatenate_strong_samples(
            [cache.get(m, horizon, scale_index) for m in train_ids]
        )
        train_obs = subset_strong_samples(train_all, train_all.phase2.target_observed)
        test_full = cache.get(held_out, horizon, scale_index)
        detected = test_full.phase2.target_observed

        if train_obs.phase2.size < MIN_TRAIN_ROWS:
            raise SystemExit(f"fold {held_out}: detected training rows below floor")

        suites = {
            "theta_all": fit_strong_model_suite(train_all),
            "theta_obs": fit_strong_model_suite(train_obs),
        }
        test_rows = {
            "all": test_full,
            "target_detected": subset_strong_samples(test_full, detected),
            "target_not_detected": subset_strong_samples(test_full, ~detected),
        }

        for coefficients, suite in suites.items():
            for test_name, samples in test_rows.items():
                if samples.phase2.size < MIN_TEST_ROWS:
                    rows.append(
                        {
                            "source": source, "test_match": held_out,
                            "coefficients": coefficients, "test_set": test_name,
                            "test_rows": int(samples.phase2.size),
                            "status": "insufficient_rows",
                        }
                    )
                    continue
                metrics = _metrics(evaluate_strong_model_suite(samples, suite))
                rows.append(
                    {
                        "source": source, "test_match": held_out,
                        "coefficients": coefficients, "test_set": test_name,
                        "train_rows": int(
                            (train_all if coefficients == "theta_all" else train_obs).phase2.size
                        ),
                        "test_rows": int(samples.phase2.size),
                        "test_row_share": round(
                            samples.phase2.size / test_full.phase2.size, 4
                        ),
                        "status": "ok",
                        **{key: round(value, 6) for key, value in metrics.items()},
                    }
                )
        print(
            f"{held_out}: "
            + "  ".join(
                f"{r['coefficients'][6:]}/{r['test_set'][:9]}="
                f"{r.get('interaction_gain_pct', float('nan')):.3f}%"
                for r in rows[-6:]
                if r["status"] == "ok"
            ),
            flush=True,
        )

    cells: dict[str, Any] = {}
    for coefficients in COEFFICIENT_SETS:
        for test_name in TEST_SETS:
            scored = [
                r for r in rows
                if r["coefficients"] == coefficients
                and r["test_set"] == test_name
                and r["status"] == "ok"
            ]
            if not scored:
                continue
            gains = np.asarray([r["interaction_gain_pct"] for r in scored])
            cells[f"{coefficients}|{test_name}"] = {
                "folds": len(scored),
                "mean_gain_pct": round(float(gains.mean()), 4),
                "median_gain_pct": round(float(np.median(gains)), 4),
                "min_gain_pct": round(float(gains.min()), 4),
                "folds_positive": int((gains > 0).sum()),
                "mean_kinematic_rmse": round(
                    float(np.mean([r["general_kinematic_rmse"] for r in scored])), 5
                ),
                "mean_absolute_gain_metres": round(
                    float(np.mean([r["absolute_gain_metres"] for r in scored])), 6
                ),
                "mean_test_row_share": round(
                    float(np.mean([r["test_row_share"] for r in scored])), 4
                ),
            }

    def value(coefficients: str, test_name: str) -> float | None:
        cell = cells.get(f"{coefficients}|{test_name}")
        return cell["mean_gain_pct"] if cell else None

    published = value("theta_all", "all")
    scoring_only = value("theta_all", "target_detected")
    refit_and_scoring = value("theta_obs", "target_detected")
    refit_only = value("theta_obs", "all")
    not_detected = value("theta_all", "target_not_detected")

    decomposition = {
        "published_configuration": published,
        "scoring_sample_effect_pp": (
            round(scoring_only - published, 4)
            if None not in (scoring_only, published) else None
        ),
        "refit_effect_on_detected_pp": (
            round(refit_and_scoring - scoring_only, 4)
            if None not in (refit_and_scoring, scoring_only) else None
        ),
        "refit_effect_on_common_rows_pp": (
            round(refit_only - published, 4)
            if None not in (refit_only, published) else None
        ),
        "combined_pp": (
            round(refit_and_scoring - published, 4)
            if None not in (refit_and_scoring, published) else None
        ),
        "not_detected_rows_gain_pct": not_detected,
        "note": (
            "Gains use each subset's own kinematic-null denominator; compare "
            "absolute RMSE columns before reading any difference as an effect "
            "size. Effects are not guaranteed additive."
        ),
    }

    summary = {
        "source": source,
        "horizon_seconds": horizon,
        "scale_index": scale_index,
        "folds": len(match_ids),
        "cells": cells,
        "decomposition": decomposition,
        "runtime_seconds": round(time.time() - started, 1),
        "status": "exploratory; no preregistered criterion applies",
    }

    OUTPUT.mkdir(parents=True, exist_ok=True)
    stem = f"{source.lower()}_h{horizon:g}"
    (OUTPUT / f"summary_{stem}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (OUTPUT / f"folds_{stem}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "source", "test_match", "coefficients", "test_set", "train_rows",
                "test_rows", "test_row_share", "status", "general_kinematic_rmse",
                "phase2_rmse", "absolute_gain_metres", "interaction_gain_pct",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def main() -> None:
    """Parse arguments and run the two-factor decomposition."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="SkillCorner", choices=("Metrica", "SkillCorner"))
    parser.add_argument("--horizon", type=float, default=1.0)
    parser.add_argument("--scale-index", type=int, default=2)
    args = parser.parse_args()
    run(args.source, horizon=args.horizon, scale_index=args.scale_index)


if __name__ == "__main__":
    main()
