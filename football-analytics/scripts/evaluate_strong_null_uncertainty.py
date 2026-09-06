#!/usr/bin/env python3
"""Calibrate empirical ranges for the strong-null and nested Phase-2 models."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
sys.path.insert(0, str(ROOT / "scripts"))

from football_analytics.config import (  # noqa: E402
    StrongKinematicNullConfig,
    TrajectoryBaselineConfig,
)
from football_analytics.strong_kinematic_null import (  # noqa: E402
    concatenate_strong_samples,
    fit_strong_model_suite,
    predict_strong_model_suite,
)
from football_analytics.trajectory_baseline import (  # noqa: E402
    empirical_coverage,
    empirical_prediction_radii,
)
from evaluate_strong_kinematic_null import (  # noqa: E402
    SampleCache,
    _load_source,
    _select_scale_nested,
)


OUTPUT = ROOT / "outputs" / "strong_kinematic_null"
SOURCES = ("Metrica", "SkillCorner")
HORIZONS = (0.2, 0.4, 1.0)
MODELS = ("general_kinematic", "phase2_interaction")


def run_evaluation() -> dict[str, Any]:
    """Fit inner-match empirical radii and verify outer held-out coverage."""
    protocol = StrongKinematicNullConfig()
    coverage_config = TrajectoryBaselineConfig()
    protocol.validate()
    coverage_config.validate()
    rows: list[dict[str, Any]] = []
    source_summaries: dict[str, Any] = {}
    for source in SOURCES:
        matches = _load_source(source, protocol)
        cache = SampleCache(matches, protocol)
        match_ids = tuple(matches)
        for outer_test in match_ids:
            outer_train = tuple(value for value in match_ids if value != outer_test)
            scale_index, _ = _select_scale_nested(source, outer_train, cache, protocol)
            for horizon in HORIZONS:
                train = concatenate_strong_samples(
                    [cache.get(value, horizon, scale_index) for value in outer_train]
                )
                outer_suite = fit_strong_model_suite(train, alpha=protocol.ridge_alpha)
                test = cache.get(outer_test, horizon, scale_index)
                test_predictions = predict_strong_model_suite(test, outer_suite)
                calibration_errors: dict[str, list[np.ndarray]] = {
                    model: [] for model in MODELS
                }
                for calibration_match in outer_train:
                    inner_train = tuple(
                        value for value in outer_train if value != calibration_match
                    )
                    if not inner_train:
                        continue
                    inner_samples = concatenate_strong_samples(
                        [cache.get(value, horizon, scale_index) for value in inner_train]
                    )
                    inner_suite = fit_strong_model_suite(
                        inner_samples, alpha=protocol.ridge_alpha
                    )
                    calibration = cache.get(calibration_match, horizon, scale_index)
                    predictions = predict_strong_model_suite(calibration, inner_suite)
                    for model in MODELS:
                        calibration_errors[model].append(
                            np.linalg.norm(
                                predictions[model] - calibration.phase2.true_positions,
                                axis=1,
                            )
                        )
                for model in MODELS:
                    fitted_errors = np.concatenate(calibration_errors[model])
                    test_errors = np.linalg.norm(
                        test_predictions[model] - test.phase2.true_positions, axis=1
                    )
                    radii = empirical_prediction_radii(
                        fitted_errors, coverage_config.calibration_quantiles
                    )
                    for nominal in coverage_config.calibration_quantiles:
                        radius = radii[_radius_key(nominal)]
                        coverage = empirical_coverage(test_errors, float(radius))
                        rows.append(
                            {
                                "source": source,
                                "outer_test_match": outer_test,
                                "outer_train_matches": "+".join(outer_train),
                                "horizon_seconds": horizon,
                                "model": model,
                                "nominal_coverage": nominal,
                                "empirical_radius_metres": radius,
                                "actual_coverage": coverage,
                                "average_width_metres": 2 * float(radius),
                                "calibration_sample_count": int(fitted_errors.size),
                                "test_sample_count": int(test_errors.size),
                                "status": _status(nominal, coverage, coverage_config),
                                "calibration_protocol": "inner_complete_match_out",
                            }
                        )
        phase80 = [
            row for row in rows
            if row["source"] == source
            and row["model"] == "phase2_interaction"
            and abs(float(row["nominal_coverage"]) - 0.8) < 1e-9
        ]
        passed = [row for row in phase80 if row["status"] == "passed_empirical_80_range"]
        source_summaries[source] = {
            "passed_empirical_80_ranges": len(passed),
            "total_empirical_80_ranges": len(phase80),
            "all_passed": len(passed) == len(phase80),
            "mean_actual_coverage": float(np.mean([row["actual_coverage"] for row in phase80])),
        }
        print(f"calibrated {source}: {len(passed)}/{len(phase80)} 80% ranges passed", flush=True)
    _write_csv(OUTPUT / "uncertainty_coverage.csv", rows)
    payload = {
        "schema_version": 1,
        "model_version": "phase2_nested_on_strong_kinematic_null",
        "sources_pooled": False,
        "coverage_gate": {
            "nominal": 0.8,
            "lower": coverage_config.coverage_lower_bound,
            "upper": coverage_config.coverage_upper_bound,
        },
        "sources": source_summaries,
        "strict_all_ranges_passed": all(
            item["all_passed"] for item in source_summaries.values()
        ),
        "limitations": [
            "Radii are empirical held-out residual ranges, not parametric confidence intervals.",
            "Providers are calibrated and reported separately.",
        ],
    }
    (OUTPUT / "uncertainty_calibration.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    return payload


def _status(
    nominal: float,
    coverage: float | None,
    config: TrajectoryBaselineConfig,
) -> str:
    """Apply the pre-existing 75%-85% acceptance band to nominal 80%."""
    if coverage is None:
        return "insufficient_data"
    if abs(nominal - 0.8) > 1e-9:
        return "descriptive_empirical_range"
    if config.coverage_lower_bound <= coverage <= config.coverage_upper_bound:
        return "passed_empirical_80_range"
    return "calibration_failed"


def _radius_key(nominal: float) -> str:
    """Return the empirical-radii key for one nominal coverage level."""
    return f"p{int(round(float(nominal) * 100))}"


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write deterministic UTF-8 evidence rows."""
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run_evaluation()
