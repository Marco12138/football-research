"""Run precommitted shared-response diagnostics without changing any released model."""

from __future__ import annotations

import argparse
from collections import Counter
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
import run_target_diagnostics as prior
from football_analytics import strong_kinematic_null as skn
from football_analytics.causal_validation import paired_block_bootstrap_rmse, time_block_ids
from football_analytics.defensive_forces_phase2 import DEFENSIVE_STATES
from football_analytics.kinematic_closeout import fit_intercept_null, predict_intercept_null
from football_analytics.research_diagnostics import row_hash
from football_analytics.temporal_response import HORIZONS, SEED, RESPONSES, fit_temporal_model, predict_temporal_model, select_offball_pair

PROTOCOL = ROOT/"docs/preregistration/2026-09-19-temporal-response-v1.md"
sha, save_json, save_csv = prior.sha, prior.save_json, prior.save_csv


def load_common(matches: dict, out: Path) -> dict:
    """Use archived endpoint eligibility, recording t0 pairing before any new fit."""
    cache = prior.previous.legacy.SampleCache(matches, prior.previous.legacy.StrongKinematicNullConfig())
    old = {r["match_id"]: r for r in json.loads((prior.OLD/"target_sample_audit.json").read_text())}
    data, rows, audits, counts = {}, [], [], []
    for mid, loaded in matches.items():
        base = cache.get(mid, 1., 2)
        valid, truth = prior.previous.native_endpoints(loaded, base, HORIZONS)
        sample = skn.subset_strong_samples(base, valid)
        p, game = sample.phase2, loaded.game
        digest = row_hash(p.frame_indices, p.player_indices)
        if digest != old[mid]["row_hash"]:
            raise ValueError(f"Frozen origin membership changed: {mid}")
        data[mid] = {"sample": sample, "truth": truth[valid], "signs": prior.previous.goal_signs(loaded, sample)}
        reasons, sources = Counter(), Counter()
        ambiguous = 0
        for f, j, state, group in zip(p.frame_indices, p.player_indices, p.states, p.groups):
            team = loaded.possession.team[f]
            slots = np.flatnonzero(np.asarray(game.teams) == team)
            result = select_offball_pair(game.xy[f, j], game.ball[f], game.xy[f, slots], [game.player_ids[k] for k in slots])
            reasons[result["reason"]] += 1
            if result["reason"] != "eligible":
                continue
            opponent = slots[result["selected_index"]]
            sources[str(loaded.possession.source[f])] += 1
            ambiguous += result["candidate_count"] > 1
            rows.append({"source": "Metrica", "match_id": mid, "period": int(game.period[f]), "frame_index": int(f),
                         "timestamp": float(game.timestamp[f]), "player_id": str(game.player_ids[j]),
                         "opponent_id": str(game.player_ids[opponent]), "state": state, "position_group": group,
                         "possession_source": str(loaded.possession.source[f]),
                         **{k: v for k, v in result.items() if k not in ("selected_index", "reason")}})
        counts.append({"source": "Metrica", "match_id": mid, "common_origins": sample.size,
                       "qualified_origins": reasons["eligible"], "ambiguous_origins": int(ambiguous),
                       **{k: reasons[k] for k in ("missing_origin_coordinates", "defender_near_ball", "no_eligible_nearby_opponent")},
                       "possession_source_counts": json.dumps(sources, sort_keys=True), "status": "ok" if reasons["eligible"] else "insufficient"})
        audits.append({"match_id": mid, "rows": sample.size, "row_hash": digest, "native_fps": game.fps,
                       "origin_step_seconds": 1., "provider_smoothing": "unknown", "future_duration_filter": False})
    columns = ["source", "match_id", "period", "frame_index", "timestamp", "player_id", "opponent_id", "state", "position_group",
               "possession_source", "candidate_count", "pair_distance_m", "defender_ball_distance_m", "opponent_ball_distance_m"]
    frame = pd.DataFrame(rows, columns=columns).sort_values(["match_id", "period", "timestamp", "player_id"], kind="stable")
    if frame.duplicated(["match_id", "period", "frame_index", "player_id"]).any():
        raise ValueError("Duplicate defensive origin in pairing audit")
    frame.to_csv(out/"offball_manifest.csv", index=False, encoding="utf-8-sig")
    save_csv(out/"offball_summary.csv", counts)
    save_json(out/"sample_audit.json", audits)
    return data


