"""Execute precommitted S1 checks and nested S2 fits in one new immutable run."""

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
import run_residual_diagnostics as previous
from football_analytics import strong_kinematic_null as skn
from football_analytics.cover_ratio import RATIOS, SEED, ratio_features, select_ratio, mutual_nearest, engagement_check
from football_analytics.defensive_forces_phase2 import DEFENSIVE_STATES
from football_analytics.kinematic_closeout import fit_intercept_null, predict_intercept_null
from football_analytics.residual_diagnostics import cross_fit, fit_independent, predict_independent
from football_analytics.review_srs import DESIGN, sample_reviews, assigned_reviewers, precision_budget
from football_analytics.temporal_response import HORIZONS, select_offball_pair, fit_temporal_model, predict_temporal_model

S1 = ROOT/"docs/preregistration/2026-09-21-s1-review-design-v2.md"
S2 = ROOT/"docs/preregistration/2026-09-21-s2-cover-ratio-v1.md"
OLD = ROOT/"outputs/residual_diagnostics/20260919-residual-crossfit-v1"
sha, save_json, save_csv = previous.sha, previous.save_json, previous.save_csv
committed = previous.committed
at_horizon = previous.prior.at_horizon


def sample(run_id: str, out: Path) -> None:
    """Freeze reviewer allocation and sample before reading new case coordinates."""
    commits = {p.stem: committed(p) for p in (S1, S2)}
    for p in (Path(__file__), ROOT/"analytics/football_analytics/review_srs.py", ROOT/"analytics/football_analytics/cover_ratio.py"):
        committed(p)
    pool = pd.read_csv(OLD/"review_pool.csv", dtype={"player_id": str, "opponent_id": str}).to_dict("records")
    if len(pool) != 1886 or sum(r["candidate_type"] == "multiple" for r in pool) != 120:
        raise ValueError("Frozen review pool changed")
    chosen = sample_reviews(pool)
    out.mkdir(parents=True, exist_ok=False)
    save_csv(out/"sampling_manifest.csv", chosen)
    aid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"cover-ratio-review:{run_id}"))
    save_csv(out/"review_template.csv", [{"analysis_id": aid, "revision": 1, "case_id": c["case_id"], "reviewer_id": w,
              "relation": "", "chosen_opponent_id": "", "possession": "", "notes": "", "evidence_time": ""}
             for c in chosen for w in assigned_reviewers(c)])
    old_cases = set(pd.read_csv(OLD/"sampling_manifest.csv").case_id)
    freeze = {"run_id": run_id, "analysis_id": aid, "revision": 1, "review_design": DESIGN,
              "status": "sampling_frozen_pending_commit", "created_at": datetime.now(timezone.utc).isoformat(),
              "protocol_commits": commits, "protocol_commit": commits[S1.stem], "case_count": 90, "pool_size": len(pool),
              "seed": SEED, "old_case_overlap": sum(c["case_id"] in old_cases for c in chosen),
              "prior_exposure": "Old 60 cases were public; no genuine mentor reviews reported at protocol freeze. Not adversarially blind.",
              "protocol_hashes": {str(p.relative_to(ROOT)): sha(p) for p in (S1, S2)},
              "pool_sha256": sha(OLD/"review_pool.csv"),
              "files": {p.name: sha(p) for p in out.glob("*.csv")}}
    save_json(out/"sampling_freeze.json", freeze)
    print(json.dumps({"cases": 90, "judgments": 120, "old_case_overlap": freeze["old_case_overlap"]}), flush=True)


