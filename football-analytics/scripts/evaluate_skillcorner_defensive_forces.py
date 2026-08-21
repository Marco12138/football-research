#!/usr/bin/env python3
"""Independently reproduce Defensive Interaction Phase 2 on SkillCorner.

The protocol keeps SkillCorner rows, tuning, coefficients and conclusions in
their own source layer.  Metrica artifacts are read only after fitting, for a
transparent sign and ablation-order comparison.
"""

from __future__ import annotations

import csv
import gc
import json
import sys
import time
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.config import (  # noqa: E402
    CausalValidationConfig,
    TrajectoryBaselineConfig,
)
from football_analytics.defensive_forces import derive_causal_velocities  # noqa: E402
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    PHASE2_FORCE_NAMES,
    SCALE_CANDIDATES,
    build_phase2_samples,
    concatenate_samples,
    evaluate_model_suite,
    fit_ablation_suite,
    fit_model_suite,
    select_distance_scales,
    subset_samples,
)
from football_analytics.defensive_forces_skillcorner import (  # noqa: E402
    SKILLCORNER_FPS,
    load_skillcorner_phase2_game,
)


MATCH_IDS = (
    1886347,
    1899585,
    1925299,
    1953632,
    1996435,
    2006229,
    2011166,
    2013725,
    2015213,
    2017461,
)
PRIMARY_TEST_MATCH = 2017461
HORIZON_SECONDS = (0.2, 0.4, 1.0)
SAMPLE_STEP_SECONDS = 1.0
TUNING_STEP_SECONDS = 4.0
ABLATIONS = (
    ("full_phase2", (), False),
    ("without_ball_carrier", ("ball_carrier",), False),
    ("without_threat_opponents", ("threat_opponents",), False),
    ("without_teammate_repulsion", ("teammate_repulsion",), False),
    ("without_goal_and_formation", ("goal_side", "formation_recovery"), False),
    ("without_state_gating", (), True),
)
DATA = ROOT / "data" / "downloads" / "skillcorner"
OUTPUT_LEGACY = ROOT / "outputs" / "defensive_forces_skillcorner"
OUTPUT_CAUSAL = ROOT / "outputs" / "defensive_forces_skillcorner_causal"


