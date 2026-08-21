"""Re-evaluate Phase 2 with strictly causal velocity inputs."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.causal_validation import (  # noqa: E402
    match_sample_keys,
    paired_block_bootstrap_rmse,
    shift_possession_labels,
    summarize_alignment_strata,
    time_block_ids,
)
from football_analytics.config import (  # noqa: E402
    CausalValidationConfig,
    TrajectoryBaselineConfig,
)
from football_analytics.defensive_forces import (  # noqa: E402
    derive_causal_velocities,
    infer_position_groups,
    load_game_arrays,
)
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    build_phase2_samples,
    concatenate_samples,
    evaluate_model_suite,
    fit_ablation_suite,
    fit_model_suite,
    infer_possession_event_first,
    load_metrica_events,
    predict_model_positions,
)


DATA = ROOT / "data" / "downloads" / "metrica"
OUTPUT = ROOT / "outputs" / "defensive_forces_causal"
GAME_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")
FOLDS = (
    (("sample-game-1", "sample-game-2"), "sample-game-3"),
    (("sample-game-1", "sample-game-3"), "sample-game-2"),
    (("sample-game-2", "sample-game-3"), "sample-game-1"),
)
HORIZONS = (0.2, 0.4, 1.0)
ABLATIONS = (
    ("full_phase2", (), False),
    ("without_ball_carrier", ("ball_carrier",), False),
    ("without_threat_opponents", ("threat_opponents",), False),
    ("without_teammate_repulsion", ("teammate_repulsion",), False),
    ("without_goal_and_formation", ("goal_side", "formation_recovery"), False),
    ("without_state_gating", (), True),
)


def run_evaluation() -> dict[str, Any]:
    """Run complete-match leave-one-out causal Phase-2 evaluation."""
    config = TrajectoryBaselineConfig()
    config.validate()
    validation = CausalValidationConfig()
    validation.validate()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "models").mkdir(parents=True, exist_ok=True)
    samples: dict[tuple[str, float], Any] = {}
    games: dict[str, Any] = {}
    groups_by_game: dict[str, dict[str, str]] = {}
    possessions: dict[str, Any] = {}
    velocities: dict[str, Any] = {}
    sample_counts: dict[str, dict[str, int]] = {}
    for game_id in GAME_IDS:
        root = DATA / game_id
        game = load_game_arrays(root)
        events = load_metrica_events(root)
        groups = infer_position_groups(game)
        possession = infer_possession_event_first(game, events)
        velocity = derive_causal_velocities(
            game.xy,
            game.timestamp,
            game.period,
            history_seconds=config.cv_history_seconds,
            max_speed=config.player_max_speed,
        )
        games[game_id] = game
        groups_by_game[game_id] = groups
        possessions[game_id] = possession
        velocities[game_id] = velocity
        sample_counts[game_id] = {}
        for horizon in HORIZONS:
            sample = build_phase2_samples(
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
            samples[(game_id, horizon)] = sample
            sample_counts[game_id][f"{horizon:.1f}"] = sample.size
        print(
            f"loaded {game_id}: causal samples {sample_counts[game_id]}",
            flush=True,
        )

    rows: list[dict[str, Any]] = []
    robustness_rows: list[dict[str, Any]] = []
    alignment_rows: list[dict[str, Any]] = []
    degradation_rows: list[dict[str, Any]] = []
    coefficient_rows: list[dict[str, Any]] = []
    ablation_rows: list[dict[str, Any]] = []
    for train_games, test_game in FOLDS:
        fold = f"{'+'.join(train_games)}->{test_game}"
        for horizon in HORIZONS:
            train = concatenate_samples([
                samples[(game_id, horizon)] for game_id in train_games
            ])
            suite = fit_model_suite(train)
            suite["metadata"].update({
                "protocol": "leave_one_complete_match_out",
                "test_game": test_game,
                "velocity_history_seconds": config.cv_history_seconds,
                "future_frames_used_for_velocity": 0,
            })
            (OUTPUT / "models" / f"{test_game}-{horizon:.1f}.json").write_text(
                json.dumps(suite, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            evaluated = evaluate_model_suite(samples[(test_game, horizon)], suite)
            for row in evaluated:
                rows.append({
                    "fold": fold,
                    "train_games": "+".join(train_games),
                    "test_game": test_game,
                    "velocity_source": "causal_history",
                    "velocity_history_seconds": config.cv_history_seconds,
                    **row,
                })
            if abs(horizon - 1.0) < 1e-9:
                test = samples[(test_game, horizon)]
                baseline_prediction = predict_model_positions(
                    test, suite, "constant_velocity"
                )
                phase2_prediction = predict_model_positions(test, suite, "phase2")
                baseline_errors = np.linalg.norm(
                    baseline_prediction - test.true_positions, axis=1
                )
                phase2_errors = np.linalg.norm(
                    phase2_prediction - test.true_positions, axis=1
                )
                bootstrap = paired_block_bootstrap_rmse(
                    baseline_errors,
                    phase2_errors,
                    time_block_ids(
                        games[test_game].timestamp,
                        test.frame_indices,
                        validation.bootstrap_block_seconds,
                        periods=games[test_game].period,
                    ),
                    replicates=validation.bootstrap_replicates,
                    seed=validation.bootstrap_seed + GAME_IDS.index(test_game),
                )
                robustness_rows.append({
                    "fold": fold,
                    "test_game": test_game,
                    "horizon_seconds": horizon,
                    "block_seconds": validation.bootstrap_block_seconds,
                    **bootstrap,
                })
                coefficient_rows.extend(
                    _coefficient_rows(fold, test_game, suite["phase2"])
                )
                for label, removed, disable_state in ABLATIONS:
                    ablation_suite = fit_ablation_suite(
                        train,
                        removed,
                        disable_state_gating=disable_state,
                    )
                    result = next(
                        row for row in evaluate_model_suite(test, ablation_suite)
                        if row["model"] == "phase2" and row["scope"] == "overall"
                    )
                    ablation_rows.append({
                        "fold": fold,
                        "test_game": test_game,
                        "ablation": label,
                        "removed_terms": "+".join(removed),
                        "state_gating": not disable_state,
                        **result,
                    })
                alignment_path = (
                    ROOT / "outputs" / "event_tracking_alignment" / f"{test_game}.json"
                )
                if alignment_path.exists():
                    alignment = json.loads(alignment_path.read_text(encoding="utf-8"))
                    strata = summarize_alignment_strata(
                        games[test_game].frame[test.frame_indices],
                        baseline_errors,
                        phase2_errors,
                        alignment.get("rows") or [],
                        maximum_gap_frames=int(round(
                            validation.alignment_event_window_seconds
                            * games[test_game].fps
                        )),
                    )
                    alignment_rows.extend({
                        "fold": fold,
                        "test_game": test_game,
                        "maximum_gap_seconds": validation.alignment_event_window_seconds,
                        **item,
                    } for item in strata)
                for shift_seconds in validation.possession_shift_seconds:
                    shifted_possession = shift_possession_labels(
                        possessions[test_game],
                        int(round(shift_seconds * games[test_game].fps)),
                    )
                    shifted = build_phase2_samples(
                        games[test_game],
                        groups_by_game[test_game],
                        shifted_possession,
                        horizon_frames=int(round(horizon * games[test_game].fps)),
                        step=max(1, int(round(
                            config.sample_step_seconds * games[test_game].fps
                        ))),
                        velocity_mode="causal_history",
                        velocity_history_seconds=config.cv_history_seconds,
                        velocity_max_speed=config.player_max_speed,
                        velocity_override=velocities[test_game],
                    )
                    clean_rows, shifted_rows = match_sample_keys(test, shifted)
                    if not clean_rows.size:
                        continue
                    shifted_cv = predict_model_positions(
                        shifted, suite, "constant_velocity"
                    )[shifted_rows]
                    shifted_phase2 = predict_model_positions(
                        shifted, suite, "phase2"
                    )[shifted_rows]
                    truth = test.true_positions[clean_rows]
                    cv_rmse = float(np.sqrt(np.mean(np.sum(
                        (shifted_cv - truth) ** 2, axis=1
                    ))))
                    phase_rmse = float(np.sqrt(np.mean(np.sum(
                        (shifted_phase2 - truth) ** 2, axis=1
                    ))))
                    degradation_rows.append({
                        "fold": fold,
                        "test_game": test_game,
                        "possession_alignment_shift_seconds": shift_seconds,
                        "shared_sample_count": int(clean_rows.size),
                        "constant_velocity_rmse": cv_rmse,
                        "phase2_causal_rmse": phase_rmse,
                        "relative_improvement": (
                            (cv_rmse - phase_rmse) / cv_rmse if cv_rmse > 0 else None
                        ),
                    })
    _write_csv(OUTPUT / "cross_validation.csv", rows)
    _write_csv(OUTPUT / "robustness_bootstrap.csv", robustness_rows)
    _write_csv(OUTPUT / "alignment_strata.csv", alignment_rows)
    _write_csv(OUTPUT / "alignment_degradation.csv", degradation_rows)
    _write_csv(OUTPUT / "coefficients.csv", coefficient_rows)
    _write_csv(OUTPUT / "ablation.csv", ablation_rows)
    summary = _summary(
        rows,
        sample_counts,
        config,
        validation,
        robustness_rows,
        alignment_rows,
        degradation_rows,
    )
    (OUTPUT / "phase2_causal.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def _summary(
    rows: list[dict[str, Any]],
    sample_counts: dict[str, dict[str, int]],
    config: TrajectoryBaselineConfig,
    validation: CausalValidationConfig,
    robustness: list[dict[str, Any]],
    alignment: list[dict[str, Any]],
    degradation: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the causal acceptance gate without removing failed folds."""
    primary = [
        row for row in rows
        if row["scope"] == "overall"
        and abs(float(row["horizon_seconds"]) - 1.0) < 1e-9
        and row["model"] in {"constant_velocity", "phase1", "phase2"}
    ]
    by_model: dict[str, list[float]] = {}
    by_fold: dict[str, dict[str, float]] = {}
    for row in primary:
        by_model.setdefault(str(row["model"]), []).append(
            float(row["position_rmse"])
        )
        by_fold.setdefault(str(row["test_game"]), {})[str(row["model"])] = float(
            row["position_rmse"]
        )
    means = {
        model: sum(values) / len(values) for model, values in by_model.items()
    }
    folds = {
        game_id: {
            **metrics,
            "absolute_rmse_improvement": (
                metrics.get("constant_velocity", 0.0)
                - metrics.get("phase2", 0.0)
            ),
            "relative_rmse_improvement": (
                (metrics.get("constant_velocity", 0.0) - metrics.get("phase2", 0.0))
                / metrics.get("constant_velocity", 1.0)
            ),
            "phase2_beats_cv": (
                metrics.get("phase2", float("inf"))
                < metrics.get("constant_velocity", float("-inf"))
            ),
        }
        for game_id, metrics in by_fold.items()
    }
    cv = means.get("constant_velocity")
    phase2 = means.get("phase2")
    all_folds_pass = bool(folds) and all(
        item["phase2_beats_cv"] for item in folds.values()
    )
    mean_pass = cv is not None and phase2 is not None and phase2 < cv
    gate_passed = bool(all_folds_pass and mean_pass)
    all_ci_positive = bool(robustness) and all(
        float(row["rmse_difference_ci_low"]) > 0 for row in robustness
    )
    practical_pass = bool(
        cv not in (None, 0)
        and phase2 is not None
        and (cv - phase2) / cv >= validation.minimum_practical_improvement
    )
    return {
        "schema_version": 2,
        "source": "Metrica Sports Sample Games 1-3",
        "source_pooled": False,
        "protocol": "three_fold_leave_one_complete_match_out",
        "coordinate_space": "105x68_metres",
        "velocity_source": "strictly_causal_trailing_ols",
        "velocity_history_seconds": config.cv_history_seconds,
        "future_frames_used_for_velocity": 0,
        "horizons_seconds": list(HORIZONS),
        "sample_counts": sample_counts,
        "player_one_second_mean_rmse": means,
        "folds": folds,
        "phase2_improvement_vs_causal_cv": (
            None if cv in (None, 0) or phase2 is None else (cv - phase2) / cv
        ),
        "robustness": {
            "method": "paired_non_overlapping_time_block_bootstrap",
            "block_seconds": validation.bootstrap_block_seconds,
            "replicates": validation.bootstrap_replicates,
            "folds": robustness,
            "all_fold_intervals_exclude_zero": all_ci_positive,
            "minimum_practical_improvement": validation.minimum_practical_improvement,
            "mean_effect_meets_minimum": practical_pass,
            "three_match_sign_test_not_used_as_significance_proof": True,
        },
        "alignment_sensitivity": {
            "correlation_across_three_games_calculated": False,
            "reason": "Three match-level points cannot support a meaningful correlation estimate.",
            "event_type_strata": alignment,
            "controlled_possession_shift": degradation,
        },
        "gate": {
            "rule": "Phase 2 must beat causal CV in every held-out match and in the three-fold mean at 1.0 seconds.",
            "all_held_out_matches_passed": all_folds_pass,
            "mean_passed": mean_pass,
            "passed": gate_passed,
            "default_model": "phase2_causal" if gate_passed else "constant_velocity",
        },
        "strict_robustness_gate": {
            "rule": (
                "All held-out point effects must be positive, mean improvement must "
                "reach the predeclared practical threshold, and each paired block "
                "bootstrap interval must exclude zero."
            ),
            "all_fold_point_effects_positive": all_folds_pass,
            "mean_effect_meets_minimum": practical_pass,
            "all_fold_intervals_exclude_zero": all_ci_positive,
            "passed": bool(all_folds_pass and practical_pass and all_ci_positive),
        },
        "limitations": [
            "Only three anonymous Metrica sample matches are evaluated.",
            "The causal velocity uses a fixed 0.2-second trailing history.",
            "A passed sample gate supports continued research, not player ranking or causal tactical claims.",
        ],
}


def _coefficient_rows(
    fold: str,
    test_game: str,
    model: dict[str, Any],
) -> list[dict[str, Any]]:
    """Flatten causal Phase-2 coefficients for cross-source comparison."""
    force_names = model.get("feature_names") or []
    rows: list[dict[str, Any]] = []
    for group, values in sorted((model.get("group_coefficients") or {}).items()):
        for term, value in zip(force_names, values):
            rows.append({
                "source_layer": "metrica_causal",
                "fold": fold,
                "test_game": test_game,
                "position_group": group,
                "force_term": term,
                "coefficient": float(value),
                "sign": int(np.sign(value)),
            })
    return rows


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write stable UTF-8 CSV output with all observed columns."""
    if not rows:
        raise ValueError("Cannot write an empty evaluation table")
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run_evaluation()
