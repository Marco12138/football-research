"""Freeze external fixtures, diagnose original probabilities, then test untouched matches."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"analytics"), str(ROOT/"scripts")]
from football_analytics import event_geometry as eg, event_geometry_fit as ef, rare_action as ra, team_style as ts
from build_event_geometry import case_payload, read_match, sha
from build_team_style import save_csv, save_json
from download_event_geometry import get

OLD = ROOT/"outputs/event_geometry"/eg.RUN
OUT = ROOT/"outputs/rare_action"/ra.RUN
CACHE = ROOT/"data/downloads/rare_action"/ts.SOURCE_COMMIT
PROTO = ROOT/"docs/preregistration/2026-10-19-rare-action-audit.md"


def read_rows() -> list[dict]:
    """Verify and reuse the immutable original population."""
    frozen = json.loads((OLD/"sample_freeze.json").read_text())
    if sha(OLD/"samples.json.gz") != frozen["samples_sha256"]:
        raise ValueError("Original sample bytes changed")
    rows = json.loads(gzip.decompress((OLD/"samples.json.gz").read_bytes()))
    if eg.row_hash(rows) != frozen["paired_row_sha256"]:
        raise ValueError("Original paired rows changed")
    return rows


def verified(relative: str) -> tuple[bytes, dict]:
    """Download exact fixed-commit blobs; no fallback to a newer provider version."""
    tree = json.loads((ROOT/"data/downloads/event_geometry"/ts.SOURCE_COMMIT/"tree.json").read_text())
    entry = next(r for r in tree["tree"] if r["path"] == relative)
    target = CACHE/relative
    if target.exists(): raw = target.read_bytes()
    else:
        raw = get(f"https://raw.githubusercontent.com/statsbomb/open-data/{ts.SOURCE_COMMIT}/{relative}")
        target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(raw)
    blob = hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    if blob != entry["sha"]: raise ValueError("Pinned blob mismatch: "+relative)
    return raw, {"path": relative, "sha256": hashlib.sha256(raw).hexdigest(), "git_blob": blob}


def freeze() -> None:
    """Record selection without inspecting any new match events or outcomes."""
    OUT.mkdir(parents=True, exist_ok=False)
    shutil.copy2(PROTO, OUT/"protocol.md")
    used: dict[str, list[str]] = {}; hashes = {}
    for root in (ROOT/"outputs", ROOT/"docs"):
        for p in sorted(root.rglob("*")):
            if not p.is_file() or OUT in p.parents or p.suffix not in {".csv", ".json", ".md"}:
                continue
            if p.stat().st_size > 30_000_000: continue
            text = p.read_text(errors="replace")
            ids = set(re.findall(r"\b\d{7}\b", text))
            if ids:
                rel = str(p.relative_to(ROOT)); hashes[rel] = sha(p)
                for mid in ids: used.setdefault(mid, []).append(rel)
    for p in (ROOT/"data/downloads").rglob("*"):
        if p.is_file() and ("events" in str(p).lower() or "three-sixty" in str(p).lower()):
            for mid in re.findall(r"\b\d{7}\b", str(p.relative_to(ROOT))):
                used.setdefault(mid, []).append(str(p.relative_to(ROOT)))
    raw, source = verified("data/matches/55/282.json")
    fixtures = json.loads(raw)
    tree = json.loads((ROOT/"data/downloads/event_geometry"/ts.SOURCE_COMMIT/"tree.json").read_text())
    available = {r["path"] for r in tree["tree"]}
    selection = []; inventory = []
    for m in sorted(fixtures, key=lambda m: (m["match_date"], m["kick_off"], m["match_id"])):
        mid = str(m["match_id"])
        status = "previously_referenced" if mid in used else "available"
        if any(f"data/{kind}/{mid}.json" not in available for kind in ("events", "three-sixty")):
            status = "missing_paired_files"
        if status == "available" and len(selection) < 10:
            selection.append(m); status = "locked"
        inventory.append({"match_id": mid, "date": m["match_date"], "home": m["home_team"]["home_team_name"],
            "away": m["away_team"]["away_team_name"], "status": status,
            "previous_references": used.get(mid, [])})
    save_csv(OUT/"external_inventory.csv", inventory)
    save_json(OUT/"selection_freeze.json", {"run_id": ra.RUN, "created": datetime.now(timezone.utc).isoformat(),
        "protocol_commit": "2555464", "protocol_sha256": sha(PROTO), "source_commit": ts.SOURCE_COMMIT,
        "matches": selection, "fixture_source": source, "registry_source_hashes": hashes,
        "external_events_loaded": False, "diagnostic_results_computed": False,
        "old_row_hash": eg.row_hash(read_rows()), "seed": ra.SEED,
        "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), ROOT/"analytics/football_analytics/rare_action.py"]}})
    print(json.dumps({"locked": [m["match_id"] for m in selection], "excluded": sum(r["status"] == "previously_referenced" for r in inventory)}, ensure_ascii=False), flush=True)


def original_diagnostic(rows: list[dict]) -> tuple[dict, list[dict]]:
    """Audit labels and frozen out-of-fold scores, with no test-driven relabeling."""
    p = pd.read_csv(OLD/"predictions.csv"); p = p[p.scheme.eq("leave_match_out")]
    prediction = {r["event_id"]: {k: json.loads(r[k]) for k in ("frequency", *eg.ARMS)} for r in p.to_dict("records")}
    audits, subtype = [], {}; all_targets = Counter(); represented = Counter(); failed_outcomes = Counter()
    for mid in sorted({r["match_id"] for r in rows}):
        raw, _, match = read_match(mid); events = {e["id"]: e for e in raw}
        for e in raw:
            if e.get("period") in {1, 2} and e["type"]["name"] in {"Shot", "Dribble"}: all_targets[e["type"]["name"]] += 1
        for r in (r for r in rows if r["match_id"] == mid):
            if r["label"] != "shot_or_dribble": continue
            e = events[r["target_id"]]; anchor = events[r["event_id"]]; kind = e["type"]["name"]
            checks = {"raw_type": kind in {"Shot", "Dribble"}, "same_player": e["player"]["id"] == r["player_id"],
                "same_possession": e["possession"] == r["possession_id"], "same_period": e["period"] == r["period"],
                "lead_valid": .2 <= ts.native_seconds(e)-r["seconds"] <= 5}
            subtype[r["event_id"]] = kind; represented[kind] += 1
            outcome = e.get(kind.lower(), {}).get("outcome", {}).get("name")
            failed_outcomes[f"{kind}:{outcome}"] += 1
            scores = prediction[r["event_id"]]["events_geometry"]
            audits.append({"match_id": mid, "event_id": r["event_id"], "target_id": r["target_id"], "subtype": kind,
                "raw_outcome": outcome, "receipt_outcome": anchor.get("ball_receipt", {}).get("outcome", {}).get("name"),
                "lead_seconds": r["lead_seconds"], "checks_passed": all(checks.values()), **checks,
                "predicted_class": eg.CLASSES[int(np.argmax(scores))], "rare_probability": scores[2]})
    save_csv(OUT/"label_audit.csv", audits)
    y = np.asarray([eg.CLASSES.index(r["label"]) for r in rows]); diagnostics = []
    for arm in eg.ARMS:
        probability = np.asarray([prediction[r["event_id"]][arm] for r in rows])
        adjusted = np.empty_like(probability)
        for mid in sorted({r["match_id"] for r in rows}):
            ix = np.array([r["match_id"] == mid for r in rows])
            adjusted[ix] = ra.adjust_prior(probability[ix], ra.training_prior([r for r in rows if r["match_id"] != mid]))
        for mode, scores in (("original_argmax", probability), ("training_prior_adjusted", adjusted)):
            diagnostics.append({"population": "original_oof_pooled", "arm": arm, "mode": mode, **ra.diagnostics(y, scores)})
    models = json.loads((OLD/"fitted_models.json").read_text()); training = []
    for model in models:
        if model["scheme"] != "leave_match_out" or model["arm"] != "events_geometry": continue
        train = [r for r in rows if r["match_id"] in model["training_matches"]]
        scores = ra.from_metadata(model, train)
        training.append({"fold": model["fold"], "population": "training_in_sample", **ra.diagnostics(np.array([eg.CLASSES.index(r["label"]) for r in train]), scores)})
    save_csv(OUT/"decision_diagnostics.csv", diagnostics); save_csv(OUT/"training_diagnostics.csv", training)
    subtypes = []
    for kind in ("Shot", "Dribble"):
        rr = [r for r in audits if r["subtype"] == kind]
        subtypes.append({"type": kind, "all_raw_actions_31_matches": all_targets[kind], "represented": len(rr),
            "correct": sum(r["predicted_class"] == "shot_or_dribble" for r in rr),
            "confusion": dict(Counter(r["predicted_class"] for r in rr)),
            "median_lead_seconds": float(np.median([r["lead_seconds"] for r in rr])),
            "mean_rare_probability": float(np.mean([r["rare_probability"] for r in rr]))})
    cases = ra.select_cases(rows, {k: np.array(v["events_geometry"]) for k, v in prediction.items()}, subtype)
    (OUT/"cases").mkdir()
    rowmap = {r["event_id"]: r for r in rows}
    for c in cases:
        sample = rowmap[c["event_id"]]; pred = prediction[c["event_id"]]
        k = eg.CLASSES.index(sample["label"])
        pred["paired_improvement"] = -np.log(max(pred["events"][k], 1e-15))+np.log(max(pred["events_geometry"][k], 1e-15))
        value = case_payload(sample, pred, "diagnostic")
        value["run_id"] = ra.RUN; value["reveal"]["diagnostic_group"] = c["group"]
        save_json(OUT/"cases"/(c["event_id"]+".json"), value)
        c.update(player=value["origin"]["player"], match=f"{value['home']} vs {value['away']}", timestamp=value["origin"]["timestamp"],
                 source="original_oof", review_status="pending")
    return {"subtypes": subtypes, "raw_checks_failed": sum(not r["checks_passed"] for r in audits),
        "raw_outcomes": dict(failed_outcomes), "decisions": diagnostics,
        "training_mean": {k: float(np.mean([r[k] for r in training if r[k] is not None])) for k in
            ("rare_recall", "rare_auc", "rare_average_precision", "rare_mean_probability")}}, cases


def external(rows: list[dict], locked: list[dict]) -> tuple[dict, list[dict]]:
    """Fit only old matches, freeze coefficients, and score each locked fixture once."""
    fitted, model_meta, selection = {}, [], []
    for arm, names in eg.ARMS.items():
        c, records = ef.choose(rows, names, eg.BridgeConfig())
        model, metadata = ef.fit(rows, names, c); fitted[arm] = model
        model_meta.append({"arm": arm, **metadata}); selection += [{"arm": arm, **r} for r in records]
    save_json(OUT/"external_models_frozen.json", {"created": datetime.now(timezone.utc).isoformat(),
        "training_row_hash": eg.row_hash(rows), "models": model_meta, "external_scores_computed": False})
    save_csv(OUT/"external_inner_selection.csv", selection)
    prior = ra.training_prior(rows); evaluation = []; quality = []; sources = []; predictions = []; cases = []
    complete_matches = 0
    for match in locked:
        mid = match["match_id"]; print(f"EXTERNAL {mid}", flush=True)
        try:
            raw, a = verified(f"data/events/{mid}.json"); snap, b = verified(f"data/three-sixty/{mid}.json")
            sources += [a, b]; raw, snap = json.loads(raw), json.loads(snap)
            test, audit, q = eg.extract_match(raw, snap, match, eg.BridgeConfig(), reference_team=match["home_team"]["home_team_name"])
            quality.append(q); save_csv(OUT/f"audit_{mid}.csv", audit)
            if not test:
                evaluation.append({"match_id": mid, "status": "unscorable", "arm": "all", "n": 0}); continue
            complete_matches += 1
            save_json(OUT/f"rows_{mid}.json", test)
            y = np.array([eg.CLASSES.index(r["label"]) for r in test]); scores = {"frequency": np.tile(prior, (len(test), 1))}
            for arm, names in eg.ARMS.items(): scores[arm] = ef.probabilities(fitted[arm], test, names)
            for arm, prob in scores.items():
                evaluation.append({"match_id": mid, "status": "completed", "arm": arm,
                    "paired_row_hash": eg.row_hash(test), **ra.diagnostics(y, prob)})
            for i, r in enumerate(test):
                predictions.append({"match_id": mid, "event_id": r["event_id"], "label": r["label"],
                    **{arm: p[i].tolist() for arm, p in scores.items()}})
            if complete_matches <= 2:
                misses = [i for i, r in enumerate(test) if r["label"] == "shot_or_dribble" and scores["events_geometry"][i].argmax() != 2]
                if misses:
                    i = misses[0]; r = test[i]; normalized, _ = ts.normalize(raw, match, reference_team=match["home_team"]["home_team_name"])
                    frames = {f["event_uuid"]: f for f in snap}; chain = []
                    for e in normalized:
                        if e["period"] != r["period"] or e["seconds"] is None or not r["seconds"]-2 <= e["seconds"] <= r["seconds"]+5: continue
                        f = frames.get(e["event_id"])
                        snapshot = None if not f else {"source": "StatsBomb360", "is_interpolated": False, "visible_area": f.get("visible_area"),
                            "players": [{"location": p["location"], "actor": p.get("actor", False), "teammate": p.get("teammate", False),
                                "keeper": p.get("keeper", False), "name": e["player"] if p.get("actor") else None} for p in f["freeze_frame"]]}
                        chain.append({k: e[k] for k in ("event_id", "index", "period", "seconds", "timestamp", "type", "team", "player", "start", "end", "outcome")} | {"snapshot": snapshot})
                    anchor = next(e for e in chain if e["event_id"] == r["event_id"])
                    payload = {"case_id": r["event_id"], "group": "diagnostic", "match_id": mid, "date": match["match_date"],
                        "home": match["home_team"]["home_team_name"], "away": match["away_team"]["away_team_name"], "run_id": ra.RUN,
                        "version": eg.VERSION, "features": r["features"], "input_sha256": r["input_sha256"],
                        "origin": anchor | {"end": None, "outcome": None}, "prediction": {a: p[i].tolist() for a, p in scores.items()},
                        "reveal": {"label": r["label"], "target_id": r["target_id"], "target_outcome": r["target_outcome"], "chain": chain,
                            "diagnostic_group": "external_miss", "paired_improvement": float(-np.log(scores["events"][i, 2])+np.log(scores["events_geometry"][i, 2]))}}
                    save_json(OUT/"cases"/(r["event_id"]+".json"), payload)
                    cases.append({"event_id": r["event_id"], "match_id": mid, "group": "external_miss", "source": "external_transfer", "review_status": "pending",
                        "player": r["player"], "timestamp": r["timestamp"], "match": f"{payload['home']} vs {payload['away']}"})
        except (ValueError, RuntimeError, OSError, StopIteration) as exc:
            quality.append({"match_id": mid, "status": "failed", "error": str(exc)})
            evaluation.append({"match_id": mid, "status": "failed", "arm": "all", "error": str(exc)})
    save_csv(OUT/"external_evaluation.csv", evaluation); save_csv(OUT/"external_alignment.csv", quality)
    save_csv(OUT/"external_predictions.csv", predictions); save_json(OUT/"external_source_hashes.json", sources)
    aggregate = []
    for arm in ("frequency", *eg.ARMS):
        rr = [r for r in evaluation if r["arm"] == arm and r["status"] == "completed"]
        pp = [r for r in predictions]
        if not rr: continue
        pooled = ra.diagnostics(np.array([eg.CLASSES.index(r["label"]) for r in pp]), np.array([r[arm] for r in pp]))
        aggregate.append({"arm": arm, "matches": len(rr), "n": sum(r["n"] for r in rr),
            **{k: float(np.mean([r[k] for r in rr])) for k in ("log_loss", "brier", "macro_f1")}, "pooled": pooled})
    by = {(r["match_id"], r["arm"]): r for r in evaluation if r["status"] == "completed"}
    diffs = [by[(m, "events")]["log_loss"]-by[(m, "events_geometry")]["log_loss"] for m, a in by if a == "events"]
    return {"locked_matches": len(locked), "completed_matches": complete_matches, "scores": aggregate,
        "comparison": eg.bootstrap_difference(diffs, eg.BridgeConfig(seed=ra.SEED)) if diffs else None,
        "folds": evaluation, "alignment": quality, "competition": "Men's Euro 2024", "training_competition": "Bundesliga 2023/24"}, cases


def run() -> None:
    """Append diagnostic artifacts; never overwrite an already started experiment."""
    selection = json.loads((OUT/"selection_freeze.json").read_text())
    if sha(PROTO) != selection["protocol_sha256"]: raise ValueError("Protocol changed after selection")
    with (OUT/"execution_freeze.json").open("x") as f:
        json.dump({"started": datetime.now(timezone.utc).isoformat(), "selection_sha256": sha(OUT/"selection_freeze.json"),
            "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), ROOT/"analytics/football_analytics/rare_action.py", ROOT/"analytics/football_analytics/team_style.py", ROOT/"analytics/football_analytics/event_geometry.py"]}}, f, indent=2)
    rows = read_rows(); old, cases = original_diagnostic(rows)
    ext, external_cases = external(rows, selection["matches"]); cases += external_cases
    save_csv(OUT/"case_manifest.csv", cases)
    save_json(OUT/"summary.json", {"run_id": ra.RUN, "version": eg.VERSION, "class_order": eg.CLASSES,
        "class_names": dict(zip(eg.CLASSES, eg.LABELS)), "original": old, "external": ext, "cases": cases,
        "source_commit": ts.SOURCE_COMMIT, "analysis_nature": "exploratory_diagnostic_and_locked_external_transfer", "default_changed": False})
    save_json(OUT/"manifest.json", {"run_id": ra.RUN, "status": "completed", "files": {
        str(p.relative_to(OUT)): sha(p) for p in sorted(OUT.rglob("*")) if p.is_file() and p.name != "manifest.json"},
        "private_records": False, "default_model_changed": False})
    print(json.dumps({"original": old, "external": ext}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("stage", choices=["freeze", "run"])
    args = parser.parse_args(); freeze() if args.stage == "freeze" else run()
