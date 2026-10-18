"""Audit first, freeze rows, then evaluate paired event/geometry models offline."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"analytics"), str(ROOT/"scripts")]
from football_analytics import event_geometry as eg, team_style as ts
from build_team_style import save_csv, save_json

OUT = ROOT/"outputs/event_geometry"/eg.RUN
PROTO = ROOT/"docs/preregistration/2026-10-18-event-geometry-v1.md"
CACHE = ROOT/"data/downloads/event_geometry"/ts.SOURCE_COMMIT
OLD = ROOT/"data/downloads/team_style"/ts.SOURCE_COMMIT


def sha(path: Path) -> str:
    """Stream file hashes without loading large tracking files twice in memory."""
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_match(mid: int) -> tuple[list, list, dict]:
    """Reuse immutable original events and exact compressed native 360 snapshots."""
    match = next(m for m in json.loads((OLD/"matches/9/281.json").read_text()) if m["match_id"] == mid)
    return (json.loads((OLD/f"events/{mid}.json").read_text()),
            json.loads(gzip.decompress((CACHE/f"{mid}.json.gz").read_bytes())), match)


def inventory() -> tuple[list[dict], dict]:
    """Separate directly paired events, prior audited tracking and position-less data."""
    rows, hashes = [], {}
    previous = pd.read_csv(ROOT/"outputs/event_tracking_alignment/summary.csv").to_dict("records")
    for r in previous:
        directory = ROOT/"data/downloads/metrica"/r["game_id"]
        files = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix in {".csv", ".json", ".txt", ".xml"})
        for path in files:
            hashes[str(path.relative_to(ROOT))] = sha(path)
        rows.append({"source": "Metrica", "match_id": r["game_id"], "data_mode": "continuous_tracking", "files": len(files),
                     "events": int(r["event_count"]), "alignment_basis": "existing_offline_actor_ball_audit_not_prediction_input",
                     "historical_alignment_rate": r["match_rate"], "experiment_status": "separate_protocol_required",
                     "reason": "匿名球队且事件定义不同；旧对齐候选含双侧信息，不用于本轮起点特征。"})
    clock = ROOT/"outputs/skillcorner_clock_audit/20260922-clock-semantics-v1"
    audit = pd.read_csv(clock/"event_clock_summary.csv")
    for mid, group in audit[audit.event_subtype.eq("all")].groupby("match_id"):
        directory = ROOT/"data/downloads/skillcorner"/str(mid)
        files = [directory/f"{mid}_{suffix}" for suffix in ("match.json", "dynamic_events.csv", "phases_of_play.csv", "tracking_extrapolated.jsonl")]
        for path in files:
            hashes[str(path.relative_to(ROOT))] = sha(path)
        rows.append({"source": "SkillCorner", "match_id": str(mid), "data_mode": "continuous_tracking_with_reconstructed_positions", "files": len(files),
                     "events": int(group.events.sum()), "alignment_basis": "existing_engagement_start_semantics_audit",
                     "historical_alignment_rate": float(group.engagement_start_matches.sum()/group.events.sum()),
                     "experiment_status": "separate_protocol_required", "reason": "on-ball engagement不是StatsBomb接球标签；有事件时钟语义及检测/重建边界。"})
    rows.append({"source": "IMPECT", "match_id": "306 matches", "events": 939200, "data_mode": "events_only",
                 "experiment_status": "no_full_position_data", "reason": "有压力代理字段，但没有完整事件时刻球员位置；不填补几何。"})
    for path in sorted((ROOT/"data/downloads/statsbomb").glob("*/*/events.json")):
        if "bundesliga-2023-24" not in str(path):
            es = json.loads(path.read_text()); fp = path.parent/"three-sixty.json"
            fs = json.loads(fp.read_text()) if fp.exists() else []
            ids = {e["id"] for e in es}; joined = sum(f["event_uuid"] in ids for f in fs)
            hashes[str(path.relative_to(ROOT))] = sha(path)
            if fp.exists(): hashes[str(fp.relative_to(ROOT))] = sha(fp)
            rows.append({"source": "StatsBomb_other_competition", "match_id": path.parent.name, "events": len(es),
                         "snapshots": len(fs), "joined": joined, "data_mode": "event_snapshot",
                         "experiment_status": "out_of_frozen_population", "reason": "只清点，不在看过结果后跨赛事扩样。"})
    for path in [ROOT/"outputs/event_tracking_alignment/summary.csv", clock/"event_clock_summary.csv", clock/"manifest.json"]:
        hashes[str(path.relative_to(ROOT))] = sha(path)
    return rows, hashes


def audit() -> None:
    """Freeze definitions before complete screening; no model is fitted here."""
    OUT.mkdir(parents=True, exist_ok=False)
    code = [Path(__file__), ROOT/"analytics/football_analytics/event_geometry.py", ROOT/"analytics/football_analytics/team_style.py"]
    save_json(OUT/"execution_freeze.json", {"run_id": eg.RUN, "started": datetime.now(timezone.utc).isoformat(),
        "protocol_commit": "2bc0acd", "amendment_commit": "9c92239", "protocol_sha256": sha(PROTO), "config": eg.asdict(eg.BridgeConfig()),
        "code": {str(p.relative_to(ROOT)): sha(p) for p in code}, "source_commit": ts.SOURCE_COMMIT,
        "analysis_nature": "exploratory_existing_matches", "models_fitted": False})
    shutil.copy2(PROTO, OUT/"protocol.md")
    shutil.copy2(ROOT/"docs/preregistration/2026-10-18-event-geometry-v1a-audit.md", OUT/"amendment.md")
    receipt = json.loads((CACHE/"receipt.json").read_text()); matches = json.loads((OLD/"matches/9/281.json").read_text())
    receipts = {r["match_id"]: r for r in receipt["matches"]}
    allrows, exclusions, quality, uuid_issues = [], [], [], []
    for match in sorted(matches, key=lambda m: (m["match_date"], m["match_id"])):
        mid = match["match_id"]; raw, frames, _ = read_match(mid)
        if sha(OLD/f"events/{mid}.json") != receipts[mid]["events_sha256"]:
            raise ValueError("Source changed after download audit")
        if hashlib.sha256(gzip.decompress((CACHE/f"{mid}.json.gz").read_bytes())).hexdigest() != receipts[mid]["three_sixty_sha256"]:
            raise ValueError("360 changed after download audit")
        sample, issues, q = eg.extract_match(raw, frames, match, eg.BridgeConfig())
        event_ids = {e["id"] for e in raw}
        uuid_issues += [{"match_id": mid, "event_uuid": f["event_uuid"], "reason": "orphan_uuid"} for f in frames if f["event_uuid"] not in event_ids]
        allrows += sample; exclusions += issues; quality.append(q)
        print(f"AUDIT {mid}: {q.get('scorable', 0)} / {q['raw_receipts']} receipts", flush=True)
    other, hashes = inventory()
    sources = {"statsbomb_receipt": receipt, "local_audit_input_hashes": hashes}
    save_json(OUT/"source_hashes.json", sources)
    save_csv(OUT/"inventory.csv", quality+other); save_csv(OUT/"alignment.csv", quality)
    save_csv(OUT/"candidate_audit.csv", exclusions)
    save_csv(OUT/"uuid_issues.csv", uuid_issues)
    gate = eg.eligibility(allrows, quality, eg.BridgeConfig()); save_json(OUT/"eligibility.json", gate)
    (OUT/"samples.json.gz").write_bytes(gzip.compress(json.dumps(allrows, ensure_ascii=False, allow_nan=False).encode(), mtime=0))
    reps = eg.representative_cases(allrows, eg.BridgeConfig().seed); save_csv(OUT/"representative_cases.csv", reps)
    save_json(OUT/"sample_freeze.json", {"paired_row_sha256": eg.row_hash(allrows), "samples_sha256": sha(OUT/"samples.json.gz"),
        "representative_sha256": sha(OUT/"representative_cases.csv"), "eligibility": gate,
        "sources_sha256": sha(OUT/"source_hashes.json"),
        "chronological_matches": [m["match_id"] for m in sorted(matches, key=lambda m: (m["match_date"], m["match_id"]))],
        "created": datetime.now(timezone.utc).isoformat()})
    print(json.dumps(gate, ensure_ascii=False), flush=True)


def calibration(predictions: list[dict]) -> list[dict]:
    """Keep all ten fixed confidence bins, including empty bins."""
    output = []
    for scheme in ("leave_match_out", "forward_time"):
        rows = [r for r in predictions if r["scheme"] == scheme]
        for arm in ("frequency", *eg.ARMS):
            for k in range(10):
                rr = [r for r in rows if min(9, int(max(r[arm])*10)) == k]
                output.append({"scheme": scheme, "arm": arm, "bin_start": k/10, "bin_end": (k+1)/10, "n": len(rr),
                    "confidence": float(np.mean([max(r[arm]) for r in rr])) if rr else None,
                    "accuracy": float(np.mean([np.argmax(r[arm]) == eg.CLASSES.index(r["label"]) for r in rr])) if rr else None,
                    "status": "descriptive_row_weighted" if rr else "empty"})
    return output


def case_payload(sample: dict, prediction: dict, role: str) -> dict:
    """Package genuine event snapshots, separating origin from explicit future reveal."""
    raw, frames, match = read_match(sample["match_id"]); rows, _ = ts.normalize(raw, match)
    frame_map = {f["event_uuid"]: f for f in frames}
    selected = [r for r in rows if r["period"] == sample["period"] and r["seconds"] is not None
                and sample["seconds"]-2 <= r["seconds"] <= sample["seconds"]+5]
    chain = []
    for r in selected:
        f = frame_map.get(r["event_id"])
        snapshot = None
        if f:
            snapshot = {"source": "StatsBomb360", "is_interpolated": False, "visible_area": f.get("visible_area"),
                        "players": [{"location": p["location"], "actor": p.get("actor", False),
                            "teammate": p.get("teammate", False), "keeper": p.get("keeper", False),
                            "name": r["player"] if p.get("actor") else None} for p in f["freeze_frame"]]}
        chain.append({k: r[k] for k in ("event_id", "index", "period", "seconds", "timestamp", "type", "team", "player", "start", "end", "outcome")} | {"snapshot": snapshot})
    anchor = next(r for r in chain if r["event_id"] == sample["event_id"])
    return {"case_id": sample["event_id"], "group": role, "match_id": match["match_id"], "date": match["match_date"],
            "home": match["home_team"]["home_team_name"], "away": match["away_team"]["away_team_name"],
            "source": "StatsBomb Open Data", "source_commit": ts.SOURCE_COMMIT, "coordinate_system": "120x80_provider_units",
            "run_id": eg.RUN, "version": eg.VERSION, "input_sha256": sample["input_sha256"], "features": sample["features"],
            "origin": {**anchor, "end": None, "outcome": None},
            "prediction": {arm: prediction[arm] for arm in ("frequency", *eg.ARMS)},
            "reveal": {"label": sample["label"], "target_id": sample["target_id"], "target_outcome": sample["target_outcome"],
                       "paired_improvement": prediction["paired_improvement"], "chain": chain},
            "limitations": ["离散事件快照，不是连续tracking。", "大部分球员匿名，不能绘制连续跑动。",
                            "案例来自留出预测；极端组由结果选择，不能估计普遍有效率。"]}


def finish(result: dict, rows: list[dict], summary: dict) -> None:
    """Keep counterexamples, fold failures and all paired predictions in an additive run."""
    selected = pd.read_csv(OUT/"representative_cases.csv").to_dict("records")
    oof = [r for r in result["predictions"] if r["scheme"] == "leave_match_out"]
    used = {(r["match_id"], r["event_id"]) for r in selected}
    rowmap = {r["event_id"]: r for r in rows}; pmap = {r["event_id"]: r for r in oof}
    used_possessions = {(rowmap[e]["match_id"], rowmap[e]["period"], rowmap[e]["possession_id"]) for _, e in used}
    for role, reverse in (("geometry_helps", True), ("geometry_hurts", False)):
        seen_matches = set()
        candidates = sorted(oof, key=lambda r: ((-1 if reverse else 1)*r["paired_improvement"], r["match_id"], r["seconds"], r["event_id"]))
        for r in candidates:
            key = (r["match_id"], r["period"], r["possession_id"])
            if key in used_possessions or r["match_id"] in seen_matches:
                continue
            if reverse and r["paired_improvement"] <= 0 or not reverse and r["paired_improvement"] >= 0:
                continue
            selected.append({"event_id": r["event_id"], "match_id": r["match_id"], "group": role, "label": r["label"]})
            seen_matches.add(r["match_id"]); used_possessions.add(key)
            if len(seen_matches) == 4:
                break
    directory = OUT/"cases"; directory.mkdir()
    catalog = []
    for r in selected:
        eid = r["event_id"]
        if eid not in pmap:
            catalog.append(r | {"status": "missing_failed_fold"}); continue
        payload = case_payload(rowmap[eid], pmap[eid], r["group"])
        save_json(directory/(eid+".json"), payload)
        catalog.append(r | {"status": "ready", "player": rowmap[eid]["player"], "team": rowmap[eid]["team"],
                            "timestamp": rowmap[eid]["timestamp"], "period": rowmap[eid]["period"],
                            "difference": pmap[eid]["paired_improvement"], "match": f"{payload['home']} vs {payload['away']}"})
    save_csv(OUT/"case_manifest.csv", catalog)
    for name in ("evaluation", "inner_selection"):
        save_csv(OUT/(name+".csv"), result[name])
    save_csv(OUT/"predictions.csv", result["predictions"]); save_csv(OUT/"calibration.csv", calibration(result["predictions"]))
    save_json(OUT/"fitted_models.json", result["models"]); save_json(OUT/"failures.json", result["failures"])
    score = [{k:v for k,v in r.items() if k not in {"scoring_row_hash", "confusion"}} for r in result["evaluation"]]
    public = {"run_id": eg.RUN, "version": eg.VERSION, "source": "StatsBomb Open Data", "source_commit": ts.SOURCE_COMMIT,
        "eligibility": json.loads((OUT/"eligibility.json").read_text()), "inventory": pd.read_csv(OUT/"inventory.csv").replace({np.nan: None}).to_dict("records"),
        "class_names": dict(zip(eg.CLASSES, eg.LABELS)), "scores": summary["scores"], "contrasts": summary["contrasts"],
        "exploratory_support": summary["exploratory_support"], "failures": summary["failures"], "folds": score, "cases": catalog,
        "limitations": ["探索性接球后5秒下一明确动作，不是完整动作选择或最佳选择。", "未记录目标动作不等于等待；Carry作为中间过程。",
            "360只覆盖可见球员；镜头选择会影响样本及几何，E+可见性仅为诊断。", "相同34场勒沃库森赛事，不能推广至完整联赛或未见球队。",
            "整场留一并非未来赛季预测，另报前22场到后12场时间检查。", "没有把大样本事件补全为连续轨迹，也没有改旧模型。"]}
    save_json(OUT/"summary.json", public)
    lines = ["# 事件信息与局部几何：接球后动作探索", "", "Data: StatsBomb Open Data", "", "本轮比较同一批留出样本；不是模型互相认可，也不是球商评分。", "",
             f"可评分{public['eligibility']['samples']}例、{public['eligibility']['matches']}场。探索支持条件：{summary['exploratory_support']}。", "",
             "|划分|模型|等比赛log-loss|Brier|宏F1|", "|---|---|---:|---:|---:|"]
    lines += [f"|{r['scheme']}|{r['arm']}|{r['log_loss']:.6f}|{r['brier']:.6f}|{r['macro_f1']:.4f}|" for r in summary["scores"]]
    lines += ["", "差值定义为基线log-loss减几何臂；正值表示几何臂误差更小。"]
    lines += [f"- {r['scheme']}，相对{r['baseline']}：{r['difference']:.6f}，95%比赛配对区间{r['interval']}，正向{r['positive_matches']}/{r['matches']}场。" for r in summary["contrasts"]]
    lines += ["", "## 限制与失败", *["- "+s for s in public["limitations"]], f"- 失败折：{summary['failures']}。", "",
              "全部逐场结果、选参、预测和反例保留；本轮不进入生产决策模型，不把概率理解为决策质量。"]
    (OUT/"report.md").write_text("\n".join(lines)+"\n")
    save_json(OUT/"manifest.json", {"run_id": eg.RUN, "status": "completed", "protocol_commit": "2bc0acd", "files": {
        str(p.relative_to(OUT)): sha(p) for p in sorted(OUT.rglob("*")) if p.is_file() and p.name != "manifest.json"},
        "private_records": False, "raw_data_published": False, "default_model_changed": False})


def train() -> None:
    """Refuse training until a frozen, hash-checked audit passes the predefined gate."""
    from football_analytics.event_geometry_fit import evaluate, summarize
    freeze = json.loads((OUT/"sample_freeze.json").read_text())
    if not freeze["eligibility"]["passed"]:
        raise ValueError("Eligibility gate failed; no training authorized")
    if sha(OUT/"samples.json.gz") != freeze["samples_sha256"] or sha(OUT/"representative_cases.csv") != freeze["representative_sha256"]:
        raise ValueError("Frozen sample changed")
    if (OUT/"training_freeze.json").exists():
        raise FileExistsError("Training run already started; use an additive amendment/run")
    code = [Path(__file__), ROOT/"analytics/football_analytics/event_geometry.py", ROOT/"analytics/football_analytics/event_geometry_fit.py"]
    import sklearn
    save_json(OUT/"training_freeze.json", {"run_id": eg.RUN, "created": datetime.now(timezone.utc).isoformat(),
        "sample_freeze_sha256": sha(OUT/"sample_freeze.json"), "sklearn_version": sklearn.__version__,
        "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in code}})
    rows = json.loads(gzip.decompress((OUT/"samples.json.gz").read_bytes()))
    if eg.row_hash(rows) != freeze["paired_row_sha256"]:
        raise ValueError("Paired rows changed")
    result = evaluate(rows, eg.BridgeConfig(), lambda message: print(message, flush=True), freeze["chronological_matches"])
    finish(result, rows, summarize(result, eg.BridgeConfig()))
    print(json.dumps(summarize(result, eg.BridgeConfig()), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("stage", choices=["audit", "train"])
    args = parser.parse_args()
    audit() if args.stage == "audit" else train()
