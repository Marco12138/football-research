"""Audit paired external-drive PFF files into an append-only, local-only batch."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
from football_analytics.pff_audit import MATCH_IDS, scan_match, sha256


def save_json(path: Path, obj: object) -> None:
    """Write strict JSON as generated local evidence."""
    path.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2)+"\n")


def table(path: Path, rows: list[dict]) -> None:
    """Serialize heterogeneous audit rows without silently dropping failed records."""
    columns = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()})


def overview(result: dict) -> dict:
    """Summarize measurement denominators explicitly, rather than claiming complete observation."""
    counts, metrics, rows = result["counts"], result["metrics"], result["alignment"]
    frames = counts.get("frames", 0)
    visibility = result["visibility"]
    player_entries = sum(visibility.values())
    return {"match_id": result["metadata"]["match_id"],
            "home": " / ".join(result["metadata"]["teams"].get("home", [])),
            "away": " / ".join(result["metadata"]["teams"].get("away", [])),
            "frames": frames, "events": len(rows),
            "clock_near_events": sum(r["status"] == "clock_near" for r in rows),
            "clock_near_fraction": sum(r["status"] == "clock_near" for r in rows)/len(rows),
            "event_game_id_match_fraction": sum(r.get("game_id_matches") is True for r in rows)/len(rows),
            "median_dt_s": metrics["dt_seconds"]["median"],
            "max_gap_s": metrics["dt_seconds"]["max"],
            "coordinate_players_median": metrics["valid_player_count"]["median"],
            "visible_players_median": metrics["visible_player_count"]["median"],
            "visible_player_entry_fraction": visibility.get("VISIBLE", 0)/player_entries if player_entries else None,
            "estimated_player_entry_fraction": visibility.get("ESTIMATED", 0)/player_entries if player_entries else None,
            "ball_visible_frame_fraction": counts.get("ball_visible_frames", 0)/frames if frames else None,
            "frames_without_player_coordinates": counts.get("frames_no_player_coordinates", 0),
            "continuous_segments": len(result["continuous_segments"]),
            "continuous_seconds": sum(s["duration_seconds"] for s in result["continuous_segments"]),
            "visible_player_runs_ge_1s": len(result["visible_runs"]),
            "longest_visible_player_run_s": max((s["duration_seconds"] for s in result["visible_runs"]), default=0),
            "raw_smoothed_player_median_m": metrics["raw_smooth_player_delta_m"]["median"],
            "raw_smoothed_player_p95_m": metrics["raw_smooth_player_delta_m"]["p95"],
            "raw_smoothed_visible_median_m": metrics.get("raw_smooth_VISIBLE_delta_m", {}).get("median"),
            "raw_smoothed_ball_median_m": metrics.get("raw_smooth_ball_delta_m", {}).get("median"),
            "raw_player_increment_warnings": counts.get("player_increment_warnings", 0),
            "ambiguous_identity_keys": result["metadata"]["ambiguous_roster_keys"],
            "unmapped_identity_keys": len(result["unmapped_tracking_keys"]),
            "candidate_clips": len(result["candidates"]),
            "strict_quality_clips_in_first12": sum(c["status"] == "quality_candidate" for c in result["candidates"]),
            "causal_prediction_admission": result["causal_prediction_admission"]}


def report(output: Path, summaries: list[dict], candidates: list[dict], clips: list[dict], manifest: dict) -> None:
    """Publish local descriptive findings with source evidence and failed admission gates."""
    lines = ["# PFF 13 场事件与广播追踪：本地可用性审计", "",
             f"批次：`{output.name}`；性质：探索性数据审计；未训练、未上传、未改旧模型。", "",
             "## 结论口径", "",
             "存在连续视频时间索引不等于全员被连续观测。VISIBLE/ESTIMATED 是供应商状态，VISIBLE 也不是无噪声真值。",
             "当前只放行分质量层的局部回看与描述性几何审计；平滑/重建的因果性未知，尚不放行严格因果预测评价。",
             "事件与追踪同源，最近帧和坐标匹配只能验证内部一致性，不能代替同步视频的独立触球核验。", "",
             "## 逐场清点", "",
             "| ID | 比赛 | 帧数 | 事件时钟近邻 | 可见人数中位 | EST占球员条目 | 球可见帧 | 原始/平滑中位差(m) | 严格片段/12候选 |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s in summaries:
        lines.append(f"| {s['match_id']} | {s['home']} - {s['away']} | {s['frames']:,} | {s['clock_near_events']}/{s['events']} | {s['visible_players_median']:g} | {s['estimated_player_entry_fraction']:.1%} | {s['ball_visible_frame_fraction']:.1%} | {s['raw_smoothed_player_median_m']:.3f} | {s['strict_quality_clips_in_first12']}/{s['candidate_clips']} |")
    statuses = Counter(c["status"] for c in candidates)
    lines += ["", "## 时间、身份与坐标", "",
              "- 时间：eventTime 与 videoTimeMs/1000 同为视频秒；使用原始小数，限制同半场，50ms 近邻。periodGameClockTime 与 possession 内 gameClock 不是可任意替换的时钟。",
              "- 原生间隔逐场计算，见 match_summary.csv；不是硬编码10Hz或25Hz。continuous_segments.csv 保留每次时钟/帧缺口；visible_player_runs.csv 只列>=1秒片段，短段总数保留在各场 audit.json。",
              "- 身份：队伍侧+号码映射事件中的playerId，歧义/缺失不猜测。此映射供离线清点与标注，尚未作为在线可用特征。名字不是空间近邻身份推断。",
              "- 坐标保持供应商原值，以 pitchLength/pitchWidth 画中心坐标球场。方向元数据保存在各场审计；不根据未来球员位置估计朝向。完整追踪坐标轴的独立规格仍需提供方确认。",
              "- 原始/平滑差为同帧同ID的欧氏差，包含供应商算法修正而不只是测量噪声；看不出平滑窗口是否用未来。原始列本身也可能已处理。不能先平滑留出目标再评价误差。",
              "- 12m/s球员、40m/s球相邻坐标增量是警告阈值，不是物理速度证明；未裁剪坐标。球不吸附到脚下，多个球候选不强选。", "",
              "## 固定规则片段", "", f"全部候选状态：`{dict(statuses)}`。未按传球成功或模型效果挑选；质量失败均留在 candidate_audit.csv。", ""]
    for c in clips:
        a, roles = c["assessment"], c["assessment"].get("roles", {})
        lines.append(f"- **{c['case_id']}**：{c['metadata']['teams']}，视频 {c['event_time']:.3f}s，{len(c['frames'])}帧；{a['status']}；固定角色 {roles}；边界 {a.get('reasons', [])}。")
    lines += ["", "打开 `viewer.html` 可查看原始/平滑位置、固定无球队友与对手轨迹。实线仅连接连续VISIBLE点；估计点空心，跨缺口断线。没有同步视频，不据此证明真实盯防。", "",
              "## 下一步可检验问题", "",
              "在独立核实的短连续可见片段内，传球前后固定无球队友与固定防守者的相对距离如何变化？线路邻近与后续实际传球是否一致？先人工判读，不把最近对手等同盯防者，不把线路邻近当作封堵成功。",
              "图论可描述当帧接应连接及瓶颈；运动学可描述固定身份的历史位移及相对接近。两者目前都不能证明意图、心理原因或最优选择。",
              "若进入预测，须先确认供应商原始与平滑坐标的因果性，另行冻结准入/场景/按比赛留出方案；相对强运动学基线比较，保留失败片段，不把本轮筛选追认为确认性证据。", "",
              "## 尚缺资料", "", "1. 连续追踪格式/坐标轴和过滤器说明，平滑是否双侧、速度计算方法、身份误标与切镜处理。",
              "2. 同步视频或可合法访问的片段，核实球跳点、触球时刻和固定身份。",
              "3. 允许科研分析/展示/衍生片段公开的具体授权；v2.5文档标有PFFA proprietary，当前不推定开放许可。",
              "4. 经过人工复核的局部关系标签。本轮未自动填入任何人工评价。", "",
              "## 复现与产物", "", "```sh", f"python3.13 scripts/audit_pff_local_data.py --run-id <new-run-id>", "```", "",
              "match_summary.csv / alignment.csv / continuous_segments.csv / visible_player_runs.csv / identity.csv / raw_smoothed.csv / candidate_audit.csv / clip_manifest.csv / matches/*.json / clips/*.json / figures/*.png / viewer.html / manifest.json。",
              "原始文件仍在外置盘；副本只包含本地审计和少量片段。源文件前后哈希一致性见 manifest.json。协议与代码哈希一起记录。", "",
              "来源：PFF FC Event Data Specification v2.5，第3、34–36页。版本归档不合并；事件顶层文件与Tracking v4.1.0的实际时间/坐标一致性在此逐场核验。"]
    (output / "report.md").write_text("\n".join(lines)+"\n")


def main() -> None:
    """Run the immutable local audit and generate only local, non-model evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--event-dir", type=Path, default=Path("/Volumes/SANDISK ELE/Event Data"))
    parser.add_argument("--tracking-dir", type=Path, default=Path("/Volumes/SANDISK ELE/Tracking Data"))
    args = parser.parse_args()
    if Path(args.run_id).name != args.run_id: raise ValueError("run-id must be a directory name")
    output = ROOT / "outputs/pff_local_audit" / args.run_id
    output.mkdir(parents=True, exist_ok=False)
    for name in ("matches", "clips", "figures"): (output / name).mkdir()
    protocol = ROOT / "docs/preregistration/2026-10-21-pff-local-admission-v1.md"
    shutil.copyfile(protocol, output / "protocol.md")
    code = [Path(__file__), ROOT / "analytics/football_analytics/pff_audit.py", ROOT / "scripts/pff_audit_viewer.html", ROOT / "scripts/render_pff_audit.py"]
    source_files = [p for mid in MATCH_IDS for p in (args.event_dir / f"{mid}.json", args.tracking_dir / f"{mid}.jsonl.bz2")]
    spec = args.event_dir / "PFF FC Event Data Specification v2.5.pdf"
    manifest = {"run_id": args.run_id, "started_utc": datetime.now(timezone.utc).isoformat(), "status": "running",
                "analysis_type": "exploratory_local_data_admission_no_training", "protocol_sha256": sha256(protocol),
                "code_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in code},
                "spec_sha256": sha256(spec), "match_ids": MATCH_IDS, "sources": [],
                "top_level_event_files": len(list(args.event_dir.glob("[0-9]*.json"))),
                "event_archive_counts": {p.name: len(list(p.glob("[0-9]*.json"))) for p in args.event_dir.iterdir() if p.is_dir()}}
    for path in source_files:
        manifest["sources"].append({"path": str(path), "size": path.stat().st_size, "sha256_before": sha256(path)})
    save_json(output / "manifest.json", manifest)
    summaries, alignments, segments, visible, identity, differences, candidates, possible_clips = [], [], [], [], [], [], [], []
    for mid in MATCH_IDS:
        print(f"{datetime.now().isoformat()} scanning {mid}", flush=True)
        result, clips = scan_match(args.event_dir / f"{mid}.json", args.tracking_dir / f"{mid}.jsonl.bz2")
        save_json(output / "matches" / f"{mid}.json", result)
        summaries.append(overview(result))
        alignments.extend(result["alignment"])
        segments.extend({"match_id": mid} | r for r in result["continuous_segments"])
        visible.extend({"match_id": mid} | r for r in result["visible_runs"])
        identity.extend({"match_id": mid} | r for r in result["roster"])
        differences.extend({"match_id": mid, "quantity": key} | value for key, value in result["metrics"].items())
        candidates.extend(result["candidates"])
        for c in clips:
            c["case_id"] = f"pff-{mid}-{c['event_row']}"
            possible_clips.append(c)
        table(output / "match_summary.csv", summaries)
        print(json.dumps(summaries[-1], ensure_ascii=False), flush=True)
    selected = []
    for mid in MATCH_IDS:
        local = [c for c in possible_clips if int(c["match_id"]) == mid]
        if local and len(selected) < 3: selected.append(local[0])
    boundary = next((c for c in possible_clips if c["assessment"]["status"] == "boundary_case" and c["case_id"] not in {s["case_id"] for s in selected}), None)
    if boundary: selected.append(boundary)
    for c in selected: save_json(output / "clips" / (c["case_id"]+".json"), c)
    for name, rows in (("alignment", alignments), ("continuous_segments", segments), ("visible_player_runs", visible),
                       ("identity", identity), ("raw_smoothed", differences), ("candidate_audit", candidates),
                       ("clip_manifest", [{k:v for k,v in c.items() if k not in ("frames", "metadata")} for c in selected])):
        table(output / (name+".csv"), rows)
    for source in manifest["sources"]:
        source["sha256_after"] = sha256(Path(source["path"]))
        source["unchanged"] = source["sha256_before"] == source["sha256_after"]
    manifest.update(status="completed", finished_utc=datetime.now(timezone.utc).isoformat(),
                    source_files_unchanged=all(s["unchanged"] for s in manifest["sources"]), selected_cases=[c["case_id"] for c in selected])
    if not manifest["source_files_unchanged"]: raise RuntimeError("Source changed during audit; results quarantined")
    save_json(output / "manifest.json", manifest)
    report(output, summaries, candidates, selected, manifest)
    from render_pff_audit import render
    render(output, summaries, selected)
    print(f"Completed local audit: {output}", flush=True)


if __name__ == "__main__":
    main()