def metric(loaded: object, sample: skn.StrongKinematicSamples, truth: np.ndarray, baseline: np.ndarray,
           candidate: np.ndarray, state: str, horizon: float, comparison: str) -> dict:
    """Report paired block uncertainty with complete failures and exact baseline names."""
    p = sample.phase2
    mask = np.ones(sample.size, bool) if state == "all" else p.states == state
    row = {"source": "Metrica", "test_match": loaded.match_id, "split": "held_out", "state": state,
           "horizon_seconds": horizon, "comparison": comparison, "sample_count": int(mask.sum()),
           "row_hash": row_hash(p.frame_indices[mask], p.player_indices[mask]),
           "status": "ok" if mask.sum() >= 200 else "insufficient"}
    if not mask.any():
        return row
    b, c = baseline[mask]-truth[mask], candidate[mask]-truth[mask]
    if not np.all(np.isfinite(b)) or not np.all(np.isfinite(c)):
        raise ValueError("Nonfinite predictions cannot be silently dropped")
    blocks = time_block_ids(loaded.game.timestamp, p.frame_indices[mask], 10., loaded.game.period)
    stats = paired_block_bootstrap_rmse(np.linalg.norm(b, axis=1), np.linalg.norm(c, axis=1), blocks, seed=SEED)
    return row | stats | {"gain_pct": stats["relative_improvement"]*100,
                          "paired_mse_gain": float(np.mean(np.sum(b*b-c*c, axis=1)))}


