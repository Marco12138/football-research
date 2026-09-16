"""Execute the append-only Metrica target diagnostics with a precommitted protocol."""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"analytics"), str(ROOT/"scripts")]
import run_target_dynamics as previous
from football_analytics import strong_kinematic_null as skn
from football_analytics.causal_validation import paired_block_bootstrap_rmse, time_block_ids
from football_analytics.defensive_forces_phase2 import DEFENSIVE_STATES, SCALE_CANDIDATES, phase2_force_features
from football_analytics.kinematic_closeout import fit_intercept_null, predict_intercept_null
from football_analytics.research_diagnostics import row_hash
from football_analytics.target_dynamics import TargetDynamicsConfig, scene_anchors, predict_target_model, frozen_prediction, transition
from football_analytics.target_diagnostics import (
    HORIZONS, SEED, fit_diagnostic_model, fit_diagnostic_cell, simplex_grid,
    weight_displacement, synthetic_recovery, geometry_bins,
)

PROTOCOL = ROOT/"docs/preregistration/2026-09-16-target-diagnostics-v1.md"
OLD = ROOT/"outputs/target_dynamics/20260915-target-feasibility-v1"
sha, save_json, save_csv = previous.sha, previous.save_json, previous.save_csv


def at_horizon(sample: skn.StrongKinematicSamples, truth: np.ndarray, j: int) -> skn.StrongKinematicSamples:
    """Relabel common rows without recomputing any origin feature from future data."""
    return replace(sample, phase2=replace(sample.phase2, true_positions=truth[:, j],
                                         duration_seconds=float(HORIZONS[j]), horizon_frames=int(HORIZONS[j]*25)))


def metric(loaded: previous.legacy.LoadedMatch, sample: skn.StrongKinematicSamples,
           truth: np.ndarray, baseline_positions: np.ndarray, candidate_positions: np.ndarray,
           mask: np.ndarray, **labels: object) -> dict:
    """Retain every specified stratum and compute paired whole-frame block intervals."""
    p = sample.phase2
    count = int(mask.sum())
    output = {"source": "Metrica", "test_match": loaded.match_id, "split": "held_out",
              "sample_count": count, "row_hash": row_hash(p.frame_indices[mask], p.player_indices[mask]),
              "status": "ok" if count >= 200 else "insufficient", **labels}
    if not count:
        return output
    b, c = baseline_positions[mask]-truth[mask], candidate_positions[mask]-truth[mask]
    if not np.all(np.isfinite(b)) or not np.all(np.isfinite(c)):
        return output | {"status": "unavailable", "failed_rows": int((~np.all(np.isfinite(c), axis=1)).sum())}
    blocks = time_block_ids(loaded.game.timestamp, p.frame_indices[mask], 10., loaded.game.period)
    stats = paired_block_bootstrap_rmse(np.linalg.norm(b, axis=1), np.linalg.norm(c, axis=1), blocks, seed=SEED)
    return output | stats | {"gain_pct": 100*stats["relative_improvement"],
                             "paired_mse_gain": float(np.mean(np.sum(b*b-c*c, axis=1)))}


