"""Evaluate deterministic trajectory baselines on three Metrica matches.

The protocol keeps complete matches isolated, uses native 25 Hz timestamps,
calibrates radial ranges on the two training matches, and verifies coverage on
the held-out match. Metrica and SkillCorner are never pooled.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.config import TrajectoryBaselineConfig  # noqa: E402
from football_analytics.defensive_forces import (  # noqa: E402
    GameArrays,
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
    forecast_trajectory,
    trajectory_metrics,
)


DATA = ROOT / "data" / "downloads" / "metrica"
OUTPUT = ROOT / "outputs" / "trajectory_baseline"
GAME_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")
FOLDS = (
    (("sample-game-1", "sample-game-2"), "sample-game-3"),
    (("sample-game-1", "sample-game-3"), "sample-game-2"),
    (("sample-game-2", "sample-game-3"), "sample-game-1"),
)
INTERACTION_HORIZONS = (0.2, 0.4, 1.0)
BASELINE_MODELS = (
    "stationary",
    "constant_velocity",
    "constant_acceleration",
    "linear_fit_1s",
)
PLAYER_MODELS = BASELINE_MODELS + ("phase2_matched_cv", "phase1", "phase2")


def run_evaluation() -> dict[str, Any]:
    """Run three-fold evaluation and persist all required evidence files."""
    config = TrajectoryBaselineConfig()
    config.validate()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "models").mkdir(parents=True, exist_ok=True)
    games: dict[str, GameArrays] = {}
    events: dict[str, Any] = {}
    groups: dict[str, dict[str, str]] = {}
    possessions: dict[str, Any] = {}
    set_piece_masks: dict[str, np.ndarray] = {}
    phase_samples: dict[tuple[str, float], Any] = {}
    for game_id in GAME_IDS:
        game = load_game_arrays(DATA / game_id)
        native_events = load_metrica_events(DATA / game_id)
        game_groups = infer_position_groups(game)
        possession = infer_possession_event_first(game, native_events)
        games[game_id] = game
        events[game_id] = native_events
        groups[game_id] = game_groups
        possessions[game_id] = possession
        set_piece_masks[game_id] = _set_piece_mask(game, native_events)
        for horizon in INTERACTION_HORIZONS:
            phase_samples[(game_id, horizon)] = build_phase2_samples(
                game,
                game_groups,
                possession,
                horizon_frames=int(round(horizon * game.fps)),
                step=max(1, int(round(config.sample_step_seconds * game.fps))),
            )
        print(f"loaded {game_id}: {len(game.frame)} frames at {game.fps:.1f} fps", flush=True)

    suites: dict[tuple[str, float], dict[str, Any]] = {}
    for train_games, test_game in FOLDS:
        fold = _fold_name(train_games, test_game)
        for horizon in INTERACTION_HORIZONS:
            train = concatenate_samples([phase_samples[(game_id, horizon)] for game_id in train_games])
            suite = fit_model_suite(train)
            suites[(fold, horizon)] = suite
            (OUTPUT / "models" / f"{test_game}-{horizon:.1f}.json").write_text(
                json.dumps(suite, ensure_ascii=False), encoding="utf-8"
            )

    cache: dict[tuple[str, str, float, str], dict[str, Any]] = {}
    overall_rows: list[dict[str, Any]] = []
    scenario_rows: list[dict[str, Any]] = []
    coverage_rows: list[dict[str, Any]] = []
    calibration_payload: dict[str, Any] = {
        "schema_version": 1,
        "source": "Metrica Sports Sample Games 1-3",
        "source_pooled": False,
        "coordinate_space": "105x68_metres",
        "timebase": "provider_native_timestamps_25fps",
        "method": "training-match empirical radial FDE quantiles",
        "coverage_gate": {
            "nominal": 0.8,
            "lower": config.coverage_lower_bound,
            "upper": config.coverage_upper_bound,
        },
        "folds": [],
        "limitations": [
            "Only three anonymous Metrica sample matches are evaluated.",
            "Player evaluation uses defensive samples eligible for Phase 2.",
            "Phase 1 and Phase 2 are evaluated only at 0.2, 0.4 and 1.0 seconds.",
            "Empirical radii are not parametric confidence intervals.",
        ],
    }
    for train_games, test_game in FOLDS:
        fold = _fold_name(train_games, test_game)
        fold_calibration: dict[str, Any] = {
            "fold": fold,
            "train_games": list(train_games),
            "test_game": test_game,
            "ranges": [],
        }
        for entity_type in ("player", "ball"):
            models = PLAYER_MODELS if entity_type == "player" else BASELINE_MODELS
            for horizon in config.horizons_seconds:
                if entity_type == "player" and horizon > 1.0:
                    models_for_horizon = BASELINE_MODELS
                else:
                    models_for_horizon = models
                train_results = [
                    _prediction_bundle(
                        game_id,
                        entity_type,
                        horizon,
                        fold,
                        games,
                        phase_samples,
                        suites,
                        set_piece_masks,
                        config,
                        cache,
                    )
                    for game_id in train_games
                ]
                test_result = _prediction_bundle(
                    test_game,
                    entity_type,
                    horizon,
                    fold,
                    games,
                    phase_samples,
                    suites,
                    set_piece_masks,
                    config,
                    cache,
                )
                threshold = (
                    config.player_miss_threshold
                    if entity_type == "player"
                    else config.ball_miss_threshold
                )
                for model in models_for_horizon:
                    if model not in test_result["predictions"]:
                        continue
                    train_errors = np.concatenate([
                        item["final_errors"][model] for item in train_results
                        if model in item["final_errors"]
                    ])
                    test_errors = test_result["final_errors"][model]
                    radii = empirical_prediction_radii(
                        train_errors, config.calibration_quantiles
                    )
                    coverage_by_level: dict[str, float | None] = {}
                    for level in config.calibration_quantiles:
                        key = f"p{int(round(level * 100))}"
                        radius = radii.get(key)
                        coverage = empirical_coverage(test_errors, float(radius)) if radius is not None else None
                        coverage_by_level[key] = coverage
                        status = _coverage_status(level, coverage, config)
                        row = {
                            "fold": fold,
                            "train_games": "+".join(train_games),
                            "test_game": test_game,
                            "entity_type": entity_type,
                            "model": model,
                            "horizon_seconds": horizon,
                            "nominal_coverage": level,
                            "empirical_radius": radius,
                            "actual_coverage": coverage,
                            "average_width": None if radius is None else 2.0 * float(radius),
                            "calibration_status": status,
                            "train_sample_count": int(train_errors.size),
                            "test_sample_count": int(test_errors.size),
                        }
                        coverage_rows.append(row)
                        fold_calibration["ranges"].append(row)
                    metrics = trajectory_metrics(
                        test_result["actual"],
                        test_result["predictions"][model],
                        test_result["times"],
                        miss_threshold=threshold,
                    )
                    overall_rows.append({
                        "fold": fold,
                        "train_games": "+".join(train_games),
                        "test_game": test_game,
                        "entity_type": entity_type,
                        "model": model,
                        "horizon_seconds": horizon,
                        "scope": "overall",
                        "scope_value": "all",
                        **metrics,
                        "empirical_80_radius": radii.get("p80"),
                        "empirical_80_coverage": coverage_by_level.get("p80"),
                        "empirical_80_status": _coverage_status(
                            0.8, coverage_by_level.get("p80"), config
                        ),
                    })
                    if model in {"constant_velocity", "constant_acceleration", "phase2"}:
                        scenario_rows.extend(
                            _scenario_metrics(
                                test_result,
                                model,
                                threshold,
                                fold,
                                train_games,
                                test_game,
                                entity_type,
                                horizon,
                            )
                        )
        calibration_payload["folds"].append(fold_calibration)

    _write_csv(OUTPUT / "evaluation.csv", overall_rows + scenario_rows)
    _write_csv(OUTPUT / "cross_validation.csv", overall_rows)
    _write_csv(OUTPUT / "coverage.csv", coverage_rows)
    _write_csv(OUTPUT / "scenario_summary.csv", scenario_rows)
    (OUTPUT / "uncertainty_calibration.json").write_text(
        json.dumps(calibration_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    summary = _build_summary(overall_rows, coverage_rows, scenario_rows, config)
    (OUTPUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def _prediction_bundle(
    game_id: str,
    entity_type: str,
    horizon: float,
    fold: str,
    games: dict[str, GameArrays],
    phase_samples: dict[tuple[str, float], Any],
    suites: dict[tuple[str, float], dict[str, Any]],
    set_piece_masks: dict[str, np.ndarray],
    config: TrajectoryBaselineConfig,
    cache: dict[tuple[str, str, float, str], dict[str, Any]],
) -> dict[str, Any]:
    """Build aligned truth and predictions for one game/entity/horizon/fold."""
    cache_fold = fold if entity_type == "player" and horizon <= 1.0 else "__shared__"
    key = (game_id, entity_type, horizon, cache_fold)
    if key in cache:
        return cache[key]
    game = games[game_id]
    checkpoints = np.array(
        [value for value in config.horizons_seconds if value <= horizon + 1e-9],
        dtype=float,
    )
    if entity_type == "player":
        starts, entities, scenarios = _player_start_rows(
            game_id, horizon, phase_samples, set_piece_masks[game_id], game
        )
    else:
        starts, entities, scenarios = _ball_start_rows(game, horizon, config)
    actual_rows: list[np.ndarray] = []
    baseline_rows: dict[str, list[np.ndarray]] = defaultdict(list)
    retained_starts: list[int] = []
    retained_entities: list[int] = []
    retained_scenarios: list[str] = []
    for start, entity, scenario in zip(starts, entities, scenarios):
        series = game.xy[:, entity] if entity_type == "player" else game.ball
        target_indices = _target_indices(game, int(start), checkpoints, config)
        if target_indices is None:
            continue
        truth = series[target_indices]
        origin = series[int(start)]
        if not np.all(np.isfinite(truth)) or not np.all(np.isfinite(origin)):
            continue
        history_start = int(np.searchsorted(
            game.timestamp,
            game.timestamp[int(start)] - config.history_seconds - 1e-9,
            side="left",
        ))
        history_times = game.timestamp[history_start : int(start) + 1]
        history_xy = series[history_start : int(start) + 1]
        try:
            forecast = forecast_trajectory(
                history_times,
                history_xy,
                checkpoints,
                entity_type=entity_type,
                config=config,
            )
        except ValueError:
            continue
        actual_rows.append(np.vstack([origin, truth]))
        for model, prediction in forecast.predictions.items():
            baseline_rows[model].append(np.vstack([origin, prediction]))
        retained_starts.append(int(start))
        retained_entities.append(int(entity))
        retained_scenarios.append(str(scenario))
    times = np.concatenate([[0.0], checkpoints])
    actual = np.asarray(actual_rows, dtype=float)
    predictions = {
        model: np.asarray(rows, dtype=float) for model, rows in baseline_rows.items()
    }
    if entity_type == "player" and horizon <= 1.0 and actual.size:
        selected_keys = list(zip(retained_starts, retained_entities))
        for model in ("phase2_matched_cv", "phase1", "phase2"):
            model_paths: list[np.ndarray] = []
            maps = []
            for checkpoint in checkpoints:
                samples = phase_samples[(game_id, float(checkpoint))]
                endpoints = (
                    samples.positions + samples.velocities * float(checkpoint)
                    if model == "phase2_matched_cv"
                    else predict_model_positions(
                        samples, suites[(fold, float(checkpoint))], model
                    )
                )
                maps.append({
                    (int(frame), int(player)): endpoint
                    for frame, player, endpoint in zip(
                        samples.frame_indices, samples.player_indices, endpoints
                    )
                })
            keep = np.array([
                all(pair in mapping for mapping in maps) for pair in selected_keys
            ], dtype=bool)
            if not np.all(keep):
                actual = actual[keep]
                retained_starts = [value for value, flag in zip(retained_starts, keep) if flag]
                retained_entities = [value for value, flag in zip(retained_entities, keep) if flag]
                retained_scenarios = [value for value, flag in zip(retained_scenarios, keep) if flag]
                predictions = {name: value[keep] for name, value in predictions.items()}
                selected_keys = [value for value, flag in zip(selected_keys, keep) if flag]
            for pair, origin in zip(selected_keys, actual[:, 0]):
                model_paths.append(np.vstack([origin] + [mapping[pair] for mapping in maps]))
            predictions[model] = np.asarray(model_paths, dtype=float)
    final_errors = {
        model: np.linalg.norm(values[:, -1] - actual[:, -1], axis=1)
        for model, values in predictions.items()
    }
    payload = {
        "times": times,
        "actual": actual,
        "predictions": predictions,
        "final_errors": final_errors,
        "starts": np.asarray(retained_starts, dtype=int),
        "entities": np.asarray(retained_entities, dtype=int),
        "scenarios": np.asarray(retained_scenarios, dtype=object),
    }
    cache[key] = payload
    return payload


def _player_start_rows(
    game_id: str,
    horizon: float,
    samples: dict[tuple[str, float], Any],
    set_piece: np.ndarray,
    game: GameArrays,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return Phase-2-eligible defensive starts and deterministic scenarios."""
    source = samples[(game_id, min(horizon, 1.0))]
    scenarios = source.states.astype(object).copy()
    for index, frame in enumerate(source.frame_indices):
        if set_piece[int(frame)]:
            scenarios[index] = "set_piece"
    return source.frame_indices, source.player_indices, scenarios