def run_evaluation(
    match_ids: Iterable[int] = MATCH_IDS,
    *,
    causal: bool = True,
) -> dict[str, Any]:
    """Run source-isolated leave-one-match-out evaluation and persist evidence."""
    started = time.time()
    trajectory_config = TrajectoryBaselineConfig()
    validation_config = CausalValidationConfig()
    trajectory_config.validate()
    validation_config.validate()
    output = OUTPUT_CAUSAL if causal else OUTPUT_LEGACY
    ids = tuple(int(value) for value in match_ids)
    if len(ids) < 3:
        raise ValueError("At least three SkillCorner matches are required")
    output.mkdir(parents=True, exist_ok=True)
    games: dict[int, Any] = {}
    groups: dict[int, dict[str, str]] = {}
    possessions: dict[int, Any] = {}
    audits: dict[str, Any] = {}
    velocities: dict[int, np.ndarray] = {}
    for match_id in ids:
        game, _events, group_map, possession, audit = load_skillcorner_phase2_game(
            DATA / str(match_id)
        )
        games[match_id] = game
        groups[match_id] = group_map
        possessions[match_id] = possession
        if causal:
            velocities[match_id] = derive_causal_velocities(
                game.xy,
                game.timestamp,
                game.period,
                history_seconds=trajectory_config.cv_history_seconds,
                max_speed=trajectory_config.player_max_speed,
            )
        audits[str(match_id)] = audit
        print(
            f"loaded SkillCorner {match_id}: {len(game.frame)} frames, "
            f"detected={audit['provider_detected_ratio']:.1%}",
            flush=True,
        )

    training_ids = tuple(value for value in ids if value != PRIMARY_TEST_MATCH)
    if PRIMARY_TEST_MATCH not in ids:
        training_ids = ids[:-1]
    tuning_sets = []
    tuning_horizon = int(round(0.4 * SKILLCORNER_FPS))
    for candidate in SCALE_CANDIDATES:
        candidates = [
            build_phase2_samples(
                games[match_id],
                groups[match_id],
                possessions[match_id],
                horizon_frames=tuning_horizon,
                step=int(round(TUNING_STEP_SECONDS * games[match_id].fps)),
                scales=candidate,
                **_velocity_kwargs(
                    causal, velocities.get(match_id), trajectory_config
                ),
            )
            for match_id in training_ids
        ]
        tuning_sets.append((candidate, concatenate_samples(candidates)))
    selected_scales, tuning_diagnostics = select_distance_scales(tuning_sets)
    del tuning_sets
    gc.collect()

    all_cv_rows: list[dict[str, Any]] = []
    coefficient_rows: list[dict[str, Any]] = []
    ablation_rows: list[dict[str, Any]] = []
    primary_metrics: list[dict[str, Any]] = []
    for horizon_seconds in HORIZON_SECONDS:
        horizon_samples: dict[int, Any] = {}
        for match_id in ids:
            horizon_frames = int(round(horizon_seconds * games[match_id].fps))
            horizon_samples[match_id] = build_phase2_samples(
                games[match_id],
                groups[match_id],
                possessions[match_id],
                horizon_frames=horizon_frames,
                step=int(round(SAMPLE_STEP_SECONDS * games[match_id].fps)),
                scales=selected_scales,
                **_velocity_kwargs(
                    causal, velocities.get(match_id), trajectory_config
                ),
            )
            print(
                f"samples {match_id} h={horizon_seconds:.1f}s: "
                f"{horizon_samples[match_id].size}",
                flush=True,
            )

        for test_id in ids:
            train_ids = tuple(value for value in ids if value != test_id)
            train = concatenate_samples([horizon_samples[value] for value in train_ids])
            test = horizon_samples[test_id]
            suite = fit_model_suite(train)
            fold = f"train_9_matches__test_{test_id}"
            rows = evaluate_model_suite(test, suite)
            for row in rows:
                row.update(
                    {
                        "fold": fold,
                        "train_matches": "+".join(map(str, train_ids)),
                        "test_match": test_id,
                        "quality_stratum": "all_provider_positions",
                    }
                )
            all_cv_rows.extend(rows)

            if test.target_observed.size and np.any(test.target_observed):
                observed_test = subset_samples(test, test.target_observed)
                observed_rows = evaluate_model_suite(observed_test, suite)
                for row in observed_rows:
                    row.update(
                        {
                            "fold": fold,
                            "train_matches": "+".join(map(str, train_ids)),
                            "test_match": test_id,
                            "quality_stratum": "target_detected_at_both_endpoints",
                        }
                    )
                all_cv_rows.extend(observed_rows)

            if abs(horizon_seconds - 1.0) < 1e-9:
                coefficient_rows.extend(
                    _coefficient_rows(fold, test_id, suite["phase2"])
                )
                if test_id == PRIMARY_TEST_MATCH:
                    primary_metrics = [
                        row
                        for row in rows
                        if row["scope"] == "overall"
                    ]
                for label, removed, disable_state in ABLATIONS:
                    ablation_suite = fit_ablation_suite(
                        train,
                        removed,
                        disable_state_gating=disable_state,
                    )
                    result = next(
                        row
                        for row in evaluate_model_suite(test, ablation_suite)
                        if row["model"] == "phase2" and row["scope"] == "overall"
                    )
                    ablation_rows.append(
                        {
                            "fold": fold,
                            "test_match": test_id,
                            "ablation": label,
                            "removed_terms": "+".join(removed),
                            "state_gating": not disable_state,
                            **result,
                        }
                    )
            del train, test, suite
        del horizon_samples
        gc.collect()

    _write_csv(output / "cross_validation.csv", all_cv_rows)
    _write_csv(output / "ablation.csv", ablation_rows)
    _write_csv(output / "coefficients.csv", coefficient_rows)
    comparison = _cross_source_comparison(
        coefficient_rows, ablation_rows, causal=causal
    )
    _write_csv(output / "cross_source_signs.csv", comparison["coefficient_sign_rows"])
    _write_csv(output / "cross_source_ablation_ranking.csv", comparison["ablation_rows"])

    all_one_second = [
        row
        for row in all_cv_rows
        if row["quality_stratum"] == "all_provider_positions"
        and row["scope"] == "overall"
        and abs(float(row["horizon_seconds"]) - 1.0) < 1e-9
    ]
    observed_one_second = [
        row
        for row in all_cv_rows
        if row["quality_stratum"] == "target_detected_at_both_endpoints"
        and row["scope"] == "overall"
        and abs(float(row["horizon_seconds"]) - 1.0) < 1e-9
    ]
    means = _mean_rmse_by_model(all_one_second)
    observed_means = _mean_rmse_by_model(observed_one_second)
    primary = {row["model"]: row for row in primary_metrics}
    primary_pass = bool(
        primary
        and primary["phase2"]["position_rmse"]
        < primary["constant_velocity"]["position_rmse"]
    )
    cv_pass = means.get("phase2", np.inf) < means.get("constant_velocity", -np.inf)
    fold_effects = _fold_effects(all_one_second)
    positive_fold_rate = float(np.mean([
        row["relative_improvement"] > 0 for row in fold_effects
    ])) if fold_effects else 0.0
    mean_improvement = (
        (means["constant_velocity"] - means["phase2"])
        / means["constant_velocity"]
        if means.get("constant_velocity", 0) > 0 and "phase2" in means
        else None
    )
    practical_pass = bool(
        mean_improvement is not None
        and mean_improvement >= validation_config.minimum_practical_improvement
    )
    fold_rate_pass = bool(
        positive_fold_rate >= validation_config.cross_source_positive_fold_rate
    )
    report = {
        "schema_version": 2 if causal else 1,
        "source_layer": "skillcorner_only",
        "scope": f"{len(ids)} SkillCorner A-League open matches",
        "match_ids": list(ids),
        "data_split": {
            "primary": f"train all except {PRIMARY_TEST_MATCH}; test {PRIMARY_TEST_MATCH}",
            "cross_validation": "leave-one-match-out within SkillCorner only",
            "random_frame_split_used": False,
            "metrica_rows_used_for_training": False,
        },
        "time_protocol": {
            "fps": SKILLCORNER_FPS,
            "horizon_seconds": list(HORIZON_SECONDS),
            "sample_step_seconds": SAMPLE_STEP_SECONDS,
            "frames_are_not_assumed_to_be_25hz": True,
            "velocity_source": (
                "strictly_causal_trailing_ols" if causal else "legacy_centered"
            ),
            "velocity_history_seconds": (
                trajectory_config.cv_history_seconds if causal else None
            ),
            "future_frames_used_for_velocity": 0 if causal else None,
        },
        "games": audits,
        "selected_distance_scales_metres": selected_scales,
        "scale_tuning": {
            "source": "SkillCorner training matches only",
            "candidates": tuning_diagnostics,
        },
        "model": {
            "force_names": list(PHASE2_FORCE_NAMES),
            "same_six_term_structure_as_metrica": True,
            "coefficients_fitted_inside_source": True,
        },
        "primary_test_metrics": primary_metrics,
        "cross_validation_one_second_mean_rmse": means,
        "detected_target_one_second_mean_rmse": observed_means,
        "gate": {
            "rule": (
                "Phase 2 must beat constant velocity on the predeclared primary "
                "match and mean SkillCorner leave-one-match-out 1.0 s RMSE; "
                "causal replication additionally requires the preregistered "
                "minimum effect and positive-fold rate"
            ),
            "primary_test_pass": primary_pass,
            "cross_validation_pass": bool(cv_pass),
            "minimum_practical_improvement": validation_config.minimum_practical_improvement,
            "mean_relative_improvement": mean_improvement,
            "mean_effect_pass": practical_pass,
            "minimum_positive_fold_rate": validation_config.cross_source_positive_fold_rate,
            "positive_fold_rate": positive_fold_rate,
            "positive_fold_rate_pass": fold_rate_pass,
            "fold_effects": fold_effects,
            "gate_pass": bool(
                primary_pass and cv_pass
                and (not causal or (practical_pass and fold_rate_pass))
            ),
            "status": (
                "passed"
                if primary_pass and cv_pass
                and (not causal or (practical_pass and fold_rate_pass))
                else "failed"
            ),
        },
        "cross_source_replication": {
            key: value
            for key, value in comparison.items()
            if key not in {"coefficient_sign_rows", "ablation_rows"}
        },
        "limitations": [
            "SkillCorner is broadcast tracking and includes provider-extrapolated positions outside the detected camera view.",
            "Detected-target results verify endpoint visibility only; surrounding scene players may still include provider extrapolation.",
            "Position labels come from the SkillCorner roster taxonomy mapped to six broad project groups.",
            "Coefficient signs and ablation order are descriptive replication evidence, not causal proof of physical forces.",
            "Metrica and SkillCorner are never pooled for fitting or validation.",
        ],
        "runtime_seconds": round(time.time() - started, 2),
    }
    report_name = "phase2_skillcorner_causal" if causal else "phase2_skillcorner"
    (output / f"{report_name}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output / f"{report_name}.md").write_text(
        _markdown_report(report), encoding="utf-8"
    )
    return report