def prepare_data(matches: dict, out: Path) -> dict:
    """Rebuild the old causal common sample and assert exact archived row membership."""
    cache = previous.legacy.SampleCache(matches, previous.legacy.StrongKinematicNullConfig())
    old_audit = {r["match_id"]: r for r in json.loads((OLD/"target_sample_audit.json").read_text())}
    data = {}
    for mid, loaded in matches.items():
        print(f"PREPARE {mid}", flush=True)
        base = cache.get(mid, 1., 2)
        valid, truth = previous.native_endpoints(loaded, base, tuple(HORIZONS))
        sample = skn.subset_strong_samples(base, valid)
        p, game = sample.phase2, loaded.game
        digest = row_hash(p.frame_indices, p.player_indices)
        if digest != old_audit[mid]["row_hash"]:
            raise ValueError(f"Archived row membership changed: {mid}")
        anchors, selected_ids, counts = [], [], []
        for f, j, group in zip(p.frame_indices, p.player_indices, p.groups):
            team = game.team_mask(game.teams[j])
            goal = loaded.context.goal_sides[(game.teams[j], int(game.period[f]))]
            a = scene_anchors(game.xy[f, j], loaded.velocity[f, j], group, game.xy[f, team], game.xy[f, ~team], game.ball[f], goal, SCALE_CANDIDATES[2])
            # Retain the model's stable t0 provider slot even when coordinates coincide.
            opponent_slots = np.flatnonzero((~team) & np.all(np.isfinite(game.xy[f]), axis=1))
            mates = game.xy[f, team]
            result = phase2_force_features(game.xy[f, j], loaded.velocity[f, j], group,
                mates[np.all(np.isfinite(mates), axis=1)], game.xy[f, opponent_slots], game.ball[f], goal, SCALE_CANDIDATES[2])
            selected = opponent_slots[result[1]["top_opponent_indices"][0]]
            if not np.array_equal(game.xy[f, selected], a[2]):
                raise ValueError("Stable opponent slot disagrees with frozen anchor")
            anchors.append(a)
            selected_ids.append(int(selected))
            distance = np.linalg.norm(game.xy[f, ~team]-game.xy[f, j], axis=1)
            counts.append(int(np.sum(distance <= 10)))
        signs = previous.goal_signs(loaded, sample)
        goals = np.column_stack((np.where(signs > 0, 105., 0.), np.full(sample.size, 34.)))
        bins = geometry_bins(np.array(counts), np.minimum(p.positions[:, 1], 68-p.positions[:, 1]),
                             np.linalg.norm(p.positions-goals, axis=1))
        data[mid] = {"sample": sample, "truth": truth[valid], "anchors": np.array(anchors),
                     "signs": signs, "opponent_slots": np.array(selected_ids), "bins": bins}
    save_json(out/"sample_audit.json", [{"match_id": k, "rows": d["sample"].size,
               "row_hash": row_hash(d["sample"].phase2.frame_indices, d["sample"].phase2.player_indices),
               "native_fps": matches[k].game.fps} for k, d in data.items()])
    return data


def inner_scales(data: dict, train_ids: list[str]) -> tuple[np.ndarray, list[dict]]:
    """Estimate horizon normalizers by whole-match inner validation, excluding outer test."""
    rows, losses = [], []
    for test_id in train_ids:
        inner_ids = [k for k in train_ids if k != test_id]
        train = skn.concatenate_strong_samples([data[k]["sample"] for k in inner_ids])
        truth = np.concatenate([data[k]["truth"] for k in inner_ids])
        signs = np.concatenate([data[k]["signs"] for k in inner_ids])
        current = []
        for j, h in enumerate(HORIZONS):
            fit = fit_intercept_null(at_horizon(train, truth, j), signs)
            pred = predict_intercept_null(at_horizon(data[test_id]["sample"], data[test_id]["truth"], j), data[test_id]["signs"], fit)
            loss = float(np.mean(np.sum((pred-data[test_id]["truth"][:, j])**2, axis=1)))
            if not np.isfinite(loss):
                raise ValueError("Inner normalization unavailable")
            current.append(loss)
            rows.append({"inner_train_matches": "+".join(inner_ids), "inner_validation_match": test_id,
                         "horizon_seconds": h, "mse_m2": loss, "split": "outer_training_inner_validation"})
        losses.append(current)
    return np.maximum(np.mean(losses, axis=0), 1e-8), rows