def _ball_start_rows(
    game: GameArrays,
    horizon: float,
    config: TrajectoryBaselineConfig,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return sampled ball starts and controlled/free-motion labels."""
    step = max(1, int(round(config.sample_step_seconds * game.fps)))
    history = max(2, int(round(config.history_seconds * game.fps)))
    future = int(round(horizon * game.fps))
    starts = np.arange(history, max(history, len(game.frame) - future), step, dtype=int)
    labels: list[str] = []
    for frame in starts:
        ball = game.ball[frame]
        players = game.xy[frame]
        valid = np.all(np.isfinite(players), axis=1) & np.all(np.isfinite(ball))
        nearest = float(np.min(np.linalg.norm(players[valid] - ball, axis=1))) if np.any(valid) else np.inf
        labels.append(
            "ball_controlled_or_touch" if nearest <= 2.5 else "ball_free_motion"
        )
    return starts, np.full(starts.shape, -1, dtype=int), np.asarray(labels, dtype=object)


def _target_indices(
    game: GameArrays,
    start: int,
    checkpoints: np.ndarray,
    config: TrajectoryBaselineConfig,
) -> np.ndarray | None:
    """Resolve future observations by native timestamps with a frame tolerance."""
    indices: list[int] = []
    for horizon in checkpoints:
        target_time = float(game.timestamp[start] + horizon)
        right = int(np.searchsorted(game.timestamp, target_time, side="left"))
        candidates = [value for value in (right - 1, right) if start < value < len(game.timestamp)]
        if not candidates:
            return None
        chosen = min(candidates, key=lambda value: abs(float(game.timestamp[value] - target_time)))
        tolerance = config.timestamp_tolerance_frames / game.fps
        if abs(float(game.timestamp[chosen] - target_time)) > tolerance:
            return None
        if game.period[chosen] != game.period[start]:
            return None
        indices.append(chosen)
    return np.asarray(indices, dtype=int)


def _set_piece_mask(game: GameArrays, events: Any) -> np.ndarray:
    """Mark frames covered by provider-native set-piece events."""
    mask = np.zeros(len(game.frame), dtype=bool)
    lookup = {(int(period), int(frame)): index for index, (period, frame) in enumerate(zip(game.period, game.frame))}
    for _, row in events.iterrows():
        event_type = str(row.get("Type") or "").upper()
        subtype = str(row.get("Subtype") or "").upper()
        if "SET PIECE" not in event_type and not any(
            token in subtype for token in ("CORNER", "FREE KICK", "KICK OFF", "PENALTY")
        ):
            continue
        try:
            period = int(row["Period"])
            start = lookup.get((period, int(row["Start Frame"])))
            end_value = row.get("End Frame")
            end_frame = int(row["Start Frame"] if end_value is None or np.isnan(end_value) else end_value)
            end = lookup.get((period, end_frame), start)
        except (TypeError, ValueError):
            continue
        if start is not None:
            mask[start : (end if end is not None else start) + 1] = True
    return mask


def _scenario_metrics(
    bundle: dict[str, Any],
    model: str,
    threshold: float,
    fold: str,
    train_games: Iterable[str],
    test_game: str,
    entity_type: str,
    horizon: float,
) -> list[dict[str, Any]]:
    """Compute scene-specific metrics without deleting failed scenes."""
    rows: list[dict[str, Any]] = []
    for scenario in sorted(set(bundle["scenarios"].tolist())):
        mask = bundle["scenarios"] == scenario
        if not np.any(mask):
            continue
        rows.append({
            "fold": fold,
            "train_games": "+".join(train_games),
            "test_game": test_game,
            "entity_type": entity_type,
            "model": model,
            "horizon_seconds": horizon,
            "scope": "scenario",
            "scope_value": scenario,
            **trajectory_metrics(
                bundle["actual"][mask],
                bundle["predictions"][model][mask],
                bundle["times"],
                miss_threshold=threshold,
            ),
            "empirical_80_radius": None,
            "empirical_80_coverage": None,
            "empirical_80_status": None,
        })
    return rows


def _coverage_status(
    nominal: float,
    coverage: float | None,
    config: TrajectoryBaselineConfig,
) -> str:
    """Apply the preregistered 75%-85% gate to the nominal 80% range."""
    if coverage is None:
        return "insufficient_data"
    if abs(nominal - 0.8) > 1e-9:
        return "descriptive_empirical_range"
    if config.coverage_lower_bound <= coverage <= config.coverage_upper_bound:
        return "passed_empirical_80_range"
    return "calibration_failed"


def _fold_name(train_games: Iterable[str], test_game: str) -> str:
    """Return one stable complete-match split label."""
    return f"train_{'+'.join(train_games)}__test_{test_game}"


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write deterministic UTF-8 CSV output with a union of row fields."""
    if not rows:
        raise ValueError(f"No rows available for {path.name}")
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _build_summary(
    overall: list[dict[str, Any]],
    coverage: list[dict[str, Any]],
    scenarios: list[dict[str, Any]],
    config: TrajectoryBaselineConfig,
) -> dict[str, Any]:
    """Build a compact evidence summary for the report and API."""
    one_second = [
        row for row in overall
        if row["entity_type"] == "player" and row["horizon_seconds"] == 1.0
    ]
    mean_rmse = {
        model: float(np.mean([row["rmse"] for row in one_second if row["model"] == model]))
        for model in PLAYER_MODELS
        if any(row["model"] == model for row in one_second)
    }
    cv = mean_rmse.get("constant_velocity")
    ca = mean_rmse.get("constant_acceleration")
    matched_cv = mean_rmse.get("phase2_matched_cv")
    phase2 = mean_rmse.get("phase2")
    passed_80 = [
        row for row in coverage
        if row["nominal_coverage"] == 0.8
        and row["calibration_status"] == "passed_empirical_80_range"
    ]
    total_80 = [row for row in coverage if row["nominal_coverage"] == 0.8]
    scenario_cv = [
        row for row in scenarios
        if row["model"] == "constant_velocity" and row["horizon_seconds"] == 1.0
    ]
    easiest = sorted(scenario_cv, key=lambda row: row["rmse"] or np.inf)[:3]
    hardest = sorted(scenario_cv, key=lambda row: row["rmse"] or -np.inf, reverse=True)[:3]
    return {
        "protocol": "three_fold_leave_one_complete_match_out",
        "game_ids": list(GAME_IDS),
        "config": config.to_dict(),
        "player_one_second_mean_rmse": mean_rmse,
        "ca_beats_cv": bool(ca is not None and cv is not None and ca < cv),
        "phase2_improvement_vs_matched_cv": (
            None if matched_cv in (None, 0) or phase2 is None else (matched_cv - phase2) / matched_cv
        ),
        "causal_comparison_warning": (
            "Legacy Phase 2 uses centered velocity smoothing; causal CV/CA are "
            "reported separately and are not treated as a like-for-like causal gate."
        ),
        "empirical_80_ranges_passed": len(passed_80),
        "empirical_80_ranges_total": len(total_80),
        "all_empirical_80_ranges_passed": len(passed_80) == len(total_80),
        "cv_low_error_scenarios": [
            {"scenario": row["scope_value"], "entity_type": row["entity_type"], "rmse": row["rmse"]}
            for row in easiest
        ],
        "cv_high_error_scenarios": [
            {"scenario": row["scope_value"], "entity_type": row["entity_type"], "rmse": row["rmse"]}
            for row in hardest
        ],
        "default_baseline": "constant_acceleration" if ca is not None and cv is not None and ca < cv else "constant_velocity",
        "evidence_boundary": "three anonymous Metrica sample matches only",
    }


if __name__ == "__main__":
    run_evaluation()