def audit_metrica(matches: dict, out: Path) -> list[dict]:
    """Audit all frozen blocks without selecting cases by observed stability."""
    rows = []
    for r in pd.read_csv(OLD/"review_pool.csv", dtype={"player_id": str, "opponent_id": str}).to_dict("records"):
        loaded = matches[r["match_id"]]; game = loaded.game
        ids = [str(i) for i in game.player_ids]; teams = list(game.teams)
        j, k, anchor = ids.index(r["player_id"]), ids.index(r["opponent_id"]), int(r["frame_index"])
        frames = np.flatnonzero((game.period == int(r["period"])) & (game.timestamp >= r["start_time"]) & (game.timestamp < r["end_time"]))
        same = valid = switched = 0; failures = Counter()
        for f in frames:
            team = loaded.possession.team[f]
            if team != loaded.possession.team[anchor]:
                switched += 1
            if team is None or str(team) not in teams or team == teams[j]:
                failures["possession_not_defending"] += 1
                continue
            slots = np.flatnonzero(np.array(teams) == team)
            v = select_offball_pair(game.xy[f, j], game.ball[f], game.xy[f, slots], [ids[i] for i in slots])
            if v["selected_index"] is None:
                failures[v["reason"]] += 1
            else:
                valid += 1
                same += ids[slots[v["selected_index"]]] == r["opponent_id"]
        rows.append({"source": "Metrica", "match_id": r["match_id"], "case_id": r["case_id"], "state": r["state"],
                     "candidate_type": r["candidate_type"], "frames": len(frames), "valid_frames": valid, "same_frames": same,
                     "stable_all_frames": same/len(frames) if len(frames) else None,
                     "stable_eligible_frames": same/valid if valid else None, "possession_changed_frames": switched,
                     "mutual_nearest": mutual_nearest(game.xy[anchor], ids, teams, j, k),
                     "status": "ok" if len(frames) else "unavailable", "failures": json.dumps(failures, sort_keys=True)})
    save_csv(out/"offball_checks.csv", rows)
    summary = []
    df = pd.DataFrame(rows)
    for keys in (["match_id"], ["match_id", "state", "candidate_type"]):
        for values, group in df.groupby(keys, sort=True):
            values = values if isinstance(values, tuple) else (values,)
            summary.append({"source": "Metrica", **dict(zip(keys, values)), "case_count": len(group),
                            "stable_all_frames": float(group.same_frames.sum()/group.frames.sum()),
                            "mutual_nearest": float(group.mutual_nearest.mean()),
                            "mutual_comparable": int(group.mutual_nearest.notna().sum()),
                            "status": "ok" if len(group) >= 20 else "insufficient"})
    save_csv(out/"offball_checks_summary.csv", summary)
    return summary


def audit_skillcorner(out: Path) -> list[dict]:
    """Read only approved ten-game native engagements, including all failure reasons."""
    rows, summaries = [], []
    for mid in previous.prior.previous.legacy.SKILLCORNER_IDS:
        root = ROOT/"data/downloads/skillcorner"/mid
        paths = [root/f"{mid}_{name}" for name in ("dynamic_events.csv", "match.json", "tracking_extrapolated.jsonl")]
        if not all(p.exists() for p in paths):
            summaries.append({"source": "SkillCorner", "match_id": mid, "status": "missing_file"})
            continue
        events = pd.read_csv(paths[0]); events = events[events.event_type == "on_ball_engagement"]
        wanted = set(events.frame_start.astype(int))
        frames = {}
        with paths[2].open() as stream:
            for line in stream:
                frame = json.loads(line)
                if frame["frame"] in wanted:
                    if frame["frame"] in frames:
                        raise ValueError("Duplicate provider frame")
                    frames[frame["frame"]] = frame
        meta = json.loads(paths[1].read_text())
        teams = {str(p["id"]): str(p["team_id"]) for p in meta["players"]}
        current = [{"source": "SkillCorner", "match_id": mid, **engagement_check(e, frames.get(int(e["frame_start"])), teams)}
                   for e in events.to_dict("records")]
        rows.extend(current)
        for mode in ("all_comparable", "target_detected"):
            valid = [r for r in current if r["status"] == "ok" and (mode == "all_comparable" or r["target_detected"] is True)]
            summaries.append({"source": "SkillCorner", "match_id": mid, "subset": mode,
                              "events": len(current), "comparable": len(valid),
                              "agreement": sum(r["agreement"] for r in valid)/len(valid) if valid else None,
                              "status": "ok" if len(valid) >= 20 else "insufficient",
                              "failures": json.dumps(Counter(r["reason"] for r in current if r["status"] != "ok"), sort_keys=True)})
        print(f"S1 SkillCorner {mid}: {len(current)} engagements", flush=True)
    save_csv(out/"engagement_checks.csv", rows); save_csv(out/"engagement_summary.csv", summaries)
    return summaries


