"""Freeze then build an append-only, no-training lane evidence batch."""
from __future__ import annotations

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess

from football_analytics import lane_evidence as evidence

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"outputs/wide_pressure/20260928-wide-pressure-v1a"
PROTOCOL = "docs/preregistration/2026-10-21-lane-evidence-v1.md"


def sha(path: Path) -> str:
    """Hash exact immutable bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: object) -> None:
    """Write new strict public JSON without silently allowing NaN."""
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+"\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    """Keep all rows, with empty unavailable values and explicit status fields."""
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)


def build() -> None:
    """Refuse replacement; freeze the existing full case set before calculating readings."""
    out = ROOT/"outputs/structure_diagnostics"/evidence.RUN
    out.mkdir(parents=True, exist_ok=False)
    files = sorted((SOURCE/"cases").glob("*.json"))
    code = [PROTOCOL, "scripts/build_lane_evidence.py", "analytics/football_analytics/lane_evidence.py",
            "analytics/football_analytics/passing_structure.py"]
    freeze = {"run_id": evidence.RUN, "selection": "all_existing_24_cases_no_new_sampling", "seed": None,
              "nature": "exploratory_retrospective", "sources": {str(p.relative_to(ROOT)): sha(p) for p in files},
              "code_and_protocol": {p: sha(ROOT/p) for p in code}}
    write_json(out/"freeze.json", freeze)
    (out/"protocol.md").write_bytes((ROOT/PROTOCOL).read_bytes())
    legacy = {"status": "unverified", "claims_reused": False,
              "searched": ["local scripts/docs/analytics/prototype source text", "workspace filenames",
                           "all fetched Git history commit subjects", "referenced Random Algorithms thread (prior audit)"],
              "terms": ["Karger", "karger", "min-cut", "全局最小割", "100个真实"],
              "found": ["new passing-structure build script references the old claim only"],
              "missing": ["original executable script", "100-case identity/time manifest", "per-case results", "data/config/code hashes"],
              "conclusion": "Not found in accessible project evidence; not proof of nonexistence elsewhere."}
    write_json(out/"legacy_audit.json", legacy)
    cases, rows, reviews = [], [], []
    for path in files:
        case = json.loads(path.read_text()); packet = evidence.compare_case(case)
        cases.append({"case_id": case["case_id"], "match_id": case["match_id"], "timestamp": case["timestamp"],
                      "carrier_id": case["player_id"], "original_action": case["label"]["action"],
                      "label_status": case["label"]["label_status"], "comparison_sha256": packet["comparison_sha256"],
                      "comparisons": packet["comparisons"]})
        for r in packet["comparisons"]:
            flat = {"run_id": evidence.RUN, "source_run": case["run_id"], "case_id": case["case_id"],
                    "match_id": case["match_id"], "revision": case["revision"], "comparison_id": r["comparison_id"],
                    "comparison_sha256": packet["comparison_sha256"], "origin_time": case["timestamp"],
                    "event_id": r["event_id"], "event_time": r["event_time"], "receiver_id": r["receiver_id"],
                    "status": r["status"], "original_action": case["label"]["action"], "original_label_status": case["label"]["label_status"],
                    "possible_failed_pass": r.get("possible_failed_pass"), "outcome": r.get("outcome"),
                    "counterexample_candidate": r["counterexample_candidate"], "pre_action_lag_seconds": r.get("pre_action_lag_seconds")}
            for phase in ("origin", "pre_action"):
                reading = r.get(phase) or {}; lane = reading.get("lane") or {}
                flat[phase+"_status"] = reading.get("status")
                flat[phase+"_time"] = reading.get("timestamp")
                for key in ("length_m", "clearance_m", "receiver_clearance_m", "presser_clearance_m", "legacy_interior_clearance_m"):
                    flat[phase+"_"+key] = lane.get(key)
            rows.append(flat)
            reviews.append({k: flat[k] for k in ("run_id", "case_id", "match_id", "revision", "comparison_id", "comparison_sha256")} |
                           {"reviewer_id": "", "alignment_clear": "", "proximity_useful": "", "counterexample": "",
                            "evidence_time": "", "notes": "", "review_status": "pending"})
    counts = Counter(r["status"] for r in rows)
    summary = {"run_id": evidence.RUN, "source_run": "20260928-wide-pressure-v1a", "status": "completed",
               "case_count": len(cases), "match_count": len({c["match_id"] for c in cases}), "row_count": len(rows),
               "pass_evidence_count": sum(r["event_id"] is not None for r in rows), "status_counts": dict(counts),
               "counterexample_candidates": sum(r["counterexample_candidate"] for r in rows),
               "human_reviews": "pending_not_collected", "legacy_100_status": "unverified", "cases": cases,
               "prediction_accuracy": None, "scope": "existing_selected_clips_not_representative_match_sample"}
    write_json(out/"summary.json", summary)
    write_csv(out/"comparison.csv", rows); write_csv(out/"review_template.csv", reviews)
    for lang in ("zh", "en"):
        title = "线路邻近与传球记录：探索性对照" if lang == "zh" else "Lane proximity and recorded passes: exploratory comparison"
        body = (f"既有{len(cases)}例、3场Metrica，共{summary['pass_evidence_count']}条传球/可能失败传球证据；{len(rows)}行包含无传球占位。"
                f"传球前可比较{counts.get('comparable',0)}条；邻近但记录传出的候选反例{summary['counterexample_candidates']}条，全部待人工复核。\n\n"
                "严格前帧不晚借未来，最大容差0.08秒；原始标签冲突与失败保留。接球者只用于揭晓后的对应。邻近不等于封死，记录传球不证明成功或合理。"
                "这些既有片段无同步视频，不能估计总体效果或最佳传球准确率。旧100例未核实，缺脚本、清单和逐例结果。个人意见不公开。"
                if lang == "zh" else
                f"{len(cases)} existing clips from 3 Metrica games; {summary['pass_evidence_count']} pass/possible-failure records. {len(rows)} rows include explicit no-pass placeholders. "
                f"{counts.get('comparable',0)} pre-event readings are comparable; {summary['counterexample_candidates']} proximity-plus-recorded-pass counterexample candidates await human review.\n\n"
                "Readings use the strictly preceding native frame with at most0.08s lag. Ambiguous labels and failures remain. Future receiver identity is used only for retrospective matching. Proximity is not blockage; a recorded pass does not establish success or tactical quality. No synchronized video, representative sampling or accuracy claim. Earlier100-case results remain unverified. Private opinions are not published.")
        (out/("report.md" if lang == "zh" else "report.en.md")).write_text(f"# {title}\n\n{body}\n\n## Status / 状态\n\n"+"\n".join(f"- `{k}`: {v}" for k,v in sorted(counts.items()))+"\n\n## Next / 下一步\n\n[概念与推导 / Concepts](/research/models?chapter=passing-network) → [实际片段 / Clips](/research/passing-network) → review_template.csv\n")
    write_json(out/"manifest.json", {"status": "completed", "run_id": evidence.RUN,
        "private_reviews_published": False, "raw_inputs_published": False,
        "files": {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()}})
    print(json.dumps({k:v for k,v in summary.items() if k != "cases"}, ensure_ascii=False))


if __name__ == "__main__":
    build()