def environment_predictions(loaded: previous.legacy.LoadedMatch, data: dict,
                            model: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Update identified external anchors only; never reset a defender with future truth."""
    game, p = loaded.game, data["sample"].phase2
    n = data["sample"].size
    g, k = np.full(n, np.nan), np.full(n, np.nan)
    weights = np.full((n, 3), np.nan)
    for group in np.unique(p.groups):
        for state in DEFENSIVE_STATES:
            mask = (p.groups == group) & (p.states == state)
            cell = model["cells"].get(f"{group}|{state}", {})
            if cell.get("status") != "ok":
                cell = model["cells"].get(group, {})
            if cell.get("status") == "ok":
                g[mask], k[mask], weights[mask] = cell["gamma"], cell["kappa"], cell["weights"]
    dt = 1/game.fps
    cd = np.array([transition(dt, a, b) if np.isfinite(a+b) else (np.nan, np.nan) for a, b in zip(g, k)])
    c, d = cd[:, 0, None], cd[:, 1, None]
    own_team = np.asarray(game.teams)[p.player_indices]
    teammate_mask = np.asarray(game.teams)[None, :] == own_team[:, None]
    teammate_mask[np.arange(n), p.player_indices] = False
    position, velocity = p.positions.copy(), p.velocities.copy()
    valid = np.isfinite(g+k)
    dynamic, frozen = np.full((n, 3, 2), np.nan), np.full((n, 3, 2), np.nan)
    shifts, maximum = np.zeros((n, 3)), np.zeros(n)
    origin = None
    for step in range(76):
        frames = p.frame_indices+step
        time_valid = np.isclose(game.timestamp[frames]-game.timestamp[p.frame_indices], step/25, atol=1e-6, rtol=0)
        time_valid &= game.period[frames] == game.period[p.frame_indices]
        xy = game.xy[frames]
        ys = np.where(teammate_mask & np.all(np.isfinite(xy), axis=2), xy[:, :, 1], np.nan)
        median = np.nanmedian(ys, axis=1)
        anchors = np.stack((np.column_stack((data["anchors"][:, 0, 0], median)), game.ball[frames],
                            xy[np.arange(n), data["opponent_slots"]]), axis=1)
        valid &= time_valid & np.all(np.isfinite(anchors), axis=(1, 2))
        if origin is None:
            origin = anchors.copy()
        maximum = np.maximum(maximum, np.max(np.linalg.norm(anchors-origin, axis=2), axis=1))
        if step in (25, 50, 75):
            j = step//25-1
            dynamic[:, j], shifts[:, j] = position, maximum
        if step == 75:
            break
        target = np.einsum("nkc,nk->nc", anchors, weights)
        offset = position-target
        position, velocity = target+c*offset+d*velocity, -k[:, None]*d*offset+(c-g[:, None]*d)*velocity
    for group in np.unique(p.groups):
        for state in DEFENSIVE_STATES:
            mask = (p.groups == group) & (p.states == state) & np.isfinite(g+k)
            if mask.any():
                i = np.flatnonzero(mask)[0]
                target = np.einsum("nkc,nk->nc", origin[mask], weights[mask])
                frozen[mask] = frozen_prediction(p.positions[mask], p.velocities[mask], target, HORIZONS, g[i], k[i])
    return dynamic, frozen, shifts, valid


def run(run_id: str) -> None:
    """Freeze all input evidence before fitting, then execute all four diagnostics."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise ValueError("Invalid run id")
    committed = subprocess.check_output(["git", "show", "HEAD:football-analytics/"+str(PROTOCOL.relative_to(ROOT))], cwd=ROOT)
    if committed != PROTOCOL.read_bytes():
        raise ValueError("Commit protocol before execution")
    out = ROOT/"outputs/target_diagnostics"/run_id
    out.mkdir(parents=True, exist_ok=False)
    (out/"models").mkdir()
    (out/"figures").mkdir()
    code = [Path(__file__), ROOT/"analytics/football_analytics/target_diagnostics.py",
            ROOT/"analytics/football_analytics/target_dynamics.py", ROOT/"analytics/football_analytics/kinematic_closeout.py",
            ROOT/"scripts/run_target_dynamics.py", ROOT/"scripts/evaluate_strong_kinematic_null.py",
            ROOT/"scripts/summarize_target_diagnostics.py", ROOT/"analytics/football_analytics/defensive_forces.py",
            ROOT/"analytics/football_analytics/strong_kinematic_null.py", ROOT/"analytics/football_analytics/causal_context.py",
            ROOT/"analytics/football_analytics/defensive_forces_phase2.py", ROOT/"analytics/football_analytics/config.py"]
    manifest = {"run_id": run_id, "status": "running", "nature": "exploratory", "source": "Metrica",
                "created_at": datetime.now(timezone.utc).isoformat(), "protocol_sha256": sha(PROTOCOL),
                "protocol_commit": subprocess.check_output(["git", "log", "-1", "--format=%H", "--", str(PROTOCOL)], cwd=ROOT, text=True).strip(),
                "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in code}, "input_hashes": {},
                "previous_run": OLD.name, "previous_summary_sha256": sha(OLD/"public_summary.json"),
                "default_model_changed": False, "scientific_gate_passed": False, "seed": SEED}
    outputs = {name: [] for name in ("training_comparison", "normalization", "profile_loss", "anchor_sensitivity", "synthetic_recovery", "environment_comparison", "environment_coverage", "scenario_summary")}
    try:
        for p in sorted((OLD/"models").glob("target_*.json")):
            manifest["input_hashes"][str(p.relative_to(ROOT))] = sha(p)
        for p in sorted((ROOT/"data/downloads/metrica").rglob("*")):
            if p.is_file() and p.suffix.lower() in (".csv", ".xml", ".json", ".txt"):
                manifest["input_hashes"][str(p.relative_to(ROOT))] = sha(p)
        save_json(out/"execution_freeze.json", manifest)
        save_json(out/"manifest.json", manifest)
        print("LOAD Metrica only", flush=True)
        matches = previous.legacy._load_source("Metrica", previous.legacy.StrongKinematicNullConfig())
        data = prepare_data(matches, out)
        archived = pd.read_csv(OLD/"target_evaluation.csv")
        for fold_index, (test_id, loaded) in enumerate(matches.items()):
            print(f"D0 TRAINING {test_id}", flush=True)
            train_ids = sorted(set(matches)-{test_id})
            train = skn.concatenate_strong_samples([data[k]["sample"] for k in train_ids])
            test, tp = data[test_id], train.phase2
            p = test["sample"].phase2
            train_a = np.concatenate([data[k]["anchors"] for k in train_ids])
            train_y = np.concatenate([data[k]["truth"] for k in train_ids])
            train_m = np.concatenate([np.full(data[k]["sample"].size, k) for k in train_ids])
            config = TargetDynamicsConfig()
            scales, scale_rows = inner_scales(data, train_ids)
            outputs["normalization"].extend([r | {"outer_test_match": test_id, "outer_train_matches": "+".join(train_ids)} for r in scale_rows])
            strong = []
            for j, h in enumerate(HORIZONS):
                null = json.loads((OLD/"models"/f"target_{test_id}_kinematic_h{h}.json").read_text())
                strong.append(predict_intercept_null(at_horizon(test["sample"], test["truth"], j), test["signs"], null))
            strong = np.stack(strong, axis=1)
            originals = {}
            for name, indices in (("region", [0]), ("multi_anchor", [0, 1, 2])):
                old = json.loads((OLD/"models"/f"target_{test_id}_{name}.json").read_text())
                original, _ = predict_target_model(p.positions, p.velocities, test["anchors"], p.groups, p.states, old)
                originals[name] = (old, original)
                normalized = fit_diagnostic_model(tp.positions, tp.velocities, train_a[:, indices], train_y,
                                                   tp.groups, tp.states, train_m, config, 1/scales)
                save_json(out/"models"/f"{test_id}_{name}_normalized.json", normalized)
                norm_pred, _ = predict_target_model(p.positions, p.velocities, test["anchors"][:, indices], p.groups, p.states, normalized)
                independent = []
                for j, h in enumerate(HORIZONS):
                    separate = fit_diagnostic_model(tp.positions, tp.velocities, train_a[:, indices], train_y[:, j:j+1],
                                                    tp.groups, tp.states, train_m, replace(config, horizons=(float(h),)))
                    save_json(out/"models"/f"{test_id}_{name}_h{h}.json", separate)
                    pred, _ = predict_target_model(p.positions, p.velocities, test["anchors"][:, indices], p.groups, p.states, separate)
                    independent.append(pred[:, 0])
                for branch, prediction in (("shared_raw", original), ("shared_normalized", norm_pred), ("independent_raw", np.stack(independent, axis=1))):
                    for j, h in enumerate(HORIZONS):
                        for state in ("all", *DEFENSIVE_STATES):
                            mask = np.ones(len(p.positions), bool) if state == "all" else p.states == state
                            row = metric(loaded, test["sample"], test["truth"][:, j], strong[:, j], prediction[:, j], mask,
                                         model=name, branch=branch, horizon_seconds=h, state=state, baseline="K_gs,b")
                            if branch == "shared_raw" and state == "all":
                                old_row = archived.query("test_match == @test_id and model == @name and baseline == 'strong_intercept' and state == 'all' and horizon_seconds == @h").iloc[0]
                                if not np.isclose(row["candidate_rmse"], old_row.candidate_rmse, atol=1e-9, rtol=0):
                                    raise ValueError("Frozen prediction changed")
                            outputs["training_comparison"].append(row)
            print(f"D1 PROFILE {test_id}", flush=True)
            for key, cell in originals["multi_anchor"][0]["cells"].items():
                if "|" not in key:
                    continue
                group, state = key.split("|")
                tr = (tp.groups == group) & (tp.states == state)
                te = (p.groups == group) & (p.states == state)
                if cell["status"] != "ok" or tr.sum() < 250:
                    outputs["profile_loss"].append({"test_match": test_id, "cell": key, "status": "insufficient"})
                    continue
                exact = weight_displacement(cell["gamma"], cell["kappa"], train_a[tr])
                distances = np.linalg.norm(train_a[tr]-tp.positions[tr, None], axis=2)
                for j, h in enumerate(HORIZONS):
                    for ai in range(3):
                        outputs["anchor_sensitivity"].append({"test_match": test_id, "cell": key, "split": "training",
                            "anchor": ("formation", "ball", "opponent")[ai], "horizon_seconds": h,
                            "distance_median_m": float(np.median(distances[:, ai])), "distance_p95_m": float(np.quantile(distances[:, ai], .95)),
                            "vertex_shift_median_m": float(np.median(exact[:, j, ai])), "gamma": cell["gamma"], "kappa": cell["kappa"]})
                for w in simplex_grid():
                    fit = fit_diagnostic_cell(tp.positions[tr], tp.velocities[tr], train_a[tr], train_y[tr], train_m[tr], config, fixed_weights=w)
                    base = {"test_match": test_id, "cell": key, "train_matches": "+".join(train_ids), "train_rows": int(tr.sum()),
                            "test_rows": int(te.sum()), "weights": w.tolist(), "status": fit["status"], "training_loss_m2": fit.get("training_mse")}
                    if fit["status"] != "ok":
                        outputs["profile_loss"].append(base)
                        continue
                    pred = frozen_prediction(p.positions[te], p.velocities[te], np.einsum("nkc,k->nc", test["anchors"][te], w), HORIZONS, fit["gamma"], fit["kappa"])
                    for j, h in enumerate(HORIZONS):
                        outputs["profile_loss"].append(base | {"horizon_seconds": h, "gamma": fit["gamma"], "kappa": fit["kappa"],
                            "heldout_rmse_m": float(np.sqrt(np.mean(np.sum((pred[:, j]-test["truth"][te, j])**2, axis=1)))) if te.any() else None,
                            "heldout_status": "ok" if te.sum() >= 200 else "insufficient", "split": "training_profile_heldout_display_only"})
            print(f"D1 SYNTHETIC {test_id}", flush=True)
            outputs["synthetic_recovery"].extend(synthetic_recovery(tp.positions, tp.velocities, train_a, train_m, test_id, SEED+fold_index))
            print(f"D2 ENVIRONMENT {test_id}", flush=True)
            dynamic, control, shifts, usable = environment_predictions(loaded, test, originals["multi_anchor"][0])
            outputs["environment_coverage"].append({"test_match": test_id, "eligible_rows": test["sample"].size,
                "complete_external_rows": int(usable.sum()), "missing_rows": int((~usable).sum()),
                "row_hash": row_hash(p.frame_indices[usable], p.player_indices[usable]), "provider_smoothing": "unknown"})
            for j, h in enumerate(HORIZONS):
                for name, baseline in (("matched_frozen_excluding_self", control[:, j]), ("K_gs,b", strong[:, j])):
                    for bin_id in (-1, 0, 1, 2):
                        mask = usable if bin_id == -1 else usable & (np.digitize(shifts[:, j], [2., 5.]) == bin_id)
                        outputs["environment_comparison"].append(metric(loaded, test["sample"], test["truth"][:, j], baseline, dynamic[:, j], mask,
                            mode="offline_future_environment", baseline=name, horizon_seconds=h, environment_bin=bin_id))
                outputs["environment_comparison"].append(metric(loaded, test["sample"], test["truth"][:, j], originals["multi_anchor"][1][:, j], control[:, j], usable,
                            mode="self_exclusion_definition_control", baseline="original_frozen", horizon_seconds=h, environment_bin=-1))
            print(f"D3 SCENARIOS {test_id}", flush=True)
            for state in ("all", *DEFENSIVE_STATES):
                state_mask = np.ones(test["sample"].size, bool) if state == "all" else p.states == state
                for variable, bins in test["bins"].items():
                    for bin_id in range(3):
                        for j, h in enumerate(HORIZONS):
                            outputs["scenario_summary"].append(metric(loaded, test["sample"], test["truth"][:, j], strong[:, j], originals["multi_anchor"][1][:, j], state_mask & (bins == bin_id),
                                state=state, variable=variable, bin=bin_id, horizon_seconds=h, model="shared_raw_multi_anchor", baseline="K_gs,b"))
            for name, rows in outputs.items():
                save_csv(out/(name+".csv"), rows)
        from summarize_target_diagnostics import finish
        finish(out, manifest)
        print(f"COMPLETED {out}", flush=True)
    except Exception as exc:
        manifest.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        save_json(out/"manifest.json", manifest)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    run(parser.parse_args().run_id)