def null_fit(data: dict, train_ids: list[str], held: dict, horizons: tuple[int, ...], label: str,
             out: Path, cells: list[dict], audit: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    """Build fold-excluded training residuals and a full-training held-out null."""
    tr = skn.concatenate_strong_samples([data[k]["sample"] for k in train_ids])
    y = np.concatenate([data[k]["truth"] for k in train_ids]); signs = np.concatenate([data[k]["signs"] for k in train_ids])
    matches = np.concatenate([np.full(data[k]["sample"].size, k) for k in train_ids])
    periods = np.concatenate([data[k]["periods"] for k in train_ids])
    held_predictions = []
    for j in horizons:
        model = fit_intercept_null(at_horizon(tr, y, j), signs)
        pred = predict_intercept_null(at_horizon(held["sample"], held["truth"], j), held["signs"], model)
        held_predictions.append(pred)
        save_json(out/"models"/f"{label}_null_{j}.json", model)
        cells.extend(previous.cell_rows(model, {"stage": label, "component": "full_null", "horizon": HORIZONS[j]}))

    def fit_predict(keep: np.ndarray, validation: np.ndarray, fold: str) -> np.ndarray:
        """Never admit a residual-label half into its baseline fit or scaling."""
        predictions = []
        for j in horizons:
            model = fit_intercept_null(at_horizon(skn.subset_strong_samples(tr, keep), y[keep], j), signs[keep])
            p = predict_intercept_null(at_horizon(skn.subset_strong_samples(tr, validation), y[validation], j), signs[validation], model)
            predictions.append(p)
            cells.extend(previous.cell_rows(model, {"stage": label, "component": "crossfit_null", "inner_half": fold, "horizon": HORIZONS[j]}))
        train_halves = sorted({f"{m}|{p}" for m, p in zip(matches[keep], periods[keep])})
        if fold in train_halves:
            raise ValueError("Residual half leaked into training")
        audit.append({"stage": label, "residual_half": fold, "training_halves": "+".join(train_halves),
                      "training_rows": int(keep.sum()), "residual_rows": int(validation.sum())})
        return np.stack(predictions, axis=1)

    oof = cross_fit(matches, periods, "leave_half_out", fit_predict, (tr.size, len(horizons), 2))
    return y[:, horizons]-oof, np.stack(held_predictions, axis=1)


def evaluate_s2(matches: dict, data: dict, out: Path) -> None:
    """Evaluate a single changed feature with genuinely nested whole-game selection."""
    features = {}
    for mid, d in data.items():
        loaded = matches[mid]; game = loaded.game; p = d["sample"].phase2
        blocks = []
        for f, j, group in zip(p.frame_indices, p.player_indices, p.groups):
            team = game.team_mask(game.teams[j])
            blocks.append(ratio_features(game.xy[f, j], loaded.velocity[f, j], group, game.xy[f, team],
                          game.xy[f, ~team], game.ball[f], loaded.context.goal_sides[(game.teams[j], int(game.period[f]))]))
        features[mid] = np.array(blocks)
        np.testing.assert_allclose(features[mid][:, RATIOS.index(.62)], p.phase2_features[:, 1:], atol=1e-12, rtol=0)
        print(f"S2 FEATURES {mid} {len(blocks)}", flush=True)
    results, selections, chosen_rows, cells, audit = [], [], [], [], []
    for test_id, held in data.items():
        train_ids = sorted(set(data)-{test_id}); losses = {r: [] for r in RATIOS}
        for valid_id in train_ids:
            inner_ids = [m for m in train_ids if m != valid_id]
            residual, pred_null = null_fit(data, inner_ids, data[valid_id], (2,), f"{test_id}_inner_{valid_id}", out, cells, audit)
            tr = data[inner_ids[0]]["sample"].phase2; vp = data[valid_id]["sample"].phase2
            labels = np.full(len(tr.positions), inner_ids[0])
            for rindex, ratio in enumerate(RATIOS):
                model = fit_temporal_model(features[inner_ids[0]][:, rindex], residual, tr.groups, tr.states, labels, "linear", horizons=(1.,))
                correction, _ = predict_temporal_model(features[valid_id][:, rindex], vp.groups, vp.states, model)
                loss = float(np.mean(np.sum((pred_null+correction-data[valid_id]["truth"][:, 2:3])**2, axis=2)))
                if not np.isfinite(loss):
                    raise ValueError("Nonfinite inner loss")
                losses[ratio].append(loss)
                selections.append({"outer_test": test_id, "inner_train": inner_ids[0], "inner_validation": valid_id,
                                   "lambda": ratio, "horizon_seconds": 3, "split": "outer_training_inner_validation", "mse_m2": loss})
                cells.extend(previous.cell_rows(model, {"stage": "inner_correction", "outer_test": test_id, "inner_validation": valid_id, "lambda": ratio, "horizon": 3}))
        selected = select_ratio(losses)
        chosen_rows.append({"test_match": test_id, "selected_lambda": selected, "train_matches": "+".join(train_ids),
                            "selection_split": "outer_training_only", "selection_horizon_seconds": 3})
        print(f"S2 SELECT {test_id}: lambda={selected}", flush=True)
        residual, baseline = null_fit(data, train_ids, held, (0, 1, 2), f"{test_id}_outer", out, cells, audit)
        train = skn.concatenate_strong_samples([data[k]["sample"] for k in train_ids]).phase2
        labels = np.concatenate([np.full(data[k]["sample"].size, k) for k in train_ids])
        predictions = {}; vp = held["sample"].phase2
        for name, ratio in (("fixed", .62), ("learned", selected)):
            f = np.concatenate([features[k][:, RATIOS.index(ratio)] for k in train_ids])
            model = fit_independent(f, residual, train.groups, train.states, labels)
            correction, status = predict_independent(features[test_id][:, RATIOS.index(ratio)], vp.groups, vp.states, model)
            if name == "fixed":
                frozen = json.loads((OLD/"models"/f"{test_id}_leave_half_out_per_horizon.json").read_text())
                reference = predict_independent(vp.phase2_features[:, 1:], vp.groups, vp.states, frozen)[0]
                np.testing.assert_allclose(correction, reference, atol=1e-9, rtol=0)
            model.update(cover_ratio=ratio, residual_fit="leave_half_out", train_matches=train_ids, test_match=test_id,
                         fallback_counts=dict(Counter(status.reshape(-1))))
            save_json(out/"models"/f"{test_id}_{name}.json", model)
            for j, sub in enumerate(model["models"]):
                cells.extend(previous.cell_rows(sub, {"stage": "outer_correction", "outer_test": test_id, "model": name, "lambda": ratio, "horizon": HORIZONS[j]}))
            predictions[name] = baseline+correction
        for name, comparator, base, pred in (("fixed", "vs_K_gs_b", baseline, predictions["fixed"]),
                                            ("learned", "vs_K_gs_b", baseline, predictions["learned"]),
                                            ("learned", "vs_fixed", predictions["fixed"], predictions["learned"])):
            for j, h in enumerate(HORIZONS):
                for state in ("all", *DEFENSIVE_STATES):
                    row = previous.previous.metric(matches[test_id], held["sample"], held["truth"][:, j], base[:, j], pred[:, j], state, h, comparator)
                    # The bootstrap implementation is reused with the frozen S2 seed.
                    results.append(row | {"model": name, "residual_mode": "leave_half_out", "lambda": selected if name == "learned" else .62})
        for name, rows in (("evaluation", results), ("inner_selection", selections), ("selected_parameters", chosen_rows), ("fit_cells", cells), ("crossfit_audit", audit)):
            save_csv(out/f"{name}.csv", rows)


def evaluate(run_id: str, out: Path) -> None:
    """Verify immutable sampling/code, then run real-data checks and append outputs."""
    freeze = json.loads((out/"sampling_freeze.json").read_text())
    sample_commit = committed(out/"sampling_freeze.json")
    for name, value in freeze["files"].items():
        committed(out/name)
        if sha(out/name) != value:
            raise ValueError("Sampling changed")
    for filename, value in freeze["protocol_hashes"].items():
        committed(ROOT/filename)
        if sha(ROOT/filename) != value:
            raise ValueError("Protocol changed")
    if sha(OLD/"review_pool.csv") != freeze["pool_sha256"]:
        raise ValueError("Pool changed")
    if (out/"execution_freeze.json").exists():
        raise ValueError("Run already executed; use a new ID")
    for folder in ("models", "figures", "cases"):
        (out/folder).mkdir()
    code = [Path(__file__), ROOT/"scripts/summarize_cover_ratio.py"]
    code += [p for p in (ROOT/"analytics/football_analytics").glob("*.py")]
    code += [ROOT/"scripts"/n for n in ("run_residual_diagnostics.py", "run_temporal_response.py", "run_target_diagnostics.py", "run_target_dynamics.py", "evaluate_strong_kinematic_null.py")]
    for p in code:
        committed(p)
    inputs = [p for p in (ROOT/"data/downloads/metrica").rglob("*") if p.is_file() and p.suffix in (".csv", ".xml", ".json", ".txt")]
    for mid in previous.prior.previous.legacy.SKILLCORNER_IDS:
        inputs += [p for p in (ROOT/"data/downloads/skillcorner"/mid).glob("*") if p.is_file() and p.suffix in (".csv", ".json", ".jsonl")]
    manifest = freeze | {"status": "running", "kind": "cover_ratio", "sampling_commit": sample_commit,
              "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in code},
              "input_hashes": {str(p.relative_to(ROOT)): sha(p) for p in inputs},
              "scientific_gate_passed": False, "default_model_changed": False, "nature": "exploratory"}
    save_json(out/"execution_freeze.json", manifest); save_json(out/"manifest.json", manifest)
    try:
        save_json(out/"precision_budget.json", precision_budget(1886, 90))
        print("LOAD Metrica", flush=True)
        matches = previous.prior.previous.legacy._load_source("Metrica", previous.prior.previous.legacy.StrongKinematicNullConfig())
        checks = audit_metrica(matches, out)
        engagements = audit_skillcorner(out)
        previous.export_cases(matches, out, freeze)
        selected = {c["case_id"]: c for c in pd.read_csv(out/"sampling_manifest.csv").to_dict("records")}
        for path in (out/"cases").glob("*.json"):
            value = json.loads(path.read_text()); value.update(protocol_id=S1.stem, **{k: selected[value["case_id"]][k] for k in ("primary_reviewer", "double_review")})
            save_json(path, value)
        data, _ = previous.load_samples(matches, out)
        previous.previous.SEED = SEED
        evaluate_s2(matches, data, out)
        from summarize_cover_ratio import finish
        finish(out, manifest, checks, engagements)
        print(f"COMPLETED {out}", flush=True)
    except Exception as exc:
        manifest.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        save_json(out/"manifest.json", manifest)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=("sample", "evaluate"))
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_id):
        parser.error("Invalid run ID")
    (sample if args.phase == "sample" else evaluate)(args.run_id, ROOT/"outputs/residual_diagnostics"/args.run_id)
