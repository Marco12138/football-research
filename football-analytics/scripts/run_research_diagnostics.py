"""Execute an additive diagnostic run without touching frozen research outputs."""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import traceback
import uuid

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "analytics"), str(ROOT / "scripts")]

import evaluate_strong_kinematic_null as legacy
from football_analytics.defensive_forces import derive_causal_velocities
from football_analytics.defensive_forces_phase2 import DEFENSIVE_STATES, POSITION_GROUPS
from football_analytics.strong_kinematic_null import (
    concatenate_strong_samples, derive_causal_accelerations, subset_strong_samples,
)
from football_analytics.research_diagnostics import (
    SEED, REVIEW_CATEGORIES, choose_cases, content_hash, direction_metrics,
    fit_comparisons, orient, paired_block_interval, row_hash, metadata_goal_sides,
)
from football_analytics.reconstruction_diagnostics import (
    reconstruct, reconstruction_score, reference_derivatives, time_audit,
)

PROTOCOL = ROOT / "docs/preregistration/2026-09-14-research-diagnostics-v1.md"


def sha(path: Path) -> str:
    """Stream hashes of large inputs without duplicating their contents."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save_json(path: Path, value: object) -> None:
    """Serialize machine-readable evidence; reject hidden NaN values."""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def save_csv(path: Path, rows: list[dict]) -> None:
    """Save UTF-8 tables suitable for spreadsheet review."""
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")


def native_filter(loaded: legacy.LoadedMatch, samples: object) -> tuple[object, dict]:
    """Require the legacy frame offset to equal the actual native-time horizon."""
    p = samples.phase2
    end = p.frame_indices+p.horizon_frames
    duration = loaded.game.timestamp[end]-loaded.game.timestamp[p.frame_indices]
    valid = np.isfinite(duration) & (np.abs(duration-p.prediction_duration) < 1e-6)
    return subset_strong_samples(samples, valid), {"candidate_rows": samples.size,
        "native_time_excluded": int(np.sum(~valid)), "valid_rows": int(valid.sum())}


def case_candidates(loaded: legacy.LoadedMatch, samples: object) -> list[dict]:
    """Build fixed four-second windows without reading model errors."""
    game, p = loaded.game, samples.phase2
    frame = p.frame_indices
    df = pd.DataFrame({"row": np.arange(samples.size), "period": game.period[frame],
        "block": np.floor(game.timestamp[frame]/4).astype(int), "player": p.player_indices})
    out = []
    for (period, block, player), subset in df.groupby(["period", "block", "player"], sort=True):
        rows = subset.row.to_numpy()
        if len(rows) < 3:
            continue
        start, end = float(block*4), float(block*4+4)
        use = (game.period == period) & (game.timestamp >= start) & (game.timestamp <= end)
        times, points = game.timestamp[use], game.xy[use, player]
        if len(times) < 3 or np.any(np.diff(times) > 1.5/game.fps) or not np.all(np.isfinite(points)):
            continue
        key = [loaded.source, loaded.match_id, game.player_ids[player], int(period), start]
        out.append({"case_id": content_hash(key)[:20], "source": loaded.source,
            "match_id": loaded.match_id, "player_id": game.player_ids[player], "player_index": int(player),
            "period": int(period), "start_time": start, "end_time": end,
            "state": str(p.states[rows[0]]), "anchor_count": len(rows), "rows": rows.tolist()})
    return out


def build_masks(loaded: legacy.LoadedMatch, candidates: list[dict]) -> tuple[list[dict], list[dict]]:
    """Fix same-mask reconstruction tests in intact identified native segments."""
    game = loaded.game
    result, shortages = [], []
    for state in DEFENSIVE_STATES:
        pool = sorted([r for r in candidates if r["state"] == state], key=lambda r: content_hash([SEED, "mask", r["case_id"]]))
        for gap in (.2, .4, 1.):
            chosen = []
            for row in pool:
                player = row["player_index"]
                desired = row["start_time"]+1.5
                indexes = np.flatnonzero((game.period == row["period"]) & (game.timestamp >= desired-1.1)
                                         & (game.timestamp <= desired+gap+1.1))
                if not len(indexes):
                    continue
                times = game.timestamp[indexes]
                anchor = float(times[np.searchsorted(times, desired)])
                mask = (times >= anchor) & (times < anchor+gap-1e-8)
                if not mask.any() or np.any(np.diff(times) > 1.5/game.fps) or np.any(np.diff(times) <= 0):
                    continue
                if not np.all(np.isfinite(game.xy[indexes, player])):
                    continue
                if game.observed_mask is not None and not np.all(game.observed_mask[indexes, player]):
                    continue
                if any(r["period"] == row["period"] and abs(r["anchor_time"]-anchor) < 4 for r in chosen):
                    continue
                left, right = times[~mask & (times < anchor)], times[~mask & (times >= anchor)]
                if not len(left) or not len(right):
                    continue
                chosen.append({"mask_id": content_hash([row["case_id"], gap])[:20],
                    "source": loaded.source, "match_id": loaded.match_id, "state": state,
                    "player_index": player, "player_id": row["player_id"], "period": row["period"],
                    "gap_seconds": gap, "anchor_time": anchor,
                    "masked_span_seconds": float(np.ptp(times[mask])),
                    "bracketing_gap_seconds": float(right[0]-left[-1]),
                    "frame_indices": indexes.tolist(), "mask": mask.tolist()})
                if len(chosen) == 2:
                    break
            result.extend(chosen)
            if len(chosen) < 2:
                shortages.append({"source": loaded.source, "match_id": loaded.match_id,
                    "state": state, "gap_seconds": gap, "eligible": len(chosen), "requested": 2, "status": "insufficient"})
    return result, shortages


def evaluate_reconstruction(matches: dict, masks: list[dict], destination: Path) -> None:
    """Select tiny parameter sets using training-match masks only, then score holdouts."""
    evaluations = []
    specs = (("linear", 0.), ("cubic", 0.), ("smoothing", .01), ("smoothing", 1.),
             ("causal_local", .4), ("causal_local", 1.))
    for mask_row in masks:
        loaded = matches[(mask_row["source"], mask_row["match_id"])]
        indices, player, mask = np.array(mask_row["frame_indices"]), mask_row["player_index"], np.array(mask_row["mask"])
        times, points = loaded.game.timestamp[indices], loaded.game.xy[indices, player]
        velocity, acceleration = reference_derivatives(times, points, times[mask])
        for method, parameter in specs:
            fit = reconstruct(times, points, mask, method, lam=parameter if method == "smoothing" else .01,
                              window=parameter if method == "causal_local" else .4)
            score = reconstruction_score(fit, points[mask], velocity, acceleration)
            evaluations.append({k: v for k, v in mask_row.items() if k not in ("frame_indices", "mask")} |
                               {"method": method, "parameter": parameter, **score})
    selection, heldout = [], []
    for source, match_id in matches:
        train_ids = sorted(m for s, m in matches if s == source and m != match_id)
        for method in ("linear", "cubic", "smoothing", "causal_local"):
            options = [p for m, p in specs if m == method]
            scores = {}
            for parameter in options:
                training = [r for r in evaluations if r["source"] == source and r["match_id"] in train_ids
                            and r["method"] == method and r["parameter"] == parameter]
                loss = float(np.mean([r.get("position_mse", 10000.) for r in training])) if training else None
                scores[parameter] = loss
                selection.append({"source": source, "held_out": match_id, "train_matches": "+".join(train_ids),
                    "method": method, "parameter": parameter, "training_mask_count": len(training),
                    "training_failed": sum(r["failed"] for r in training), "training_loss_with_failure_penalty": loss})
            available = [p for p in options if scores[p] is not None]
            if not available:
                heldout.append({"source": source, "match_id": match_id, "method": method,
                                "status": "insufficient_training_masks", "failed": 1})
                continue
            winner = min(available, key=lambda p: (scores[p], p))
            heldout.extend(r | {"split": "held_out", "train_matches": "+".join(train_ids)} for r in evaluations
                           if r["source"] == source and r["match_id"] == match_id and r["method"] == method and r["parameter"] == winner)
    save_csv(destination/"reconstruction_metrics.csv", heldout)
    save_csv(destination/"reconstruction_training_selection.csv", selection)
    save_csv(destination/"reconstruction_all_candidates.csv", evaluations)


def synthetic_diagnostics(destination: Path) -> None:
    """Evaluate known analytical trajectories independently of real-data claims."""
    rows = []
    rng = np.random.default_rng(SEED)
    for fps in (10, 25):
        times = np.arange(0, 4+1/fps/2, 1/fps)
        for shape in ("linear", "acceleration", "sine"):
            if shape == "linear":
                truth = np.column_stack((2*times, -times)); v = np.tile([2., -1.], (len(times), 1)); a = v*0
            elif shape == "acceleration":
                truth = np.column_stack((times**2, -.5*times**2)); v = np.column_stack((2*times, -times)); a = np.tile([2., -1.], (len(times), 1))
            else:
                truth = np.column_stack((np.sin(times), np.cos(times))); v = np.column_stack((np.cos(times), -np.sin(times))); a = -truth
            mask = (times >= 2) & (times < 2.4)
            for noise in (0., .05):
                observed = truth+rng.normal(0, noise, truth.shape)
                for method in ("linear", "cubic", "smoothing", "causal_local"):
                    fit = reconstruct(times+100000, observed, mask, method)
                    rows.append({"experiment": "synthetic_only", "fps": fps, "shape": shape, "noise_sd_m": noise,
                                 "method": method, **reconstruction_score(fit, truth[mask], v[mask], a[mask])})
    save_csv(destination/"synthetic_derivatives.csv", rows)


def run(destination: Path, sources: list[str]) -> None:
    """Freeze inputs and sampling before obtaining new predictions or diagnostics."""
    destination.mkdir(parents=True, exist_ok=False)
    (destination/"figures").mkdir(); (destination/"cases").mkdir()
    analysis_id = str(uuid.uuid4())
    code_paths = [PROTOCOL, ROOT/"docs/preregistration/2026-09-14-research-diagnostics-v1a.md", Path(__file__), ROOT/"scripts/evaluate_strong_kinematic_null.py"]
    code_paths += sorted((ROOT/"analytics/football_analytics").glob("*.py"))
    frozen = {str(p.relative_to(ROOT)): sha(p) for p in code_paths}
    manifest = {"run_id": destination.name, "analysis_id": analysis_id, "revision": 1,
                "created_at": datetime.now(timezone.utc).isoformat(), "nature": "exploratory_diagnostic",
                "phase": "preparing", "protocol": str(PROTOCOL.relative_to(ROOT)), "seed": SEED,
                "hashes": frozen, "sources_requested": sources, "horizon_seconds": 1.,
                "primary_comparison": "A: K_g vs K_g+I_g", "sensitivity_comparison": "C_exploratory: K_gs vs K_gs+I_gs",
                "default_model_changed": False, "gate_changed": False,
                "protocol_conflict": "2026-09-12 aligned protocol remains pending; frozen commit certificate not supplied",
                "human_reviews": "pending", "files": []}
    save_json(destination/"manifest.json", manifest)
    try:
        config = legacy.StrongKinematicNullConfig()
        parameter_path = ROOT/"outputs/strong_kinematic_null/fold_parameters.csv"
        parameters = pd.read_csv(parameter_path).query("parameter_type == 'selected_distance_scales'")
        manifest["training_scale_archive_hash"] = sha(parameter_path)
        matches, original, altered, candidates, masks, audits, shortages = {}, {}, {}, [], [], [], []
        scale_by_source = {}
        for source in sources:
            print(f"PREPARE {source}: native tracking and causal features", flush=True)
            loaded_source = legacy._load_source(source, config)
            rows = parameters[parameters.source == source]
            for _, row in rows.iterrows():
                if str(row.outer_test_seen).lower() != "false" or set(str(row.selection_matches).split("+")) != set(loaded_source)-{row.test_match}:
                    raise ValueError("Unverifiable training-only scale archive")
            # Existing archived folds choose the same scale; refuse an unplanned shortcut otherwise.
            scales = set(rows.scale_index.astype(int))
            if len(rows) != len(loaded_source) or len(scales) != 1:
                raise ValueError("Multiple archived scales require fold-specific feature caches; diagnostic stopped")
            scale_by_source[source] = next(iter(scales))
            local_config = config
            cache = legacy.SampleCache(loaded_source, local_config)
            for match_id, loaded in loaded_source.items():
                key = (source, match_id); matches[key] = loaded
                input_root = ROOT/"data/downloads"/source.lower()/match_id
                declared_goals = metadata_goal_sides(input_root/"Sample_Game_3_metadata.xml", loaded.game.period)
                if any(loaded.context.goal_sides.get(key) != goal for key, goal in declared_goals.items()):
                    raise ValueError("Provider goal metadata conflicts with frozen model calibration; manual protocol resolution required")
                loaded.audit["diagnostic_goal_sides"] = declared_goals or loaded.context.goal_sides
                loaded.audit["diagnostic_direction_source"] = "provider_epts_metadata" if declared_goals else loaded.context.provenance["direction_source"]
                manifest.setdefault("input_hashes", {}).update({str(p.relative_to(ROOT)): sha(p) for p in sorted(input_root.rglob("*")) if p.is_file()})
                base, timing = native_filter(loaded, cache.get(match_id, 1., scale_by_source[source]))
                velocity = derive_causal_velocities(loaded.game.xy, loaded.game.timestamp, loaded.game.period, history_seconds=.4, max_speed=12.)
                acceleration = derive_causal_accelerations(velocity, loaded.game.timestamp, loaded.game.period, history_seconds=1., max_acceleration=8.)
                alternative = replace(loaded, velocity=velocity, acceleration=acceleration)
                alt_cache = legacy.SampleCache({match_id: alternative}, local_config)
                alt, _ = native_filter(loaded, alt_cache.get(match_id, 1., scale_by_source[source]))
                base_keys = set(zip(base.phase2.frame_indices, base.phase2.player_indices))
                alt_keys = set(zip(alt.phase2.frame_indices, alt.phase2.player_indices))
                shared = base_keys & alt_keys
                base = subset_strong_samples(base, np.array([k in shared for k in zip(base.phase2.frame_indices, base.phase2.player_indices)]))
                alt = subset_strong_samples(alt, np.array([k in shared for k in zip(alt.phase2.frame_indices, alt.phase2.player_indices)]))
                assert row_hash(base.phase2.frame_indices, base.phase2.player_indices) == row_hash(alt.phase2.frame_indices, alt.phase2.player_indices)
                original[key], altered[key] = base, alt
                match_cases = case_candidates(loaded, base); candidates.extend(match_cases)
                match_masks, insufficient = build_masks(loaded, match_cases); masks.extend(match_masks); shortages.extend(insufficient)
                game = loaded.game
                finite = np.all(np.isfinite(game.xy), axis=2)
                audits.append({"source": source, "match_id": match_id, **time_audit(game.timestamp, game.period), **timing,
                    "common_rows": base.size, "position_coverage": float(finite.mean()),
                    "detected_share_of_finite": float(game.observed_mask[finite].mean()) if game.observed_mask is not None else None,
                    "detection_flag": "available" if game.observed_mask is not None else "unknown",
                    "supplier_smoothing_parameters": "unknown", "secondary_smoothing_risk": True,
                    "identity": "stable_anonymous_ids" if source == "Metrica" else "provider_roster_ids_not_independent_identity_truth",
                    "diagnostic_direction_source": loaded.audit["diagnostic_direction_source"],
                    "metadata_matches_model_calibration": True if declared_goals else None,
                    "context": loaded.context.provenance})
                print(f"PREPARED {source}/{match_id}: {base.size} paired rows, {len(match_cases)} eligible cases, {len(match_masks)} masks", flush=True)
        representative, missing_cases = choose_cases(candidates)
        save_json(destination/"candidate_manifest.json", candidates)
        save_json(destination/"representative_manifest.json", representative)
        save_json(destination/"mask_manifest.json", masks)
        save_json(destination/"data_audit.json", audits)
        save_csv(destination/"sampling_shortages.csv", shortages+missing_cases)
        manifest.update({"phase": "sampling_frozen_before_predictions", "sampling_frozen_at": datetime.now(timezone.utc).isoformat(),
            "sampling_hashes": {n: sha(destination/n) for n in ("candidate_manifest.json", "representative_manifest.json", "mask_manifest.json")},
            "fold_scale_selection": scale_by_source, "data_quality": audits})
        save_json(destination/"manifest.json", manifest)
        print("SAMPLING FROZEN; starting held-out fitting", flush=True)
        directional, sensitivity, per_rows, fits, fallbacks = [], [], [], {}, []
        for source, held_out in matches:
            loaded = matches[(source, held_out)]
            train_ids = [key for key in matches if key[0] == source and key[1] != held_out]
            for label, data in (("original_0.2s", original), ("causal_0.4s", altered)):
                train = concatenate_strong_samples([data[key] for key in train_ids]); test = data[(source, held_out)]
                comparisons = fit_comparisons(train, test)
                p = test.phase2; game = loaded.game
                signs = np.array([np.sign(loaded.audit["diagnostic_goal_sides"].get((game.teams[j], int(game.period[f])), np.nan)-52.5)
                                  for f, j in zip(p.frame_indices, p.player_indices)])
                direction_known = np.isfinite(signs)
                for comparison, result in comparisons.items():
                    b = orient(result["baseline"]-p.true_positions, signs)
                    c = orient(result["candidate"]-p.true_positions, signs)
                    identifier = {"source": source, "match_id": held_out, "split": "held_out", "horizon_seconds": 1.,
                        "comparison": comparison, "preprocessing": label, "train_matches": "+".join(k[1] for k in train_ids),
                        "row_hash": row_hash(p.frame_indices, p.player_indices), "direction_coverage": float(direction_known.mean())}
                    summary = identifier | direction_metrics(b[direction_known], c[direction_known])
                    sensitivity.append(summary)
                    fallbacks.append(identifier | {"null": result["null_model"], "interaction": result["interaction_model"]})
                    if label != "original_0.2s":
                        continue
                    strata = [("all", "all", np.ones(test.size, bool))]
                    strata += [(state, "all", p.states == state) for state in DEFENSIVE_STATES]
                    strata += [("all", group, p.groups == group) for group in POSITION_GROUPS]
                    for state, group, mask in strata:
                        mask &= direction_known
                        directional.append(identifier | {"state": state, "position_group": group} |
                            direction_metrics(b[mask], c[mask]) | paired_block_interval(b[mask], c[mask], game.timestamp[p.frame_indices[mask]], game.period[p.frame_indices[mask]]))
                    if comparison == "A":
                        fits[(source, held_out)] = result
                        for i in range(test.size):
                            if not direction_known[i]:
                                continue
                            per_rows.append({"source": source, "match_id": held_out, "frame_index": int(p.frame_indices[i]),
                                "player_id": str(p.player_ids[i]), "time": float(game.timestamp[p.frame_indices[i]]),
                                "period": int(game.period[p.frame_indices[i]]), "state": str(p.states[i]), "position_group": str(p.groups[i]),
                                "baseline_error_x": b[i, 0], "baseline_error_y": b[i, 1], "candidate_error_x": c[i, 0], "candidate_error_y": c[i, 1],
                                "paired_gain_x": b[i, 0]**2-c[i, 0]**2, "paired_gain_y": b[i, 1]**2-c[i, 1]**2})
                print(f"SCORED {source}/{held_out}/{label}", flush=True)
            save_csv(destination/"directional_errors.csv", directional)
            save_csv(destination/"preprocessing_sensitivity.csv", sensitivity)
        save_json(destination/"fit_parameters.json", fallbacks)
        pd.DataFrame(per_rows).to_parquet(destination/"paired_errors.parquet", index=False)
        for row in candidates:
            fit = fits[(row["source"], row["match_id"])]; p = original[(row["source"], row["match_id"])].phase2
            idx = row["rows"]
            row["paired_gain"] = float(np.mean(np.sum((fit["baseline"][idx]-p.true_positions[idx])**2-(fit["candidate"][idx]-p.true_positions[idx])**2, axis=1)))
        extremes, extreme_shortages = choose_cases(candidates, extreme=True, excluded=representative)
        chosen = representative+extremes
        save_csv(destination/"extreme_shortages.csv", extreme_shortages)
        export_cases(destination, chosen, matches, original, fits, analysis_id)
        print("RECONSTRUCTION: identical frozen masks and training-only selection", flush=True)
        evaluate_reconstruction(matches, masks, destination); synthetic_diagnostics(destination)
        render_figures(destination)
        manifest.update({"phase": "completed", "completed_at": datetime.now(timezone.utc).isoformat(),
                         "held_out_matches": len(matches), "case_count": len(chosen), "mask_count": len(masks),
                         "summary": [r for r in sensitivity if r["preprocessing"] == "original_0.2s"],
                         "review_status": "pending_two_independent_human_reviewers"})
        manifest["files"] = [{"path": str(p.relative_to(destination)), "sha256": sha(p)} for p in sorted(destination.rglob("*"))
                             if p.is_file() and p.name != "manifest.json"]
        save_json(destination/"manifest.json", manifest)
    except Exception as exc:
        manifest.update({"phase": "failed", "error": str(exc), "traceback": traceback.format_exc()})
        save_json(destination/"manifest.json", manifest)
        raise


def export_cases(destination: Path, chosen: list[dict], matches: dict, samples: dict,
                 fits: dict, analysis_id: str) -> None:
    """Write traceable single-player cases, preserving predictions outside the pitch."""
    rows = []
    for row in chosen:
        key = (row["source"], row["match_id"]); loaded, fit, p = matches[key], fits[key], samples[key].phase2
        game = loaded.game; frames = []
        for idx in row["rows"]:
            f, j = int(p.frame_indices[idx]), int(p.player_indices[idx])
            sign = np.sign(loaded.audit["diagnostic_goal_sides"][(game.teams[j], int(game.period[f]))]-52.5)
            rotation = np.array([sign])
            frames.append({"timestamp": float(game.timestamp[f]), "target_timestamp": float(game.timestamp[f+p.horizon_frames]),
                "actual_start": p.positions[idx].tolist(), "actual_end": p.true_positions[idx].tolist(),
                "baseline": fit["baseline"][idx].tolist(), "candidate": fit["candidate"][idx].tolist(),
                "baseline_direction_error": orient((fit["baseline"][idx]-p.true_positions[idx])[None], rotation)[0].tolist(),
                "candidate_direction_error": orient((fit["candidate"][idx]-p.true_positions[idx])[None], rotation)[0].tolist(),
                "velocity_goal_axes": orient(p.velocities[idx][None], rotation)[0].tolist(),
                "components_goal_axes": orient(fit["contributions"][idx][None], rotation)[0].tolist(),
                "components_native": fit["contributions"][idx].tolist(),
                "state": str(p.states[idx]), "provider_detected": bool(game.observed_mask[f, j]) if game.observed_mask is not None else None,
                "target_detected": bool(game.observed_mask[f+p.horizon_frames, j]) if game.observed_mask is not None else None})
        observed = np.flatnonzero((game.period == row["period"]) & (game.timestamp >= row["start_time"])
                                 & (game.timestamp <= row["end_time"]+1))
        payload = {k: v for k, v in row.items() if k != "rows"} | {"analysis_id": analysis_id, "revision": 1,
            "comparison": "A", "baseline_name": "K_g", "candidate_name": "K_g+I_g", "horizon_seconds": 1.,
            "protocol_id": PROTOCOL.name, "evidence_level": "exploratory", "frames": frames,
            "observed_trajectory": [{"timestamp": float(game.timestamp[f]), "position": game.xy[f, row["player_index"]].tolist()}
                                    for f in observed if np.all(np.isfinite(game.xy[f, row["player_index"]]))],
            "component_names": list(legacy.fit_strong_model_suite.__globals__["INTERACTION_TERM_NAMES"]),
            "review_status": "pending"}
        save_json(destination/"cases"/(row["case_id"]+".json"), payload)
        rows.append({k: v for k, v in payload.items() if k not in ("frames", "observed_trajectory", "component_names")})
    save_csv(destination/"case_manifest.csv", rows)
    save_csv(destination/"review_template.csv", [{"analysis_id": analysis_id, "revision": 1, "case_id": r["case_id"],
        "reviewer_id": reviewer, "category": "", "secondary_categories": "", "evidence_time": "", "notes": "", "status": "pending"}
        for r in rows for reviewer in ("reviewer_1", "reviewer_2")])


def render_figures(destination: Path) -> None:
    """Render static result figures with explicit units and comparison labels."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    df = pd.read_csv(destination/"directional_errors.csv")
    d = df[(df.state == "all") & (df.position_group == "all") & (df.comparison == "A")]
    for source, subset in d.groupby("source", sort=True):
        fig, axes = plt.subplots(1, 2, figsize=(11, 4), constrained_layout=True)
        x = np.arange(len(subset))
        for offset, name, color in ((-.18, "baseline", "#476eab"), (.18, "candidate", "#c94f50")):
            axes[0].bar(x+offset, subset[f"{name}_mse_x"], .35, label=name, color=color)
            axes[1].bar(x+offset, subset[f"{name}_mse_y"], .35, label=name, color=color)
        for ax, title in zip(axes, ("Longitudinal MSE", "Lateral MSE")):
            ax.set_title(title); ax.set_ylabel("Squared metres"); ax.set_xticks(x, subset.match_id.astype(str), rotation=45, ha="right"); ax.legend()
        fig.suptitle(f"{source} | held-out | A: K_g vs K_g+I_g | 1s")
        fig.savefig(destination/"figures"/f"directional_{source}.png", dpi=160); plt.close(fig)
        fig, ax = plt.subplots(figsize=(9, 4), constrained_layout=True)
        for offset, direction, color in ((-.1, "x", "#b85254"), (.1, "y", "#417cac")):
            mean = subset[f"gain_mse_{direction}"]
            low, high = subset[f"gain_mse_{direction}_ci_low"], subset[f"gain_mse_{direction}_ci_high"]
            ax.errorbar(x+offset, mean, yerr=np.vstack((np.maximum(0, mean-low), np.maximum(0, high-mean))), fmt="o", label=direction, color=color)
        ax.axhline(0, color="gray", linewidth=.8); ax.set_xticks(x, subset.match_id.astype(str), rotation=45, ha="right")
        ax.set_ylabel("Paired squared improvement (m²)"); ax.legend(); ax.set_title(f"{source} | 2000 x 10s blocks | descriptive, not match-population CI")
        fig.savefig(destination/"figures"/f"paired_{source}.png", dpi=160); plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--sources", nargs="+", choices=["Metrica", "SkillCorner"], default=["Metrica", "SkillCorner"])
    args = parser.parse_args()
    if not all(c.isalnum() or c in "-_" for c in args.run_id):
        parser.error("Use only letters, numbers, underscores and hyphens in run-id")
    run(ROOT/"outputs/research_diagnostics"/args.run_id, args.sources)
