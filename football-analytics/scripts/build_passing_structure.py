"""Freeze a descriptive 24-case inventory, then retain every native-frame graph diagnosis."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import passing_structure as graph

RUN = "20261021-passing-structure-v1"
SOURCE = "20260928-wide-pressure-v1a"
PROTOCOL = ROOT/"docs/preregistration/2026-10-21-passing-structure-v1.md"


def sha(path: Path) -> str:
    """Hash input bytes without opening or changing private stores."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: dict) -> None:
    """Create strict, append-only JSON artifacts."""
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def table(path: Path, rows: list[dict]) -> None:
    """Retain invalid states explicitly instead of filtering them from denominators."""
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def inputs() -> tuple[dict, list[dict]]:
    """Inventory the existing selection without inspecting graph metrics or future action outcomes."""
    source = ROOT/"outputs/wide_pressure"/SOURCE
    summary = json.loads((source/"summary.json").read_text())
    cases = sorted(summary["cases"], key=lambda c: (c["match_id"], c["period"], c["timestamp"], c["case_id"]))
    rows = [{k: c[k] for k in ("case_id", "match_id", "period", "timestamp", "player_id", "team")} |
            {"source_sha256": sha(source/"cases"/(c["case_id"]+".json"))} for c in cases]
    paths = [PROTOCOL, Path(graph.__file__), Path(__file__),
             ROOT/"analytics/football_analytics/pressing_dynamics.py", ROOT/"analytics/football_analytics/pressing_lanes.py"]
    return {"run_id": RUN, "source_run": SOURCE, "source": "Metrica", "selection": "all_existing_24_cases",
            "analysis_type": "exploratory_descriptive_no_accuracy", "seed": None, "sampling": "none",
            "parameters": graph.asdict(graph.CONFIG), "code_and_protocol": {str(p.relative_to(ROOT)): sha(p) for p in paths},
            "cases": rows, "prior_100_case_experiment": "unverified_missing_script_manifest_and_rows"}, rows


