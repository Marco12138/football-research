"""Calibrate empirical ranges for strictly causal Phase-2 predictions."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.config import TrajectoryBaselineConfig  # noqa: E402
from football_analytics.defensive_forces import (  # noqa: E402
    derive_causal_velocities,
    infer_position_groups,
    load_game_arrays,
)
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    build_phase2_samples,
    concatenate_samples,
    fit_model_suite,
    infer_possession_event_first,
    load_metrica_events,
    predict_model_positions,
)
from football_analytics.trajectory_baseline import (  # noqa: E402
    empirical_coverage,
    empirical_prediction_radii,
)


DATA = ROOT / "data" / "downloads" / "metrica"
OUTPUT = ROOT / "outputs" / "trajectory_baseline_causal"
GAME_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")
FOLDS = (
    (("sample-game-1", "sample-game-2"), "sample-game-3"),
    (("sample-game-1", "sample-game-3"), "sample-game-2"),
    (("sample-game-2", "sample-game-3"), "sample-game-1"),
)
HORIZONS = (0.2, 0.4, 1.0)
MODELS = ("constant_velocity_causal_matched", "phase2_causal")


def run_evaluation() -> dict[str, Any]:
    """Fit nested match-isolated calibration ranges and verify outer coverage."""
    config = TrajectoryBaselineConfig()
    config.validate()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    samples: dict[tuple[str, float], Any] = {}
    for game_id in GAME_IDS:
        game = load_game_arrays(DATA / game_id)
        events = load_metrica_events(DATA / game_id)
        groups = infer_position_groups(game)
        possession = infer_possession_event_first(game, events)
        velocity = derive_causal_velocities(
            game.xy,
            game.timestamp,
            game.period,
            history_seconds=config.cv_history_seconds,
            max_speed=config.player_max_speed,
        )
        for horizon in HORIZONS:
            samples[(game_id, horizon)] = build_phase2_samples(
                game,
                groups,
                possession,
                horizon_frames=int(round(horizon * game.fps)),
                step=max(1, int(round(config.sample_step_seconds * game.fps))),
                velocity_mode="causal_history",
                velocity_history_seconds=config.cv_history_seconds,
                velocity_max_speed=config.player_max_speed,
                velocity_override=velocity,
            )
        print(f"loaded {game_id} causal calibration samples", flush=True)

    coverage_rows: list[dict[str, Any]] = []
    payload: dict[str, Any] = {
        "schema_version": 1,
        "source": "Metrica Sports Sample Games 1-3",
        "source_pooled": False,
        "model_version": "phase2_causal",
        "velocity_source": "strictly_causal_trailing_ols_0.2s",
        "method": (
            "outer leave-one-match-out validation with nested leave-one-training-"
            "match-out residual calibration"
        ),
        "coverage_gate": {
            "nominal": 0.8,
            "lower": config.coverage_lower_bound,
            "upper": config.coverage_upper_bound,
        },
        "folds": [],
        "limitations": [
            "Only three anonymous Metrica sample matches are available.",
            "Each inner calibration model is trained on one complete match only.",
            "Empirical radial ranges are not parametric confidence intervals.",
        ],
    }
    for train_games, test_game in FOLDS:
        fold_rows: list[dict[str, Any]] = []
        for horizon in HORIZONS:
            outer_train = concatenate_samples([
                samples[(game_id, horizon)] for game_id in train_games
            ])
            outer_suite = fit_model_suite(outer_train)
            calibration_errors: dict[str, list[np.ndarray]] = {
                model: [] for model in MODELS
            }
            for calibration_game in train_games:
                inner_train_game = next(
                    game_id for game_id in train_games if game_id != calibration_game
                )
                inner_suite = fit_model_suite(samples[(inner_train_game, horizon)])
                errors = _model_errors(
                    samples[(calibration_game, horizon)], inner_suite
                )
                for model in MODELS:
                    calibration_errors[model].append(errors[model])
            test_errors = _model_errors(samples[(test_game, horizon)], outer_suite)
            for model in MODELS:
                train_errors = np.concatenate(calibration_errors[model])
                radii = empirical_prediction_radii(
                    train_errors, config.calibration_quantiles
                )
                for nominal in config.calibration_quantiles:
                    key = f"p{int(round(nominal * 100))}"
                    radius = radii.get(key)
                    coverage = (
                        empirical_coverage(test_errors[model], float(radius))
                        if radius is not None else None
                    )
                    row = {
                        "fold": f"train_{'+'.join(train_games)}__test_{test_game}",
                        "train_games": "+".join(train_games),
                        "test_game": test_game,
                        "entity_type": "player",
                        "model": model,
                        "horizon_seconds": horizon,
                        "nominal_coverage": nominal,
                        "empirical_radius": radius,
                        "actual_coverage": coverage,
                        "average_width": None if radius is None else 2 * float(radius),
                        "calibration_status": _coverage_status(
                            nominal, coverage, config
                        ),
                        "calibration_sample_count": int(train_errors.size),
                        "test_sample_count": int(test_errors[model].size),
                        "calibration_residual_protocol": (
                            "nested_leave_one_training_match_out"
                        ),
                    }
                    coverage_rows.append(row)
                    fold_rows.append(row)
        payload["folds"].append({
            "train_games": list(train_games),
            "test_game": test_game,
            "ranges": fold_rows,
        })
    _write_csv(OUTPUT / "coverage.csv", coverage_rows)
    (OUTPUT / "uncertainty_calibration.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    phase80 = [
        row for row in coverage_rows
        if row["model"] == "phase2_causal"
        and abs(float(row["nominal_coverage"]) - 0.8) < 1e-9
    ]
    passed = [
        row for row in phase80
        if row["calibration_status"] == "passed_empirical_80_range"
    ]
    summary = {
        "schema_version": 1,
        "model": "phase2_causal",
        "empirical_80_ranges_passed": len(passed),
        "empirical_80_ranges_total": len(phase80),
        "all_empirical_80_ranges_passed": len(passed) == len(phase80),
        "folds": [{
            "test_game": row["test_game"],
            "horizon_seconds": row["horizon_seconds"],
            "radius": row["empirical_radius"],
            "coverage": row["actual_coverage"],
            "status": row["calibration_status"],
        } for row in phase80],
        "default_range_label": (
            "80% empirical prediction range"
            if len(passed) == len(phase80)
            else "calibration not passed for every fold/horizon"
        ),
    }
    (OUTPUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def _model_errors(samples: Any, suite: dict[str, Any]) -> dict[str, np.ndarray]:
    """Return paired endpoint errors for causal CV and causal Phase 2."""
    return {
        "constant_velocity_causal_matched": np.linalg.norm(
            predict_model_positions(samples, suite, "constant_velocity")
            - samples.true_positions,
            axis=1,
        ),
        "phase2_causal": np.linalg.norm(
            predict_model_positions(samples, suite, "phase2")
            - samples.true_positions,
            axis=1,
        ),
    }


def _coverage_status(
    nominal: float,
    coverage: float | None,
    config: TrajectoryBaselineConfig,
) -> str:
    """Apply the existing preregistered 75%-85% nominal-80% gate."""
    if coverage is None:
        return "insufficient_data"
    if abs(nominal - 0.8) > 1e-9:
        return "descriptive_empirical_range"
    if config.coverage_lower_bound <= coverage <= config.coverage_upper_bound:
        return "passed_empirical_80_range"
    return "calibration_failed"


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