def _coefficient_rows(
    fold: str,
    test_match: int,
    model: dict[str, Any],
) -> list[dict[str, Any]]:
    """Flatten position-group coefficients with source provenance."""
    rows: list[dict[str, Any]] = []
    for group, values in sorted((model.get("group_coefficients") or {}).items()):
        for term, value in zip(PHASE2_FORCE_NAMES, values):
            rows.append(
                {
                    "source_layer": "skillcorner",
                    "fold": fold,
                    "test_match": test_match,
                    "position_group": group,
                    "force_term": term,
                    "coefficient": float(value),
                    "sign": int(np.sign(value)),
                }
            )
    return rows


def _mean_rmse_by_model(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Return unweighted match-level mean RMSE by model."""
    models = sorted({str(row["model"]) for row in rows})
    return {
        model: round(
            float(np.mean([row["position_rmse"] for row in rows if row["model"] == model])),
            6,
        )
        for model in models
    }


def _velocity_kwargs(
    causal: bool,
    velocity: np.ndarray | None,
    config: TrajectoryBaselineConfig,
) -> dict[str, Any]:
    """Return explicit causal velocity inputs without changing legacy mode."""
    if not causal:
        return {}
    if velocity is None:
        raise ValueError("Causal SkillCorner evaluation requires derived velocity")
    return {
        "velocity_mode": "causal_history",
        "velocity_history_seconds": config.cv_history_seconds,
        "velocity_max_speed": config.player_max_speed,
        "velocity_override": velocity,
    }


def _fold_effects(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return predeclared per-match causal effect sizes without pooling rows."""
    output: list[dict[str, Any]] = []
    for match_id in sorted({int(row["test_match"]) for row in rows}):
        selected = {
            str(row["model"]): float(row["position_rmse"])
            for row in rows if int(row["test_match"]) == match_id
        }
        cv = selected.get("constant_velocity")
        phase2 = selected.get("phase2")
        if cv is None or phase2 is None:
            continue
        output.append({
            "test_match": match_id,
            "constant_velocity_rmse": cv,
            "phase2_causal_rmse": phase2,
            "absolute_rmse_improvement": cv - phase2,
            "relative_improvement": (cv - phase2) / cv if cv > 0 else None,
        })
    return output


def _cross_source_comparison(
    skill_coefficients: list[dict[str, Any]],
    skill_ablation: list[dict[str, Any]],
    *,
    causal: bool,
) -> dict[str, Any]:
    """Compare signs and ablation order only after independent source fitting."""
    metrica_root = ROOT / "outputs" / (
        "defensive_forces_causal" if causal else "defensive_forces"
    )
    metrica_ablation_path = metrica_root / "ablation.csv"
    metrica_coefficients_path = metrica_root / "coefficients.csv"
    metrica_report_path = metrica_root / (
        "phase2_causal.json" if causal else "phase2.json"
    )
    if not metrica_report_path.exists() or not metrica_ablation_path.exists():
        return {
            "available": False,
            "reason": "Metrica Phase-2 artifacts are unavailable",
            "coefficient_sign_rows": [],
            "ablation_rows": [],
        }
    metrica = json.loads(metrica_report_path.read_text(encoding="utf-8"))
    skill_frame = pd.DataFrame(skill_coefficients)
    skill_median = (
        skill_frame.groupby(["position_group", "force_term"], as_index=False)["coefficient"]
        .median()
        if not skill_frame.empty
        else pd.DataFrame()
    )
    sign_rows: list[dict[str, Any]] = []
    if causal and metrica_coefficients_path.exists():
        metrica_frame = pd.read_csv(metrica_coefficients_path)
        metrica_median = metrica_frame.groupby(
            ["position_group", "force_term"], as_index=False
        )["coefficient"].median()
        metrica_pairs = [
            (str(row.position_group), str(row.force_term), float(row.coefficient))
            for row in metrica_median.itertuples()
        ]
    else:
        metrica_coefficients = (
            metrica.get("model", {})
            .get("primary_phase2_fit", {})
            .get("group_coefficients", {})
        )
        metrica_pairs = [
            (group, term, float(value))
            for group, values in sorted(metrica_coefficients.items())
            for term, value in zip(PHASE2_FORCE_NAMES, values)
        ]
    for group, term, metrica_value in metrica_pairs:
        selected = skill_median[
            (skill_median["position_group"] == group)
            & (skill_median["force_term"] == term)
        ]
        if selected.empty:
            continue
        skill_value = float(selected.iloc[0]["coefficient"])
        sign_rows.append(
            {
                "position_group": group,
                "force_term": term,
                "metrica_primary_coefficient": float(metrica_value),
                "skillcorner_cv_median_coefficient": skill_value,
                "sign_agreement": bool(np.sign(metrica_value) == np.sign(skill_value)),
            }
        )

    metrica_ablation = pd.read_csv(metrica_ablation_path)
    skill_ablation_frame = pd.DataFrame(skill_ablation)
    ranking_rows: list[dict[str, Any]] = []
    for source, frame in (
        ("metrica", metrica_ablation),
        ("skillcorner", skill_ablation_frame),
    ):
        means = frame.groupby("ablation")["position_rmse"].mean()
        full = float(means.get("full_phase2", np.nan))
        for ablation, rmse in means.items():
            ranking_rows.append(
                {
                    "source_layer": source,
                    "ablation": ablation,
                    "mean_rmse": float(rmse),
                    "delta_vs_full": float(rmse - full),
                }
            )
    rank_frame = pd.DataFrame(ranking_rows)
    pivot = rank_frame.pivot(index="ablation", columns="source_layer", values="delta_vs_full").dropna()
    rank_correlation = (
        float(pivot["metrica"].rank().corr(pivot["skillcorner"].rank()))
        if len(pivot) >= 2
        else None
    )
    agreement_rate = (
        float(np.mean([row["sign_agreement"] for row in sign_rows]))
        if sign_rows
        else None
    )
    return {
        "available": True,
        "coefficient_pairs": len(sign_rows),
        "coefficient_sign_agreement_rate": agreement_rate,
        "ablation_rank_spearman": rank_correlation,
        "comparison_rule": (
            "source-specific causal fits; no pooled rows or coefficients"
            if causal else "source-specific fits; no pooled rows or coefficients"
        ),
        "coefficient_sign_rows": sign_rows,
        "ablation_rows": ranking_rows,
    }


def _markdown_report(report: dict[str, Any]) -> str:
    """Render a concise Chinese evidence report."""
    cv = report["cross_validation_one_second_mean_rmse"]
    detected = report["detected_target_one_second_mean_rmse"]
    cross = report["cross_source_replication"]
    return "\n".join(
        [
            "# SkillCorner 防守交互力 Phase 2 独立复现",
            "",
            "## 研究设计",
            "",
            f"本次使用 {len(report['match_ids'])} 场 SkillCorner A-League 开源比赛。六力项结构与 Metrica 相同，但所有尺度选择、系数拟合与留一验证均在 SkillCorner 来源层独立完成，不合并任何 Metrica 样本。",
            "",
            "## 一秒位置预测",
            "",
            f"- 常速度基线平均 RMSE：{cv.get('constant_velocity', float('nan')):.4f} 米",
            f"- Phase 2 平均 RMSE：{cv.get('phase2', float('nan')):.4f} 米",
            f"- 仅目标后卫两端均被镜头检测时，Phase 2 RMSE：{detected.get('phase2', float('nan')):.4f} 米",
            f"- 证据闸门：**{report['gate']['status']}**",
            "",
            "## 跨来源一致性",
            "",
            f"- 可比较系数对：{cross.get('coefficient_pairs', 0)}",
            f"- 系数符号一致率：{_percent(cross.get('coefficient_sign_agreement_rate'))}",
            f"- 消融排序 Spearman：{_number(cross.get('ablation_rank_spearman'))}",
            "",
            "这些结果只说明结构是否在另一来源中复现，不证明六个分量是真实物理力或因果机制。",
            "",
            "## 数据边界",
            "",
            *[f"- {item}" for item in report["limitations"]],
            "",
        ]
    )


def _percent(value: Any) -> str:
    return "不可用" if value is None else f"{float(value):.1%}"


def _number(value: Any) -> str:
    return "不可用" if value is None else f"{float(value):.3f}"


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write heterogeneous dictionaries as one stable UTF-8 CSV."""
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    payload = run_evaluation(causal=True)
    print(json.dumps(payload["gate"], ensure_ascii=False, indent=2))
