"""Re-run the strong-null holdout on provider-observed anchors only.

SkillCorner is broadcast-reconstructed: ``GameArrays.observed_mask`` marks which
positions the provider actually detected, and everything else in ``xy`` is the
provider's own interpolation. ``evaluate_strong_kinematic_null.py`` never reads
that mask, so the published SkillCorner headline mixes two different quantities:

  * anchors where the subject was detected at t and t+h -- the model is scored
    against an observed endpoint;
  * anchors where it was not -- the model is scored against the provider's
    interpolator, which already assumes smooth motion.

Since the whole experiment asks whether spatial interaction explains departures
from smooth motion, the second kind of anchor is close to circular. This script
recomputes the leave-one-match-out interaction gain on three nested anchor sets
so the two can be told apart.

Sets
----
``all``               every anchor, i.e. the published configuration
``target_observed``   subject detected at both t and t+h
``target_and_scene``  additionally requires a detected scene share above a floor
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

OUTPUT = ROOT / "outputs" / "observed_anchor_sensitivity"


def _interaction_gain(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Extract Phase-2 gain over the general kinematic null from metric rows."""
    by_model = {row["model"]: row for row in rows}
    baseline = by_model["general_kinematic"]["position_rmse"]
    full = by_model["phase2_interaction"]["position_rmse"]
    return {
        "general_kinematic_rmse": float(baseline),
        "phase2_rmse": float(full),
        "interaction_gain_pct": float((baseline - full) / baseline * 100.0),
    }


def run(source: str, *, horizon: float, scale_index: int, scene_floor: float) -> dict[str, Any]:
    """Compare interaction gain across nested anchor-observation filters."""
    started = time.time()
    config = strong_null.StrongKinematicNullConfig()
    config.validate()
    matches = strong_null._load_source(source, config)
    cache = strong_null.SampleCache(matches, config)
    match_ids = sorted(matches)

    definitions = ("all", "target_observed", "target_and_scene")
    rows: list[dict[str, Any]] = []

    for held_out in match_ids:
        train_ids = [m for m in match_ids if m != held_out]
        test_full = cache.get(held_out, horizon, scale_index)
        train_full = concatenate_strong_samples(
            [cache.get(m, horizon, scale_index) for m in train_ids]
        )

        for definition in definitions:
            train = _apply_filter(train_full, definition, scene_floor)
            test = _apply_filter(test_full, definition, scene_floor)
            if train.phase2.size < 5000 or test.phase2.size < 1000:
                rows.append(
                    {
                        "source": source, "test_match": held_out,
                        "anchor_set": definition, "test_anchors": int(test.phase2.size),
                        "status": "insufficient_rows",
                    }
                )
                continue
            suite = fit_strong_model_suite(train)
            metrics = _interaction_gain(evaluate_strong_model_suite(test, suite))
            rows.append(
                {
                    "source": source, "test_match": held_out,
                    "anchor_set": definition,
                    "train_anchors": int(train.phase2.size),
                    "test_anchors": int(test.phase2.size),
                    "test_anchor_share": round(
                        test.phase2.size / test_full.phase2.size, 4
                    ),
                    "status": "ok",
                    **{k: round(v, 6) for k, v in metrics.items()},
                }
            )
        done = rows[-1]
        print(
            f"{held_out}: "
            + "  ".join(
                f"{r['anchor_set']}={r.get('interaction_gain_pct', float('nan')):.3f}%"
                for r in rows[-len(definitions):]
            ),
            flush=True,
        )

    summary: dict[str, Any] = {
        "source": source,
        "horizon_seconds": horizon,
        "scale_index": scale_index,
        "scene_floor": scene_floor,
        "folds": len(match_ids),
        "by_anchor_set": {},
        "runtime_seconds": round(time.time() - started, 1),
    }
    for definition in definitions:
        gains = [
            r["interaction_gain_pct"]
            for r in rows
            if r["anchor_set"] == definition and r["status"] == "ok"
        ]
        shares = [
            r["test_anchor_share"]
            for r in rows
            if r["anchor_set"] == definition and r["status"] == "ok"
        ]
        if not gains:
            continue
        summary["by_anchor_set"][definition] = {
            "folds_scored": len(gains),
            "mean_gain_pct": round(float(np.mean(gains)), 4),
            "median_gain_pct": round(float(np.median(gains)), 4),
            "min_gain_pct": round(float(np.min(gains)), 4),
            "folds_positive": int(np.sum(np.asarray(gains) > 0)),
            "mean_anchor_share": round(float(np.mean(shares)), 4),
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
                "source", "test_match", "anchor_set", "train_anchors", "test_anchors",
                "test_anchor_share", "status", "general_kinematic_rmse", "phase2_rmse",
                "interaction_gain_pct",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def _apply_filter(samples: Any, definition: str, scene_floor: float) -> Any:
    """Return the anchor subset named by ``definition``."""
    if definition == "all":
        return samples
    mask = samples.phase2.target_observed.copy()
    if definition == "target_and_scene":
        mask = mask & (samples.phase2.scene_observed_ratio >= scene_floor)
    return subset_strong_samples(samples, mask)


def main() -> None:
    """Parse arguments and run the observation-filter sensitivity analysis."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="SkillCorner", choices=("Metrica", "SkillCorner"))
    parser.add_argument("--horizon", type=float, default=1.0)
    parser.add_argument("--scale-index", type=int, default=2)
    parser.add_argument("--scene-floor", type=float, default=0.75)
    args = parser.parse_args()
    run(
        args.source,
        horizon=args.horizon,
        scale_index=args.scale_index,
        scene_floor=args.scene_floor,
    )


if __name__ == "__main__":
    main()