def run(run_id: str) -> None:
    """Freeze source evidence, audit eligibility, then compare two shared-response fits."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise ValueError("Invalid run ID")
    committed = subprocess.check_output(["git", "show", "HEAD:football-analytics/"+str(PROTOCOL.relative_to(ROOT))], cwd=ROOT)
    if committed != PROTOCOL.read_bytes():
        raise ValueError("Commit the exact protocol before running")
    out = ROOT/"outputs/temporal_diagnostics"/run_id
    out.mkdir(parents=True, exist_ok=False)
    (out/"models").mkdir()
    (out/"figures").mkdir()
    files = [Path(__file__), ROOT/"scripts/summarize_temporal_response.py", ROOT/"analytics/football_analytics/temporal_response.py",
             ROOT/"scripts/run_target_diagnostics.py", ROOT/"scripts/run_target_dynamics.py", ROOT/"scripts/evaluate_strong_kinematic_null.py"]
    files += [ROOT/"analytics/football_analytics"/name for name in ("strong_kinematic_null.py", "kinematic_closeout.py", "config.py",
              "defensive_forces_phase2.py", "defensive_forces.py", "causal_context.py", "causal_validation.py", "research_diagnostics.py")]
    inputs = [p for p in (ROOT/"data/downloads/metrica").rglob("*") if p.is_file() and p.suffix.lower() in (".csv", ".xml", ".json", ".txt")]
    inputs += list((prior.OLD/"models").glob("*_kinematic_*.json"))+[prior.OLD/"target_sample_audit.json"]
    manifest = {"run_id": run_id, "status": "running", "source": "Metrica", "nature": "exploratory",
                "created_at": datetime.now(timezone.utc).isoformat(), "protocol_sha256": sha(PROTOCOL),
                "protocol_commit": subprocess.check_output(["git", "log", "-1", "--format=%H", "--", str(PROTOCOL)], cwd=ROOT, text=True).strip(),
                "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in files},
                "input_hashes": {str(p.relative_to(ROOT)): sha(p) for p in inputs}, "seed": SEED,
                "default_model_changed": False, "scientific_gate_passed": False, "baseline": "K_gs,b"}
    save_json(out/"execution_freeze.json", manifest)
    save_json(out/"manifest.json", manifest)
    try:
        print("LOAD Metrica only", flush=True)
        matches = prior.previous.legacy._load_source("Metrica", prior.previous.legacy.StrongKinematicNullConfig())
        data = load_common(matches, out)
        manifest["offball_manifest_sha256"] = sha(out/"offball_manifest.csv")
        manifest["eligibility_frozen_at"] = datetime.now(timezone.utc).isoformat()
        save_json(out/"eligibility_freeze.json", {k: manifest[k] for k in ("run_id", "offball_manifest_sha256", "eligibility_frozen_at")})
        results, coefficients, cells = [], [], []
        manifest["fitting_started_at"] = datetime.now(timezone.utc).isoformat()
        for test_id, loaded in matches.items():
            print(f"FIT {test_id}", flush=True)
            train_ids = sorted(set(matches)-{test_id})
            train = skn.concatenate_strong_samples([data[k]["sample"] for k in train_ids])
            train_y = np.concatenate([data[k]["truth"] for k in train_ids])
            train_signs = np.concatenate([data[k]["signs"] for k in train_ids])
            labels = np.concatenate([np.full(data[k]["sample"].size, k) for k in train_ids])
            test = data[test_id]
            train_base, test_base = [], []
            for j, h in enumerate(HORIZONS):
                tr = prior.at_horizon(train, train_y, j)
                te = prior.at_horizon(test["sample"], test["truth"], j)
                null = fit_intercept_null(tr, train_signs)
                frozen = json.loads((prior.OLD/"models"/f"target_{test_id}_kinematic_h{h}.json").read_text())
                pred = predict_intercept_null(te, test["signs"], null)
                np.testing.assert_allclose(pred, predict_intercept_null(te, test["signs"], frozen), atol=1e-9, rtol=0)
                train_base.append(predict_intercept_null(tr, train_signs, null))
                test_base.append(pred)
                save_json(out/"models"/f"{test_id}_null_h{h}.json", null)
            train_base, test_base = np.stack(train_base, axis=1), np.stack(test_base, axis=1)
            predictions = {}
            for response in RESPONSES:
                model = fit_temporal_model(train.phase2.phase2_features[:, 1:], train_y-train_base,
                    train.phase2.groups, train.phase2.states, labels, response)
                correction, status = predict_temporal_model(test["sample"].phase2.phase2_features[:, 1:],
                    test["sample"].phase2.groups, test["sample"].phase2.states, model)
                model["train_matches"], model["test_match"] = train_ids, test_id
                model["heldout_fallback_counts"] = dict(Counter(status))
                save_json(out/"models"/f"{test_id}_{response}.json", model)
                predictions[response] = test_base+correction
                for key, cell in model["cells"].items():
                    cells.append({"test_match": test_id, "train_matches": "+".join(train_ids), "response": response,
                                  "cell": key, **{k: cell.get(k) for k in ("status", "origins", "rank", "condition_number")}})
                    for term, coef, scale in zip(skn.INTERACTION_TERM_NAMES, cell.get("coefficients", []), cell.get("feature_rms", [])):
                        coefficients.append({"source": "Metrica", "split": "training", "test_match": test_id,
                                             "response": response, "cell": key, "term": term, "coefficient": coef,
                                             "feature_rms": scale, "units": model["coefficient_units"]})
            for j, h in enumerate(HORIZONS):
                for state in ("all", *DEFENSIVE_STATES):
                    for name, base, pred in (("linear_vs_K_gs_b", test_base, predictions["linear"]),
                        ("quadratic_vs_K_gs_b", test_base, predictions["quadratic"]),
                        ("quadratic_vs_linear", predictions["linear"], predictions["quadratic"])):
                        results.append(metric(loaded, test["sample"], test["truth"][:, j], base[:, j], pred[:, j], state, h, name))
        for name, values in (("evaluation", results), ("coefficients", coefficients), ("cell_diagnostics", cells)):
            save_csv(out/f"{name}.csv", values)
        from summarize_temporal_response import finish
        finish(out, manifest)
        print(f"COMPLETED {run_id}", flush=True)
    except Exception as error:
        manifest.update(status="failed", error=f"{type(error).__name__}: {error}")
        save_json(out/"manifest.json", manifest)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    run(parser.parse_args().run_id)