def build(freeze_only: bool = False) -> dict:
    """Require a separate pre-execution freeze and never replace a completed batch."""
    folder = ROOT/"outputs/structure_diagnostics"/RUN
    value, cases = inputs()
    if freeze_only:
        folder.mkdir(parents=True, exist_ok=False)
        write_json(folder/"freeze.json", value | {"frozen_at": datetime.now(timezone.utc).isoformat()})
        table(folder/"case_manifest.csv", cases)
        (folder/"protocol.md").write_bytes(PROTOCOL.read_bytes())
        return {"status": "frozen", "cases": len(cases)}
    frozen = json.loads((folder/"freeze.json").read_text()); frozen.pop("frozen_at")
    if value != frozen:
        raise ValueError("Frozen inputs/config/code differ; use a new run and explicit amendment")
    if (folder/"manifest.json").exists():
        raise ValueError("Completed batch is immutable")
    rows, case_rows = [], []
    for c in cases:
        case = json.loads((ROOT/"outputs/wide_pressure"/SOURCE/"cases"/(c["case_id"]+".json")).read_text())
        cache = {}
        case_frames = []
        for i in range(len(case["frames"])):
            r = graph.diagnostic_frame(case, i, cache=cache); s = r["structure"] or {}
            different = sum(l["legacy_interior_clearance_m"] is None or
                abs(l["clearance_m"]-l["legacy_interior_clearance_m"]) > 1e-9 for l in r["lanes"])
            row = {"case_id": c["case_id"], "match_id": c["match_id"], "frame_index": i, "timestamp": r["timestamp"],
                "status": r["status"], "team_count": r["quality"].get("team_count", 0),
                "opponent_count": r["quality"].get("opponent_count", 0), "radius_m": s.get("radius_m"),
                "components_at_20m": len(s.get("components", [])), "depth_m": s.get("depth_m"),
                "width_m": s.get("width_m"), "centroid_rms_m": s.get("centroid_rms_m"),
                "local_status": r["local_status"], "local_reason": r.get("local_reason"),
                "lane_count": len(r["lanes"]), "near_lane_count": sum(l["near_lane"] for l in r["lanes"]),
                "longer_than_20m": sum(l["length_m"] > 20 for l in r["lanes"]),
                "continuous_vs_legacy_differences": different, "history_status": r["history_status"],
                "input_sha256": r["input_sha256"]}
            rows.append(row); case_frames.append(row)
        radii = [r["radius_m"] for r in case_frames if r["radius_m"] is not None]
        case_rows.append({"case_id": c["case_id"], "match_id": c["match_id"], "native_frames": len(case_frames),
                          "median_radius_m": statistics.median(radii) if radii else None,
                          "local_ok_frames": sum(r["local_status"] == "ok" for r in case_frames),
                          "local_unavailable_frames": sum(r["local_status"] != "ok" for r in case_frames)})
    table(folder/"frame_metrics.csv", rows); table(folder/"case_summary.csv", case_rows)
    legacy = {"status": "unverified", "claimed_case_count": 100, "claimed_source": "SkillCorner",
              "search_scope": ["docs", "scripts", "analytics", "tests", "outputs", "prototype"],
              "search_terms": ["karger", "minimum cut", "min-cut", "最小割", "临界连通"],
              "missing": ["script", "100_case_manifest", "source_hashes", "per_case_outputs", "denominator_definitions"],
              "claim_percentages_republished": False, "replacement_with_current_batch": False}
    write_json(folder/"legacy_audit.json", legacy)
    summary = {"run_id": RUN, "source_run": SOURCE, "source": "Metrica", "status": "completed",
               "case_count": len(cases), "match_count": len({c["match_id"] for c in cases}), "frame_count": len(rows),
               "legacy_audit_status": "unverified", "model_training": False, "accuracy_claim": None,
               "local_status_counts": dict(Counter(r["local_reason"] or "ok" for r in rows)),
               "total_lane_frame_readings": sum(r["lane_count"] for r in rows),
               "long_lane_frame_readings": sum(r["longer_than_20m"] for r in rows),
               "continuous_vs_legacy_differences": sum(r["continuous_vs_legacy_differences"] for r in rows),
               "complete_team_frames": sum(r["team_count"] == 11 for r in rows), "cases": case_rows,
               "limitations": ["Previously viewed Metrica cases, not representative of a season",
                   "Native frames are not independent matches", "Keepers included; per-player roles unavailable",
                   "Missing nodes change the estimand", "Geometric proximity is not interception or pass probability",
                   "Provider smoothing and detection flags unknown; no synchronized video"]}
    write_json(folder/"summary.json", summary)
    for lang in ("zh", "en"):
        text = (f"# 接应结构诊断 v1\n\n批次 {RUN}；探索性描述，非预测。\n\n"
                f"24例、3场Metrica，全部{len(rows)}原生帧保留。局部状态：{summary['local_status_counts']}。\n\n"
                "旧100例SkillCorner实验缺脚本和逐例清单，百分比未核实；本批不是复现该实验。\n\n"
                "连通半径 r* = max(MST边长)，不是最佳传球或完整紧凑度。同时输出纵深、宽度、距质心RMS。门将包含，角色未知。20m仅是显示分组半径，长传不被删除。\n\n"
                "线路净空 c=||d-b-clip(((d-b)·(r-b))/||r-b||²,0,1)(r-b)||；1.5m/2m仅探索性邻近标记。历史变化为当前减过去约1s，缺口/身份/近球关系不连续则缺失。\n\n"
                f"线-帧读数{summary['total_lane_frame_readings']}；其中长度>20m为{summary['long_lane_frame_readings']}，新旧投影不同{summary['continuous_vs_legacy_differences']}。这些不是独立传球样本。\n\n"
                "失败、离球、歧义和缺失均在frame_metrics.csv保留。没有概率、最佳出球、因果逼抢或精度结论。未训练、未动旧模型、未使用SkillCorner/九场保留数据。个人意见不公开。\n\n下一步先取得旧100例产物，再做人工线路复核，不自动进入预测。\n"
                if lang == "zh" else
                f"# Passing structure diagnostic v1\n\nRun {RUN}. Exploratory description, not prediction.\n\n"
                f"All {len(rows)} native frames from 24 previously viewed cases / 3 Metrica matches retained. Local states: {summary['local_status_counts']}.\n\n"
                "The earlier 100-case SkillCorner claims remain unverified: script, case inventory and row-level artifacts are missing. This batch is not their replication.\n\n"
                "Connectivity radius r* = max(MST edge lengths). Also report team depth, width and centroid RMS radius. All roles included; no goalkeeper guessed. 20m controls display grouping only, never the passing candidate set.\n\n"
                "Clearance c=||d-b-clip(((d-b)·(r-b))/||r-b||²,0,1)(r-b)||. The 1.5m lane / 2m receiver thresholds are exploratory proximity markers, not interceptions. One-second differences require uninterrupted identity, clock and control eligibility.\n\n"
                f"Lane-frame readings: {summary['total_lane_frame_readings']}; longer than20m: {summary['long_lane_frame_readings']}; continuous-vs-interior projection differences: {summary['continuous_vs_legacy_differences']}. These are not independent passes.\n\n"
                "All failures are retained in frame_metrics.csv. Missing nodes alter the graph; provider smoothing and detection flags are unknown, with no synchronized video. No probabilities, optimal decisions or causal pressing effects are claimed. No training or old-model changes. Private reviews excluded.\n\nNext: recover the original100-case artifacts and review lane plausibility before any prediction study.\n")
        (folder/("report.md" if lang == "zh" else "report.en.md")).write_text(text, encoding="utf-8")
    write_json(folder/"manifest.json", {"status": "completed", "run_id": RUN, "analysis_type": "exploratory_descriptive",
        "raw_inputs_published": False, "private_reviews_published": False,
        "files": {p.name: sha(p) for p in sorted(folder.iterdir()) if p.is_file()}})
    return {k: v for k, v in summary.items() if k != "cases"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--freeze-only", action="store_true")
    print(json.dumps(build(parser.parse_args().freeze_only), ensure_ascii=False, indent=2))
