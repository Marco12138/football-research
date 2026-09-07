#!/usr/bin/env python3
"""Execute the frozen strong-kinematic-null protocol on open tracking data."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.causal_context import (  # noqa: E402
    CausalContextCalibration,
    calibrate_causal_context,
)
from football_analytics.causal_validation import (  # noqa: E402
    paired_block_bootstrap_rmse,
    time_block_ids,
)
from football_analytics.config import (  # noqa: E402
    StrongKinematicNullConfig,
    metrica_epts_position_group,
)
from football_analytics.defensive_forces import (  # noqa: E402
    GameArrays,
    derive_causal_velocities,
    load_game_arrays,
)
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    SCALE_CANDIDATES,
    PossessionResult,
    build_phase2_samples,
    infer_possession_event_first,
    load_metrica_events,
)
from football_analytics.defensive_forces_skillcorner import (  # noqa: E402
    load_skillcorner_phase2_game,
)
from football_analytics.providers import build_default_registry  # noqa: E402
from football_analytics.strong_kinematic_null import (  # noqa: E402
    StrongKinematicSamples,
    collinearity_diagnostics,
    concatenate_strong_samples,
    derive_causal_accelerations,
    evaluate_strong_model_suite,
    fit_strong_model_suite,
    model_coefficient_rows,
    predict_strong_model_suite,
    prepare_strong_samples,
    radial_profile_rows,
    relabel_prediction_horizon,
    shifted_correction_permutation,
    thin_by_anchor_frame,
)


METRICA_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")
SKILLCORNER_IDS = (
    "1886347", "1899585", "1925299", "1953632", "1996435",
    "2006229", "2011166", "2013725", "2015213", "2017461",
)
OUTPUT = ROOT / "outputs" / "strong_kinematic_null"


@dataclass
class LoadedMatch:
    """One source-isolated match plus causal preprocessing evidence."""

    source: str
    match_id: str
    game: GameArrays
    possession: PossessionResult
    context: CausalContextCalibration
    velocity: np.ndarray
    acceleration: np.ndarray
    audit: dict[str, Any]


class SampleCache:
    """Lazily build same-row Phase-2 samples for scale/horizon combinations."""

    def __init__(self, matches: Mapping[str, LoadedMatch], config: StrongKinematicNullConfig):
        self.matches = matches
        self.config = config
        self._cache: dict[tuple[str, float, int, float], StrongKinematicSamples] = {}

    def get(
        self,
        match_id: str,
        horizon: float,
        scale_index: int,
        step_seconds: float | None = None,
    ) -> StrongKinematicSamples:
        """Return a cached strictly causal sample set."""
        step_seconds = float(step_seconds or self.config.sample_step_seconds)
        key = (match_id, float(horizon), int(scale_index), step_seconds)
        if key in self._cache:
            return self._cache[key]
        loaded = self.matches[match_id]
        if abs(step_seconds - self.config.sample_step_seconds) < 1e-9:
            longest = max(self.config.horizons_seconds)
            base_key = (match_id, float(longest), int(scale_index), step_seconds)
            if base_key not in self._cache:
                self._cache[base_key] = self._build(
                    loaded, longest, scale_index, step_seconds
                )
            if abs(horizon - longest) < 1e-9:
                return self._cache[base_key]
            strong = relabel_prediction_horizon(
                self._cache[base_key],
                game_positions=loaded.game.xy,
                game_periods=loaded.game.period,
                fps=loaded.game.fps,
                horizon_seconds=horizon,
            )
            self._cache[key] = strong
            return strong
        strong = self._build(loaded, horizon, scale_index, step_seconds)
        self._cache[key] = strong
        return strong

    def _build(
        self,
        loaded: LoadedMatch,
        horizon: float,
        scale_index: int,
        step_seconds: float,
    ) -> StrongKinematicSamples:
        """Build anchor features once for one scale and sampling cadence."""
        phase2 = build_phase2_samples(
            loaded.game,
            loaded.context.groups,
            loaded.possession,
            horizon_frames=max(1, int(round(horizon * loaded.game.fps))),
            step=max(1, int(round(step_seconds * loaded.game.fps))),
            scales=SCALE_CANDIDATES[scale_index],
            velocity_mode="causal_history",
            velocity_history_seconds=self.config.velocity_history_seconds,
            velocity_max_speed=self.config.maximum_player_speed,
            velocity_override=loaded.velocity,
            goal_sides=loaded.context.goal_sides,
            eligible_frame_mask=loaded.context.eligible_frame_mask,
        )
        return prepare_strong_samples(phase2, loaded.acceleration)


def run_evaluation(
    sources: Iterable[str] = ("Metrica", "SkillCorner"),
    *,
    permutation_replicates: int | None = None,
) -> dict[str, Any]:
    """Run source-separated outer-fold evaluation and persist all evidence."""
    config = StrongKinematicNullConfig()
    config.validate()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    requested = tuple(sources)
    all_model_rows: list[dict[str, Any]] = []
    all_parameter_rows: list[dict[str, Any]] = []
    all_residual_rows: list[dict[str, Any]] = []
    all_collinearity_rows: list[dict[str, Any]] = []
    all_radial_rows: list[dict[str, Any]] = []
    all_thinning_rows: list[dict[str, Any]] = []
    all_permutation_rows: list[dict[str, Any]] = []
    all_bootstrap_rows: list[dict[str, Any]] = []
    all_tuning_rows: list[dict[str, Any]] = []
    source_summaries: dict[str, Any] = {}

    for source in requested:
        print(f"loading {source} matches", flush=True)
        matches = _load_source(source, config)
        cache = SampleCache(matches, config)
        match_ids = tuple(matches)
        source_primary: list[dict[str, Any]] = []
        source_thinning: list[dict[str, Any]] = []
        source_permutations: list[dict[str, Any]] = []
        source_bootstrap: list[dict[str, Any]] = []
        for test_id in match_ids:
            train_ids = tuple(value for value in match_ids if value != test_id)
            scale_index, tuning_rows = _select_scale_nested(
                source, train_ids, cache, config
            )
            fold = f"{'+'.join(train_ids)}->{test_id}"
            for row in tuning_rows:
                row.update({"outer_fold": fold, "outer_test_match": test_id})
            all_tuning_rows.extend(tuning_rows)
            selected_scales = dict(SCALE_CANDIDATES[scale_index])
            all_parameter_rows.append(
                {
                    "source": source,
                    "fold": fold,
                    "test_match": test_id,
                    "parameter_type": "selected_distance_scales",
                    "scale_index": scale_index,
                    "value": json.dumps(selected_scales, sort_keys=True),
                    "selection_matches": "+".join(train_ids),
                    "outer_test_seen": False,
                }
            )
            print(f"{source} outer test={test_id}, scale={scale_index}", flush=True)
            primary_artifacts: tuple[StrongKinematicSamples, dict[str, Any]] | None = None
            for horizon in config.horizons_seconds:
                train = concatenate_strong_samples(
                    [cache.get(game_id, horizon, scale_index) for game_id in train_ids]
                )
                test = cache.get(test_id, horizon, scale_index)
                suite = fit_strong_model_suite(train, alpha=config.ridge_alpha)
                rows = evaluate_strong_model_suite(test, suite)
                for row in rows:
                    enriched = {
                        "source": source,
                        "fold": fold,
                        "train_matches": "+".join(train_ids),
                        "test_match": test_id,
                        "scale_index": scale_index,
                        "role_source": matches[test_id].context.provenance["role_source"],
                        **row,
                    }
                    all_model_rows.append(enriched)
                    all_residual_rows.append(
                        {
                            key: enriched[key]
                            for key in (
                                "source", "fold", "test_match", "horizon_seconds",
                                "model", "sample_count", "tangential_rmse", "normal_rmse",
                            )
                        }
                    )
                    if (
                        abs(horizon - config.primary_horizon_seconds) < 1e-9
                        and row["model"] in {"general_kinematic", "phase2_interaction"}
                    ):
                        source_primary.append(enriched)
                all_parameter_rows.extend(model_coefficient_rows(fold, source, suite))
                if abs(horizon - config.primary_horizon_seconds) < 1e-9:
                    primary_artifacts = (test, suite)
                    for diagnostic in collinearity_diagnostics(train):
                        all_collinearity_rows.append(
                            {"source": source, "fold": fold, "test_match": test_id, **diagnostic}
                        )
                    for radial in radial_profile_rows(test, suite, config.radial_bins_metres):
                        all_radial_rows.append(
                            {"source": source, "fold": fold, "test_match": test_id, **radial}
                        )
            if primary_artifacts is None:
                raise RuntimeError("Primary horizon was not evaluated")
            test, suite = primary_artifacts
            predictions = predict_strong_model_suite(test, suite)
            baseline_errors = np.linalg.norm(
                predictions["general_kinematic"] - test.phase2.true_positions,
                axis=1,
            )
            phase2_errors = np.linalg.norm(
                predictions["phase2_interaction"] - test.phase2.true_positions,
                axis=1,
            )
            bootstrap = paired_block_bootstrap_rmse(
                baseline_errors,
                phase2_errors,
                time_block_ids(
                    matches[test_id].game.timestamp,
                    test.phase2.frame_indices,
                    10.0,
                    periods=matches[test_id].game.period,
                ),
                replicates=config.bootstrap_replicates,
                seed=config.random_seed + match_ids.index(test_id),
            )
            bootstrap_row = {
                "source": source,
                "fold": fold,
                "test_match": test_id,
                "horizon_seconds": config.primary_horizon_seconds,
                "block_seconds": 10.0,
                **bootstrap,
            }
            all_bootstrap_rows.append(bootstrap_row)
            source_bootstrap.append(bootstrap_row)
            permutation = shifted_correction_permutation(
                test,
                predictions["general_kinematic"],
                predictions["phase2_interaction"],
                periods_by_frame=matches[test_id].game.period,
                timestamps_by_frame=matches[test_id].game.timestamp,
                replicates=permutation_replicates or config.permutation_replicates,
                minimum_shift_seconds=config.permutation_minimum_shift_seconds,
                seed=config.random_seed + match_ids.index(test_id),
            )
            permutation_row = {
                "source": source,
                "fold": fold,
                "test_match": test_id,
                **permutation,
            }
            all_permutation_rows.append(permutation_row)
            source_permutations.append(permutation_row)
            for stride in config.thinning_strides:
                train_thin = concatenate_strong_samples(
                    [
                        thin_by_anchor_frame(
                            cache.get(game_id, config.primary_horizon_seconds, scale_index),
                            stride,
                        )
                        for game_id in train_ids
                    ]
                )
                test_thin = thin_by_anchor_frame(test, stride)
                thin_suite = fit_strong_model_suite(train_thin, alpha=config.ridge_alpha)
                thin_rows = {
                    row["model"]: row
                    for row in evaluate_strong_model_suite(test_thin, thin_suite)
                }
                base = thin_rows["general_kinematic"]["position_rmse"]
                full = thin_rows["phase2_interaction"]["position_rmse"]
                effect = (base - full) / base if base else 0.0
                thinning_row = {
                    "source": source,
                    "fold": fold,
                    "test_match": test_id,
                    "stride": stride,
                    "sample_count": test_thin.size,
                    "general_kinematic_rmse": base,
                    "phase2_interaction_rmse": full,
                    "relative_improvement": effect,
                }
                all_thinning_rows.append(thinning_row)
                source_thinning.append(thinning_row)
        source_summaries[source] = _source_summary(
            source,
            source_primary,
            source_thinning,
            source_permutations,
            source_bootstrap,
            config,
        )

    _write_csv(OUTPUT / "model_comparison.csv", all_model_rows)
    _write_csv(OUTPUT / "fold_parameters.csv", all_parameter_rows)
    _write_csv(OUTPUT / "horizon_scaling.csv", all_model_rows)
    _write_csv(OUTPUT / "residual_components.csv", all_residual_rows)
    _write_csv(OUTPUT / "collinearity.csv", all_collinearity_rows)
    _write_csv(OUTPUT / "permutation.csv", all_permutation_rows)
    _write_csv(OUTPUT / "robustness_bootstrap.csv", all_bootstrap_rows)
    _write_csv(OUTPUT / "thinning.csv", all_thinning_rows)
    _write_csv(OUTPUT / "radial_profile.csv", all_radial_rows)
    _write_csv(OUTPUT / "scale_tuning.csv", all_tuning_rows)
    summary = _build_summary(source_summaries, requested, config)
    (OUTPUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def _load_source(
    source: str,
    config: StrongKinematicNullConfig,
) -> dict[str, LoadedMatch]:
    """Load one provider layer without pooling it with another source."""
    output: dict[str, LoadedMatch] = {}
    if source == "Metrica":
        provider = build_default_registry().get("metrica")
        for match_id in METRICA_IDS:
            root = ROOT / "data" / "downloads" / "metrica" / match_id
            game = load_game_arrays(root)
            events = load_metrica_events(root)
            possession = infer_possession_event_first(game, events)
            roster = provider.load_roster(root)
            provider_groups = {
                player_id: group
                for player_id, values in roster.items()
                if (group := metrica_epts_position_group(values.get("position_name")))
            }
            context = calibrate_causal_context(
                game,
                provider_groups=provider_groups,
                role_calibration_seconds=config.role_calibration_seconds,
                direction_calibration_seconds=config.direction_calibration_seconds,
            )
            output[match_id] = _finish_loaded(
                source, match_id, game, possession, context, config,
                {"event_rows": len(events), "provider_role_rows": len(provider_groups)},
            )
    elif source == "SkillCorner":
        for match_id in SKILLCORNER_IDS:
            root = ROOT / "data" / "downloads" / "skillcorner" / match_id
            game, events, groups, possession, audit = load_skillcorner_phase2_game(root)
            context = calibrate_causal_context(
                game,
                provider_groups=groups,
                role_calibration_seconds=config.role_calibration_seconds,
                direction_calibration_seconds=config.direction_calibration_seconds,
            )
            output[match_id] = _finish_loaded(
                source, match_id, game, possession, context, config,
                {**audit, "event_rows": len(events)},
            )
    else:
        raise ValueError(f"Unsupported source: {source}")
    return output


def _finish_loaded(
    source: str,
    match_id: str,
    game: GameArrays,
    possession: PossessionResult,
    context: CausalContextCalibration,
    config: StrongKinematicNullConfig,
    audit: Mapping[str, Any],
) -> LoadedMatch:
    """Derive causal motion history and record its provenance."""
    velocity = derive_causal_velocities(
        game.xy,
        game.timestamp,
        game.period,
        history_seconds=config.velocity_history_seconds,
        max_speed=config.maximum_player_speed,
    )
    acceleration = derive_causal_accelerations(
        velocity,
        game.timestamp,
        game.period,
        history_seconds=config.acceleration_history_seconds,
        max_acceleration=config.maximum_player_acceleration,
    )
    return LoadedMatch(
        source, match_id, game, possession, context, velocity, acceleration,
        {**dict(audit), "causal_context": context.provenance},
    )


def _select_scale_nested(
    source: str,
    outer_train_ids: tuple[str, ...],
    cache: SampleCache,
    config: StrongKinematicNullConfig,
) -> tuple[int, list[dict[str, Any]]]:
    """Select distance scale by inner complete-match validation only."""
    diagnostics: list[dict[str, Any]] = []
    for scale_index in range(len(SCALE_CANDIDATES)):
        fold_rmse: list[float] = []
        for inner_test in outer_train_ids:
            inner_train_ids = tuple(
                value for value in outer_train_ids if value != inner_test
            )
            if not inner_train_ids:
                continue
            train = concatenate_strong_samples(
                [
                    cache.get(
                        game_id, 0.4, scale_index, config.tuning_step_seconds
                    )
                    for game_id in inner_train_ids
                ]
            )
            test = cache.get(
                inner_test, 0.4, scale_index, config.tuning_step_seconds
            )
            suite = fit_strong_model_suite(train, alpha=config.ridge_alpha)
            result = next(
                row for row in evaluate_strong_model_suite(test, suite)
                if row["model"] == "phase2_interaction"
            )
            fold_rmse.append(float(result["position_rmse"]))
            diagnostics.append(
                {
                    "source": source,
                    "scale_index": scale_index,
                    "inner_train_matches": "+".join(inner_train_ids),
                    "inner_test_match": inner_test,
                    "position_rmse": result["position_rmse"],
                    "sample_count": result["sample_count"],
                    "outer_test_seen": False,
                }
            )
        if not fold_rmse:
            raise ValueError("Nested scale selection needs at least two training matches")
        diagnostics.append(
            {
                "source": source,
                "scale_index": scale_index,
                "inner_train_matches": "+".join(outer_train_ids),
                "inner_test_match": "mean",
                "position_rmse": float(np.mean(fold_rmse)),
                "sample_count": None,
                "outer_test_seen": False,
            }
        )
    means = {
        int(row["scale_index"]): float(row["position_rmse"])
        for row in diagnostics if row["inner_test_match"] == "mean"
    }
    winner = min(means, key=lambda index: (means[index], index))
    return winner, diagnostics


def _source_summary(
    source: str,
    primary_rows: list[dict[str, Any]],
    thinning_rows: list[dict[str, Any]],
    permutation_rows: list[dict[str, Any]],
    bootstrap_rows: list[dict[str, Any]],
    config: StrongKinematicNullConfig,
) -> dict[str, Any]:
    """Apply predeclared gates to one provider layer."""
    by_match: dict[str, dict[str, float]] = {}
    for row in primary_rows:
        by_match.setdefault(str(row["test_match"]), {})[str(row["model"])] = float(
            row["position_rmse"]
        )
    effects: dict[str, float] = {}
    folds: dict[str, Any] = {}
    for match_id, values in by_match.items():
        base = values.get("general_kinematic")
        full = values.get("phase2_interaction")
        if base is None or full is None:
            continue
        effect = (base - full) / base if base else 0.0
        effects[match_id] = effect
        folds[match_id] = {
            "general_kinematic_rmse": base,
            "phase2_interaction_rmse": full,
            "relative_improvement": effect,
        }
        interval = next(
            (row for row in bootstrap_rows if str(row["test_match"]) == match_id),
            None,
        )
        if interval is not None:
            folds[match_id]["within_match_block_rmse_difference_ci"] = [
                interval["rmse_difference_ci_low"],
                interval["rmse_difference_ci_high"],
            ]
            folds[match_id]["within_match_block_positive_probability"] = interval[
                "bootstrap_probability_improvement"
            ]
    effect_values = np.asarray(list(effects.values()), dtype=float)
    mean_effect = float(np.mean(effect_values)) if effect_values.size else None
    positive_folds = int(np.sum(effect_values > 0))
    bootstrap = _match_bootstrap(effect_values, config) if source == "SkillCorner" else None
    thinning_by_stride: dict[int, float] = {}
    for stride in config.thinning_strides:
        values = [
            float(row["relative_improvement"])
            for row in thinning_rows if int(row["stride"]) == stride
        ]
        thinning_by_stride[stride] = float(np.mean(values)) if values else float("nan")
    full_rate = thinning_by_stride.get(1, float("nan"))
    stride_five = thinning_by_stride.get(5, float("nan"))
    stride_ten = thinning_by_stride.get(10, float("nan"))
    retention = stride_five / full_rate if full_rate > 0 else None
    direction_required = 3 if source == "Metrica" else config.minimum_skillcorner_positive_folds
    practical = bool(mean_effect is not None and mean_effect >= config.minimum_practical_improvement)
    direction = positive_folds >= direction_required
    match_uncertainty = (
        True if source == "Metrica" else bool(bootstrap and bootstrap["ci_low"] > 0)
    )
    thinning_pass = bool(
        stride_five > 0
        and stride_ten > 0
        and retention is not None
        and retention >= config.minimum_stride_five_retention
    )
    permutation_exploratory = bool(
        permutation_rows
        and all(row["observed_exceeds_null_p95"] for row in permutation_rows)
    )
    return {
        "source": source,
        "match_count": len(effects),
        "folds": folds,
        "mean_relative_improvement": mean_effect,
        "positive_folds": positive_folds,
        "required_positive_folds": direction_required,
        "match_bootstrap": bootstrap,
        "thinning_mean_effect_by_stride": thinning_by_stride,
        "stride_five_retention": retention,
        "gates": {
            "practical_effect": practical,
            "fold_direction": direction,
            "match_uncertainty": match_uncertainty,
            "anchor_thinning": thinning_pass,
            "exploratory_fitted_correction_permutation": permutation_exploratory,
            "strict_raw_environment_permutation": False,
        },
    }


def _match_bootstrap(
    effects: np.ndarray,
    config: StrongKinematicNullConfig,
) -> dict[str, float]:
    """Bootstrap held-out match effects, keeping match as the sampling unit."""
    rng = np.random.default_rng(config.random_seed)
    values = np.asarray(effects, dtype=float)
    draws = rng.choice(values, size=(config.bootstrap_replicates, len(values)), replace=True)
    means = np.mean(draws, axis=1)
    return {
        "mean": float(np.mean(values)),
        "ci_low": float(np.quantile(means, 0.025)),
        "ci_high": float(np.quantile(means, 0.975)),
        "replicates": config.bootstrap_replicates,
    }


def _build_summary(
    source_summaries: Mapping[str, Any],
    requested: tuple[str, ...],
    config: StrongKinematicNullConfig,
) -> dict[str, Any]:
    """Build an evidence-bounded release decision across source layers."""
    sources_complete = all(source in source_summaries for source in requested)
    non_permutation_gates = all(
        all(
            value
            for key, value in summary["gates"].items()
            if key not in {
                "exploratory_fitted_correction_permutation",
                "strict_raw_environment_permutation",
            }
        )
        for summary in source_summaries.values()
    )
    strict_permutation = all(
        summary["gates"]["strict_raw_environment_permutation"]
        for summary in source_summaries.values()
    ) if source_summaries else False
    return {
        "protocol": "phase2-strong-kinematic-null-v1",
        "preregistration": "docs/preregistration/phase2-strong-kinematic-null-v1.md",
        "config": config.to_dict(),
        "sources": dict(source_summaries),
        "sources_complete": sources_complete,
        "non_permutation_gates_passed": non_permutation_gates,
        "strict_primary_gate_passed": bool(
            sources_complete and non_permutation_gates and strict_permutation
        ),
        "release_status": (
            "strict_gate_pending_raw_environment_permutation"
            if not strict_permutation
            else "passed" if non_permutation_gates else "failed"
        ),
        "limitations": [
            "Metrica provides only three anonymous sample matches; no population confidence interval is claimed.",
            "SkillCorner uses broadcast-reconstructed tracking and remains a separate source layer.",
            "The completed permutation is a fitted-correction alignment diagnostic, not the frozen raw-environment permutation; the strict release gate therefore remains pending.",
            "Interaction terms are behavioural proxies and do not identify player intention or a physical force.",
        ],
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write heterogeneous dictionaries with deterministic unioned columns."""
    path.parent.mkdir(parents=True, exist_ok=True)
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    """Parse reproducible source and diagnostic options."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source", choices=("all", "metrica", "skillcorner"), default="all"
    )
    parser.add_argument(
        "--permutation-replicates", type=int, default=None,
        help="Testing override; publication run uses the frozen default of 1000.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    selected_sources = {
        "all": ("Metrica", "SkillCorner"),
        "metrica": ("Metrica",),
        "skillcorner": ("SkillCorner",),
    }[arguments.source]
    run_evaluation(
        selected_sources, permutation_replicates=arguments.permutation_replicates
    )
