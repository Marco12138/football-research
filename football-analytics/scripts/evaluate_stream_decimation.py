#!/usr/bin/env python3
"""Test whether full-stream frame thinning erodes the interaction increment."""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
sys.path.insert(0, str(ROOT / "scripts"))

from football_analytics.causal_context import CausalContextCalibration  # noqa: E402
from football_analytics.config import StrongKinematicNullConfig  # noqa: E402
from football_analytics.defensive_forces import derive_causal_velocities  # noqa: E402
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    SCALE_CANDIDATES,
    PossessionResult,
    build_phase2_samples,
)
from football_analytics.strong_kinematic_null import (  # noqa: E402
    concatenate_strong_samples,
    derive_causal_accelerations,
    evaluate_strong_model_suite,
    fit_strong_model_suite,
    prepare_strong_samples,
)
from evaluate_strong_kinematic_null import (  # noqa: E402
    _load_source,
)


OUTPUT = ROOT / "outputs" / "strong_kinematic_null"
SOURCES = ("Metrica", "SkillCorner")
STRIDES = (5, 10)


def run_evaluation() -> dict[str, Any]:
    """Recompute causal motion and Phase 2 after decimating the raw frame stream."""
    config = StrongKinematicNullConfig()
    config.validate()
    selected_scale = _selected_scales()
    rows = _full_rate_rows()
    for source in SOURCES:
        matches = _load_source(source, config)
        match_ids = tuple(matches)
        for stride in STRIDES:
            decimated = {
                match_id: _decimate_match(loaded, stride, config)
                for match_id, loaded in matches.items()
            }
            samples = {
                match_id: _samples(
                    decimated[match_id],
                    int(selected_scale[(source, match_id)]),
                    config,
                )
                for match_id in match_ids
            }
            for test_id in match_ids:
                train_ids = tuple(value for value in match_ids if value != test_id)
                suite = fit_strong_model_suite(
                    concatenate_strong_samples([samples[value] for value in train_ids]),
                    alpha=config.ridge_alpha,
                )
                metrics = {
                    row["model"]: row
                    for row in evaluate_strong_model_suite(samples[test_id], suite)
                }
                base = metrics["general_kinematic"]["position_rmse"]
                full = metrics["phase2_interaction"]["position_rmse"]
                rows.append(
                    {
                        "source": source,
                        "test_match": test_id,
                        "stream_stride": stride,
                        "effective_fps": decimated[test_id].game.fps,
                        "sample_count": samples[test_id].size,
                        "general_kinematic_rmse": base,
                        "phase2_interaction_rmse": full,
                        "relative_improvement": (base - full) / base if base else None,
                        "scale_index": selected_scale[(source, test_id)],
                        "scale_selection": "full_rate_outer_training_only_frozen_for_sensitivity",
                        "velocity_history_seconds": max(
                            config.velocity_history_seconds,
                            1.0 / decimated[test_id].game.fps,
                        ),
                        "acceleration_history_seconds": max(
                            config.acceleration_history_seconds,
                            1.0 / decimated[test_id].game.fps,
                        ),
                    }
                )
            print(f"decimated {source} stride={stride}", flush=True)
    _write_csv(OUTPUT / "stream_decimation.csv", rows)
    summary: dict[str, Any] = {"sources": {}, "interpretation": {}}
    for source in SOURCES:
        source_rows = [row for row in rows if row["source"] == source]
        means = {
            str(stride): float(np.mean([
                row["relative_improvement"] for row in source_rows
                if int(row["stream_stride"]) == stride
            ]))
            for stride in (1,) + STRIDES
        }
        full = means["1"]
        summary["sources"][source] = {
            "mean_effect_by_stream_stride": means,
            "stride_5_retention": means["5"] / full if full > 0 else None,
            "stride_10_retention": means["10"] / full if full > 0 else None,
        }
    summary["interpretation"] = {
        "test_type": "exploratory_full_stream_decimation",
        "warning": (
            "Decimation changes available motion history as well as supplier smoothing; "
            "attenuation is diagnostic, not causal proof of a smoothing artefact."
        ),
    }
    (OUTPUT / "stream_decimation.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def _decimate_match(loaded: Any, stride: int, config: StrongKinematicNullConfig) -> Any:
    """Subsample one native stream while preserving actual timestamps."""
    keep = np.arange(0, len(loaded.game.frame), stride, dtype=int)
    game = replace(
        loaded.game,
        frame=loaded.game.frame[keep],
        period=loaded.game.period[keep],
        timestamp=loaded.game.timestamp[keep],
        xy=loaded.game.xy[keep],
        ball=loaded.game.ball[keep],
        fps=loaded.game.fps / stride,
        observed_mask=(
            loaded.game.observed_mask[keep]
            if loaded.game.observed_mask is not None else None
        ),
    )
    possession = PossessionResult(
        loaded.possession.team[keep], loaded.possession.source[keep],
        {**loaded.possession.audit, "stream_stride": stride},
    )
    context = CausalContextCalibration(
        loaded.context.groups,
        loaded.context.goal_sides,
        loaded.context.eligible_frame_mask[keep],
        {**loaded.context.provenance, "stream_stride": stride},
    )
    velocity_history = max(config.velocity_history_seconds, 1.0 / game.fps)
    acceleration_history = max(
        config.acceleration_history_seconds, 1.0 / game.fps
    )
    velocity = derive_causal_velocities(
        game.xy, game.timestamp, game.period,
        history_seconds=velocity_history,
        max_speed=config.maximum_player_speed,
        min_samples=2,
    )
    acceleration = derive_causal_accelerations(
        velocity, game.timestamp, game.period,
        history_seconds=acceleration_history,
        max_acceleration=config.maximum_player_acceleration,
        min_samples=2,
    )
    return replace(
        loaded, game=game, possession=possession, context=context,
        velocity=velocity, acceleration=acceleration,
    )


def _samples(loaded: Any, scale_index: int, config: StrongKinematicNullConfig) -> Any:
    """Build one-second rows on the decimated native stream."""
    phase2 = build_phase2_samples(
        loaded.game, loaded.context.groups, loaded.possession,
        horizon_frames=max(1, int(round(loaded.game.fps))),
        step=max(1, int(round(config.sample_step_seconds * loaded.game.fps))),
        scales=SCALE_CANDIDATES[scale_index],
        velocity_override=loaded.velocity,
        goal_sides=loaded.context.goal_sides,
        eligible_frame_mask=loaded.context.eligible_frame_mask,
    )
    return prepare_strong_samples(phase2, loaded.acceleration)


def _selected_scales() -> dict[tuple[str, str], int]:
    """Read only full-rate, outer-training-selected scales from primary output."""
    rows = list(csv.DictReader((OUTPUT / "fold_parameters.csv").open(encoding="utf-8-sig")))
    return {
        (row["source"], row["test_match"]): int(row["scale_index"])
        for row in rows if row.get("parameter_type") == "selected_distance_scales"
    }


def _full_rate_rows() -> list[dict[str, Any]]:
    """Seed the sensitivity table with the already evaluated native stream."""
    rows = list(csv.DictReader((OUTPUT / "model_comparison.csv").open(encoding="utf-8-sig")))
    primary = [
        row for row in rows
        if abs(float(row["horizon_seconds"]) - 1.0) < 1e-9
        and row["model"] in {"general_kinematic", "phase2_interaction"}
    ]
    paired: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for row in primary:
        paired.setdefault((row["source"], row["test_match"]), {})[row["model"]] = row
    output: list[dict[str, Any]] = []
    scales = _selected_scales()
    for key, values in paired.items():
        base = float(values["general_kinematic"]["position_rmse"])
        full = float(values["phase2_interaction"]["position_rmse"])
        output.append({
            "source": key[0], "test_match": key[1], "stream_stride": 1,
            "effective_fps": 25.0 if key[0] == "Metrica" else 10.0,
            "sample_count": int(values["phase2_interaction"]["sample_count"]),
            "general_kinematic_rmse": base, "phase2_interaction_rmse": full,
            "relative_improvement": (base - full) / base if base else None,
            "scale_index": scales[key],
            "scale_selection": "outer_training_only",
            "velocity_history_seconds": 0.2,
            "acceleration_history_seconds": 1.0,
        })
    return output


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
