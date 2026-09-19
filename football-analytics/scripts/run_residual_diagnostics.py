"""Freeze review sampling first; only then run additive Metrica residual diagnostics."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"analytics"), str(ROOT/"scripts")]
import run_temporal_response as previous
from football_analytics import strong_kinematic_null as skn
from football_analytics.defensive_forces_phase2 import DEFENSIVE_STATES
from football_analytics.kinematic_closeout import fit_intercept_null, predict_intercept_null
from football_analytics.offball_review import sample_pool, SEED, REVIEWERS
from football_analytics.research_diagnostics import row_hash
from football_analytics.residual_diagnostics import MODES, cross_fit, fit_independent, predict_independent, correction_alignment
from football_analytics.temporal_response import HORIZONS, fit_temporal_model, predict_temporal_model

PROTOCOL = ROOT/"docs/preregistration/2026-09-19-residual-crossfit-review-v1.md"
OLD = ROOT/"outputs/temporal_diagnostics/20260919-temporal-response-v1"
prior = previous.prior
sha, save_json, save_csv = prior.sha, prior.save_json, prior.save_csv


def committed(path: Path) -> str:
    """Require exact committed bytes, not merely a draft or dirty protocol."""
    key = "football-analytics/"+str(path.relative_to(ROOT))
    if subprocess.check_output(["git", "show", f"HEAD:{key}"], cwd=ROOT) != path.read_bytes():
        raise ValueError(f"Must commit the exact frozen artifact: {path.name}")
    return subprocess.check_output(["git", "log", "-1", "--format=%H", "--", str(path)], cwd=ROOT, text=True).strip()


def sample(run_id: str, out: Path) -> None:
    """Save the finite review pool without inspecting coordinates or fitting models."""
    protocol_commit = committed(PROTOCOL)
    out.mkdir(parents=True, exist_ok=False)
    source = OLD/"offball_manifest.csv"
    raw = pd.read_csv(source, dtype={"player_id": str, "opponent_id": str}).to_dict("records")
    if len(raw) != 23949:
        raise ValueError("Frozen origin count changed")
    pool, selected, strata = sample_pool(raw)
    for name, data in (("review_pool", pool), ("sampling_manifest", selected), ("strata", strata)):
        save_csv(out/f"{name}.csv", data)
    analysis_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"residual-review:{run_id}"))
    template = [{"analysis_id": analysis_id, "revision": 1, "case_id": r["case_id"], "reviewer_id": who,
                 "chosen_opponent_id": "", "relation": "", "possession": "", "category": "",
                 "evidence_time": "", "notes": "", "overinterpretation": ""} for r in selected for who in REVIEWERS]
    save_csv(out/"review_template.csv", template)
    freeze = {"run_id": run_id, "status": "sampling_frozen_pending_commit", "created_at": datetime.now(timezone.utc).isoformat(),
              "protocol_commit": protocol_commit, "protocol_sha256": sha(PROTOCOL), "seed": SEED,
              "input_sha256": sha(source), "input_rows": len(raw), "pool_size": len(pool), "case_count": len(selected),
              "analysis_id": analysis_id, "revision": 1,
              "sampling_shortage": any(s["game_type_shortage"] for s in strata),
              "files": {p.name: sha(p) for p in out.glob("*.csv")},
              "sampling_code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), ROOT/"analytics/football_analytics/offball_review.py"]}}
    save_json(out/"sampling_freeze.json", freeze)
    print(json.dumps({k: freeze[k] for k in ("pool_size", "case_count", "sampling_shortage", "analysis_id")}), flush=True)


def load_samples(matches: dict, out: Path) -> tuple[dict, dict]:
    """Keep common-horizon and legacy one-second membership separately traceable."""
    cache = prior.previous.legacy.SampleCache(matches, prior.previous.legacy.StrongKinematicNullConfig())
    old = {r["match_id"]: r for r in json.loads((prior.OLD/"target_sample_audit.json").read_text())}
    data, legacy, audit = {}, {}, []
    for mid, loaded in matches.items():
        base = cache.get(mid, 1., 2)
        for name, horizons, store in (("common_1_2_3s", HORIZONS, data), ("legacy_E_1s", (1.,), legacy)):
            valid, truth = prior.previous.native_endpoints(loaded, base, horizons)
            item = skn.subset_strong_samples(base, valid)
            p = item.phase2
            digest = row_hash(p.frame_indices, p.player_indices)
            if name == "common_1_2_3s" and digest != old[mid]["row_hash"]:
                raise ValueError("Frozen common origins changed")
            store[mid] = {"sample": item, "truth": truth[valid], "signs": prior.previous.goal_signs(loaded, item),
                          "periods": loaded.game.period[p.frame_indices]}
            audit.append({"match_id": mid, "membership": name, "rows": item.size, "row_hash": digest,
                          "native_fps": loaded.game.fps, "provider_smoothing": "unknown"})
    save_csv(out/"sample_audit.csv", audit)
    return data, legacy


def cell_rows(model: dict, metadata: dict) -> list[dict]:
    """Include fitted and insufficient cells in the audit instead of dropping them."""
    if "cells" in model:
        return [metadata | {"cell": name, **item} for name, item in model["cells"].items()]
    values = [metadata | item | {"status": "ok"} for item in model.get("diagnostics", [])]
    values += [metadata | item | {"status": "insufficient"} for item in model.get("fallbacks", [])]
    return values


def null_predictions(train: object, train_y: np.ndarray, train_signs: np.ndarray, labels: np.ndarray,
                     periods: np.ndarray, test: dict, test_id: str, horizons: tuple,
                     out: Path, audit: list, cells: list, membership: str) -> tuple[dict, np.ndarray]:
    """Fit outer K once; generate each residual mode exclusively inside outer training."""
    train_base, test_base = [], []
    for j, h in enumerate(horizons):
        tr = prior.at_horizon(train, train_y, j)
        te = prior.at_horizon(test["sample"], test["truth"], j)
        model = fit_intercept_null(tr, train_signs)
        tb, vb = predict_intercept_null(tr, train_signs, model), predict_intercept_null(te, test["signs"], model)
        train_base.append(tb); test_base.append(vb)
        meta = {"test_match": test_id, "membership": membership, "residual_mode": "in_sample", "inner_fold": "outer_full",
                "horizon_seconds": h, "train_members": "+".join(sorted(np.unique(labels))), "evaluation_members": test_id}
        if membership == "common_1_2_3s":
            frozen = json.loads((prior.OLD/"models"/f"target_{test_id}_kinematic_h{h}.json").read_text())
        else:
            frozen = json.loads((prior.OLD/"models"/f"closeout_Metrica_{test_id}.json").read_text())["gsb"]["null"]
        np.testing.assert_allclose(vb, predict_intercept_null(te, test["signs"], frozen), atol=1e-9, rtol=0)
        cells.extend(cell_rows(model, meta))
        for split, pred, truth in (("full_training", tb, train_y[:, j]), ("outer_held_out", vb, test["truth"][:, j])):
            audit.append(meta | {"split": split, "rows": len(pred), "rmse_m": float(np.sqrt(np.mean(np.sum((pred-truth)**2, axis=1))))})
        save_json(out/"models"/f"{membership}_{test_id}_null_h{h}.json", model)
    modes = {"in_sample": np.stack(train_base, axis=1)}
    for mode in MODES[1:]:
        def fit_predict(keep: np.ndarray, held: np.ndarray, fold: str) -> np.ndarray:
            """Reestimate all null slopes/scales/fallbacks without the residual-label block."""
            predictions = []
            for j, h in enumerate(horizons):
                tr = prior.at_horizon(skn.subset_strong_samples(train, keep), train_y[keep], j)
                te = prior.at_horizon(skn.subset_strong_samples(train, held), train_y[held], j)
                model = fit_intercept_null(tr, train_signs[keep])
                value = predict_intercept_null(te, train_signs[held], model)
                predictions.append(value)
                meta = {"test_match": test_id, "membership": membership, "residual_mode": mode, "inner_fold": fold,
                        "horizon_seconds": h, "train_members": "+".join(sorted(set(f"{m}|{p}" for m, p in zip(labels[keep], periods[keep])))),
                        "evaluation_members": "+".join(sorted(set(f"{m}|{p}" for m, p in zip(labels[held], periods[held]))))}
                audit.append(meta | {"split": "inner_held_out", "rows": int(held.sum()), "training_rows": int(keep.sum()),
                                    "rmse_m": float(np.sqrt(np.mean(np.sum((value-train_y[held, j])**2, axis=1))))})
                cells.extend(cell_rows(model, meta))
                save_json(out/"models"/f"{membership}_{test_id}_{mode}_{fold.replace('|', '-')}_h{h}.json", model)
            return np.stack(predictions, axis=1)
        modes[mode] = cross_fit(labels, periods, mode, fit_predict, train_y.shape)
    return modes, np.stack(test_base, axis=1)


def export_cases(matches: dict, out: Path, freeze: dict) -> None:
    """Export observed native positions after the case list is committed; never interpolate."""
    selected = pd.read_csv(out/"sampling_manifest.csv").to_dict("records")
    for row in selected:
        loaded = matches[row["match_id"]]
        game = loaded.game
        f0 = int(row["frame_index"])
        team = str(loaded.possession.team[f0])
        frames, missing = [], 0
        eligible = np.flatnonzero((game.period == row["period"]) & (game.timestamp >= row["start_time"]) & (game.timestamp < row["end_time"]))
        chosen = sorted(set(eligible[::5].tolist()+[f0]))
        for f in chosen:
            players = [{"id": str(pid), "team": str(game.teams[j]), "x": float(xy[0]), "y": float(xy[1])}
                       for j, (pid, xy) in enumerate(zip(game.player_ids, game.xy[f])) if np.all(np.isfinite(xy))]
            missing += len(game.player_ids)-len(players)
            frames.append({"timestamp": float(game.timestamp[f]), "frame_index": int(f), "players": players,
                           "ball": game.ball[f].tolist() if np.all(np.isfinite(game.ball[f])) else None,
                           "possession_team": str(loaded.possession.team[f]), "is_observed": True})
        case = {**row, "analysis_id": freeze["analysis_id"], "revision": 1, "protocol_id": PROTOCOL.stem,
                "run_id": freeze["run_id"], "possession_team": team, "frames": frames,
                "opponents": [{"id": str(pid), "team": str(game.teams[j])} for j, pid in enumerate(game.player_ids) if str(game.teams[j]) == team
                              and np.all(np.isfinite(game.xy[f0, j]))],
                "quality": {"native_fps": game.fps, "display_fps": 5, "extra_anchor_frame": True,
                            "interpolated": False, "provider_smoothing": "unknown", "missing_player_entries": missing,
                            "video_available": False, "stable_ids_anonymized": True}, "status": "ready" if frames else "unavailable"}
        save_json(out/"cases"/f"{row['case_id']}.json", case)


def evaluate(run_id: str, out: Path) -> None:
    """Evaluate immutable outer splits after checking every sampling byte against git."""
    freeze = json.loads((out/"sampling_freeze.json").read_text())
    if (out/"execution_freeze.json").exists():
        raise ValueError("Run already started; use a new run ID rather than overwrite evidence")
    sampling_commit = committed(out/"sampling_freeze.json")
    committed(PROTOCOL)
    for name, expected in freeze["files"].items():
        committed(out/name)
        if sha(out/name) != expected:
            raise ValueError("Sampling bytes changed")
    if sha(OLD/"offball_manifest.csv") != freeze["input_sha256"] or sha(PROTOCOL) != freeze["protocol_sha256"]:
        raise ValueError("Protocol or sampling inputs changed")
    for directory in ("models", "cases", "figures"):
        (out/directory).mkdir(exist_ok=False)
    codes = [Path(__file__), ROOT/"scripts/summarize_residual_diagnostics.py"]
    codes += list((ROOT/"analytics/football_analytics").glob("*.py"))
    codes += [ROOT/"scripts"/n for n in ("run_temporal_response.py", "run_target_diagnostics.py", "run_target_dynamics.py", "evaluate_strong_kinematic_null.py")]
    inputs = [p for p in (ROOT/"data/downloads/metrica").rglob("*") if p.is_file() and p.suffix in (".csv", ".json", ".xml", ".txt")]
    inputs += list((OLD/"models").glob("*.json"))+list((prior.OLD/"models").glob("*.json"))
    manifest = freeze | {"status": "running", "sampling_commit": sampling_commit,
                         "fitting_started_at": datetime.now(timezone.utc).isoformat(), "source": "Metrica", "nature": "exploratory",
                         "baseline": "K_gs,b", "scientific_gate_passed": False, "default_model_changed": False,
                         "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in codes},
                         "input_hashes": {str(p.relative_to(ROOT)): sha(p) for p in inputs}}
    save_json(out/"execution_freeze.json", manifest); save_json(out/"manifest.json", manifest)
    try:
        print("LOAD Metrica (three original matches only)", flush=True)
        matches = prior.previous.legacy._load_source("Metrica", prior.previous.legacy.StrongKinematicNullConfig())
        data, legacy = load_samples(matches, out)
        export_cases(matches, out, freeze)
        results, legacy_rows, inner, cells, alignment = [], [], [], [], []
        for test_id, loaded in matches.items():
            train_ids = sorted(set(matches)-{test_id})
            for membership, items, horizons in (("common_1_2_3s", data, HORIZONS), ("legacy_E_1s", legacy, (1.,))):
                print(f"FIT {membership} outer={test_id}", flush=True)
                train = skn.concatenate_strong_samples([items[k]["sample"] for k in train_ids])
                y = np.concatenate([items[k]["truth"] for k in train_ids])
                signs = np.concatenate([items[k]["signs"] for k in train_ids])
                labels = np.concatenate([np.full(items[k]["sample"].size, k) for k in train_ids])
                periods = np.concatenate([items[k]["periods"] for k in train_ids])
                test = items[test_id]; tp, vp = train.phase2, test["sample"].phase2
                modes, test_base = null_predictions(train, y, signs, labels, periods, test, test_id, horizons, out, inner, cells, membership)
                predictions = {}
                for mode, train_base in modes.items():
                    if membership == "legacy_E_1s":
                        model = skn._fit_state_ridge(tp.phase2_features[:, 1:]*tp.prediction_duration, y[:, 0]-train_base[:, 0],
                                                    tp.groups, tp.states, skn.INTERACTION_TERM_NAMES, 10., 250)
                        correction = skn._predict_state_ridge(vp.phase2_features[:, 1:]*vp.prediction_duration, vp.groups, vp.states, model)
                        if mode == "in_sample":
                            frozen = json.loads((prior.OLD/"models"/f"closeout_Metrica_{test_id}.json").read_text())["gsb"]["interaction"]
                            np.testing.assert_allclose(correction, skn._predict_state_ridge(vp.phase2_features[:, 1:]*vp.prediction_duration,
                                                       vp.groups, vp.states, frozen), atol=1e-9, rtol=0)
                        save_json(out/"models"/f"legacy_E_{test_id}_{mode}.json", model)
                        for state in ("all", *DEFENSIVE_STATES):
                            legacy_rows.append(previous.metric(loaded, test["sample"], test["truth"][:, 0], test_base[:, 0],
                                test_base[:, 0]+correction, state, 1., "legacy_E_vs_K_gs_b") | {"residual_mode": mode, "membership": membership})
                        continue
                    for kind in ("linear", "quadratic", "per_horizon"):
                        if kind == "per_horizon":
                            model = fit_independent(tp.phase2_features[:, 1:], y-train_base, tp.groups, tp.states, labels)
                            correction, status = predict_independent(vp.phase2_features[:, 1:], vp.groups, vp.states, model)
                        else:
                            model = fit_temporal_model(tp.phase2_features[:, 1:], y-train_base, tp.groups, tp.states, labels, kind)
                            correction, status = predict_temporal_model(vp.phase2_features[:, 1:], vp.groups, vp.states, model)
                            if mode == "in_sample":
                                frozen = json.loads((OLD/"models"/f"{test_id}_{kind}.json").read_text())
                                np.testing.assert_allclose(correction, predict_temporal_model(vp.phase2_features[:, 1:], vp.groups, vp.states, frozen)[0], atol=1e-9, rtol=0)
                        model.update(residual_fit=mode, train_matches=train_ids, test_match=test_id,
                                     heldout_fallback_counts=dict(Counter(status.reshape(-1))))
                        save_json(out/"models"/f"{test_id}_{mode}_{kind}.json", model)
                        for j, sub in enumerate(model["models"] if kind == "per_horizon" else [model]):
                            cells.extend(cell_rows(sub, {"test_match": test_id, "residual_mode": mode, "model": kind,
                                                        "horizon_seconds": horizons[j] if kind == "per_horizon" else "shared"}))
                        predictions[mode, kind] = test_base+correction
                        if kind == "per_horizon":
                            for a, b in ((0, 1), (0, 2), (1, 2)):
                                for state in ("all", *DEFENSIVE_STATES):
                                    mask = np.ones(len(correction), bool) if state == "all" else vp.states == state
                                    alignment.append({"source": "Metrica", "split": "held_out", "test_match": test_id, "residual_mode": mode,
                                                      "state": state, "first_horizon": horizons[a], "second_horizon": horizons[b],
                                                      **correction_alignment(correction[mask, a], correction[mask, b])})
                if membership == "common_1_2_3s":
                    comparisons = []
                    for mode in MODES:
                        for kind in ("linear", "quadratic", "per_horizon"):
                            comparisons.append((mode, kind, "vs_K_gs_b", test_base, predictions[mode, kind]))
                        comparisons += [(mode, "quadratic", "vs_linear", predictions[mode, "linear"], predictions[mode, "quadratic"]),
                                        (mode, "per_horizon", "vs_quadratic", predictions[mode, "quadratic"], predictions[mode, "per_horizon"])]
                        if mode != "in_sample":
                            comparisons += [(mode, kind, "vs_in_sample", predictions["in_sample", kind], predictions[mode, kind])
                                            for kind in ("linear", "quadratic", "per_horizon")]
                    for mode, kind, compare, base, pred in comparisons:
                        for j, h in enumerate(horizons):
                            for state in ("all", *DEFENSIVE_STATES):
                                results.append(previous.metric(loaded, test["sample"], test["truth"][:, j], base[:, j], pred[:, j], state, h, compare)
                                               | {"residual_mode": mode, "model": kind, "membership": membership})
                for name, rows in (("evaluation", results), ("legacy_e", legacy_rows), ("inner_baseline", inner), ("fit_cells", cells), ("correction_alignment", alignment)):
                    save_csv(out/f"{name}.csv", rows)
        from summarize_residual_diagnostics import finish
        finish(out, manifest)
        print(f"COMPLETED {out}", flush=True)
    except Exception as error:
        manifest.update(status="failed", error=f"{type(error).__name__}: {error}")
        save_json(out/"manifest.json", manifest)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("sample", "evaluate"), required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_id):
        parser.error("Invalid run ID")
    destination = ROOT/"outputs/residual_diagnostics"/args.run_id
    (sample if args.phase == "sample" else evaluate)(args.run_id, destination)
