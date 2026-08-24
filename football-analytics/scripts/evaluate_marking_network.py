#!/usr/bin/env python3
"""Evaluate marking-network descriptions separately by tracking provider."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from football_analytics.config import (
    EventTrackingAlignmentConfig,
    MarkingNetworkConfig,
    MarkingValidationConfig,
)
from football_analytics.defensive_forces import (
    derive_causal_velocities,
    infer_position_groups,
    load_game_arrays,
)
from football_analytics.defensive_forces_phase2 import (
    infer_possession_event_first,
    load_metrica_events,
)
from football_analytics.defensive_forces_skillcorner import load_skillcorner_phase2_game
from football_analytics.event_tracking_alignment import audit_metrica_event_alignment
from football_analytics.marking_network import (
    aggregate_marking_snapshots,
    compute_marking_snapshot,
)
from football_analytics.marking_validation import (
    align_switches_to_events,
    build_cross_layer_preregistration,
    extract_primary_target_switches,
    summarize_construct_reviews,
    summarize_threshold_stability,
    summarize_visibility_normalization,
)


def evaluate_game(
    game,
    possession,
    *,
    source: str,
    require_observed: bool,
    config: MarkingNetworkConfig,
    sample_seconds: float,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Evaluate one game at a fixed descriptive sampling interval."""
    velocity = derive_causal_velocities(
        game.xy,
        game.timestamp,
        game.period,
        history_seconds=config.velocity_history_seconds,
        max_speed=config.max_player_speed,
    )
    step = max(1, int(round(sample_seconds * game.fps)))
    snapshots = []
    for frame_index in range(0, len(game.frame), step):
        team = possession.team[frame_index]
        if team not in {"Home", "Away"}:
            continue
        snapshots.append(
            compute_marking_snapshot(
                game,
                velocity,
                frame_index,
                str(team),
                config,
                require_observed=require_observed,
            )
        )
    aggregate = aggregate_marking_snapshots(
        snapshots,
        maximum_switch_gap_seconds=max(
            config.maximum_switch_gap_seconds, sample_seconds + 1e-6
        ),
    )
    edge_counts = [int(row["edge_count"]) for row in snapshots]
    visible_counts = [int(row["available_player_count"]) for row in snapshots]
    possible_pairs = [int(row["possible_pair_count"]) for row in snapshots]
    edge_densities = [float(row["edge_density"]) for row in snapshots if row.get("edge_density") is not None]
    summary = {
        "source": source,
        "game_id": game.game_id,
        "observed_only": require_observed,
        "sample_seconds": sample_seconds,
        "snapshot_count": len(snapshots),
        "mean_available_players": round(float(np.mean(visible_counts)), 4) if visible_counts else None,
        "mean_possible_pairs": round(float(np.mean(possible_pairs)), 6) if possible_pairs else None,
        "mean_edges_per_snapshot": round(float(np.mean(edge_counts)), 6) if edge_counts else None,
        "mean_edge_density": round(float(np.mean(edge_densities)), 8) if edge_densities else None,
        "pooled_edge_density": round(float(sum(edge_counts) / sum(possible_pairs)), 8) if sum(possible_pairs) else None,
        "snapshots_with_edge_rate": round(float(np.mean(np.asarray(edge_counts) > 0)), 6) if edge_counts else None,
        "angle_unavailable_pairs": int(sum(row["angle_unavailable_pair_count"] for row in snapshots)),
        "distinct_marking_pairs": len(aggregate["pair_metrics"]),
        "mean_normalized_entropy": round(
            float(np.mean([row["normalized_target_entropy"] for row in aggregate["player_metrics"]])), 6
        ) if aggregate["player_metrics"] else None,
        "total_primary_target_switches": int(sum(row["primary_target_switches"] for row in aggregate["player_metrics"])),
        "coordination_relation_count": len(aggregate["coordination"]),
    }
    players = [
        {"source": source, "game_id": game.game_id, **row}
        for row in aggregate["player_metrics"]
    ]
    return summary, players, snapshots


def build_review_candidates(
    game_id: str,
    snapshots: list[dict[str, Any]],
    alignment_rows: list[dict[str, Any]],
    *,
    limit: int = 4,
) -> list[dict[str, Any]]:
    """Select deterministic, visually reviewable event-linked proxy scenes."""
    candidates = []
    priorities = {"SET PIECE": 0, "SHOT": 1, "CHALLENGE": 2, "RECOVERY": 3, "PASS": 4}
    usable = [
        row for row in alignment_rows
        if row.get("alignment_status") in {"verified", "usable"}
        and row.get("refined_timestamp") is not None
        and str(row.get("event_type") or "") in priorities
    ]
    for event in sorted(
        usable,
        key=lambda row: (
            priorities[str(row.get("event_type"))],
            float(row.get("refined_timestamp") or 0.0),
            int(row.get("event_order") or 0),
        ),
    ):
        if not snapshots:
            break
        snapshot = min(
            snapshots,
            key=lambda row: (
                abs(float(row["timestamp"]) - float(event["refined_timestamp"])),
                str(row["frame_id"]),
            ),
        )
        delta = abs(float(snapshot["timestamp"]) - float(event["refined_timestamp"]))
        if delta > 0.55 or int(snapshot.get("edge_count", 0)) < 1:
            continue
        candidate_id = f"{game_id}:{event['event_order']}:{snapshot['frame_id']}"
        candidates.append({
            "candidate_id": candidate_id,
            "source": "Metrica",
            "game_id": game_id,
            "frame_id": snapshot["frame_id"],
            "timestamp": snapshot["timestamp"],
            "event_id": event["event_id"],
            "event_type": event["event_type"],
            "event_subtype": event.get("event_subtype"),
            "event_alignment_status": event["alignment_status"],
            "event_to_snapshot_delta_seconds": round(delta, 6),
            "visible_player_count": snapshot["available_player_count"],
            "possible_pair_count": snapshot["possible_pair_count"],
            "edge_count": snapshot["edge_count"],
            "edge_density": snapshot["edge_density"],
            "predicted_edges_json": json.dumps(snapshot["edges"], ensure_ascii=False),
            "recommended_question": "Do the proxy edges match the visible marking relationships?",
            "review_status": "pending",
            "feedback_binding_json": json.dumps({
                "review_context": "marking_construct_validity",
                "candidate_id": candidate_id,
                "event_id": event["event_id"],
                "predicted_edge_count": snapshot["edge_count"],
            }, ensure_ascii=False),
        })
        if len(candidates) >= limit:
            break
    return candidates


def load_games(project_root: Path):
    """Yield Metrica and SkillCorner games without pooling providers."""
    metrica_root = project_root / "data" / "downloads" / "metrica"
    for root in sorted(path for path in metrica_root.iterdir() if path.is_dir()):
        game = load_game_arrays(root)
        events = load_metrica_events(root)
        yield "Metrica", game, infer_possession_event_first(game, events), False
    skillcorner_root = project_root / "data" / "downloads" / "skillcorner"
    for root in sorted(path for path in skillcorner_root.iterdir() if path.is_dir()):
        required = root / f"{root.name}_tracking_extrapolated.jsonl"
        if not required.exists():
            continue
        game, _, _, possession, _ = load_skillcorner_phase2_game(root)
        yield "SkillCorner", game, possession, True


def render_report(report: dict[str, Any]) -> str:
    """Render a concise evidence-bounded Markdown report."""
    source_lines = []
    for source, summary in report["source_summary"].items():
        source_lines.append(
            f"- **{source}**：{summary['game_count']} 场，"
            f"每快照平均 {summary['mean_edges_per_snapshot']:.2f} 条代理边，"
            f"平均边密度 {summary['mean_edge_density']:.3%}，"
            f"有边快照占比 {summary['snapshots_with_edge_rate']:.1%}，"
            f"平均目标熵 {summary['mean_normalized_entropy']:.3f}。"
        )
    return "\n".join([
        "# 盯人网络研究层：分源描述与阈值敏感性",
        "",
        "## 研究定位",
        "",
        "本层把 Phase 2 的单人局部作用扩展为中观二分关系，再累积为协同、目标相似性和信息熵。它不替代位移预测模型。",
        "",
        "瞬时代理边定义为：防守者与进攻者距离不超过 R，双方速度均超过下限，且速度方向夹角不超过 Θ。默认 R=5m、Θ=30°。速度只使用当前及过去位置拟合。",
        "",
        "## 分源结果",
        "",
        "> **公开结果更正**：2.62 与 2.12 一类原始平均边数未经可见球员数量归一化，只能作来源内描述，不得用于跨来源战术比较。跨源展示必须同时报告归一化边密度；即使归一化后方向反转，也不得直接解释为真实战术差异。",
        "",
        *source_lines,
        "",
        "Metrica 与 SkillCorner 从未合并训练或汇总为单一结论。SkillCorner 仅使用 `is_detected=true` 的提供方观测点。",
        "",
        "## 可见性归一化",
        "",
        report["visibility_normalization"]["narrative"],
        "",
        "## 阈值敏感性",
        "",
        f"共运行 {len(report['sensitivity'])} 个来源/阈值组合。边数量随距离和角度阈值放宽而增加，属于定义的机械结果；研究价值在于球员排序和来源内结构是否保持，而非寻找最有利阈值。",
        "",
        report["threshold_stability_narrative"],
        "",
        "## 构念效度与事件对齐",
        "",
        report["construct_validity_narrative"],
        "",
        "人工复核通过标准预先固定为至少 12 条有效评价，且‘符合/部分符合’比例不低于 70%。若未通过，跨层分析继续阻断，并返回距离/方向阈值、低速排除和时间平滑逻辑复核；生成新的独立候选集后方可重新评价。",
        "",
        report["switch_alignment_narrative"],
        "",
        "## 跨层对应的预注册状态",
        "",
        f"- 状态：`{report['cross_layer_preregistration']['status']}`",
        f"- 主假设：{report['cross_layer_preregistration']['primary_hypothesis']}",
        "- 人工构念效度门槛通过前，不运行或报告 Phase 2 与盯防网络的确认性相关结果。",
        "",
        "## 方法边界",
        "",
        "- 盯防边是空间邻近与方向一致性的行为代理，不是教练指令、心理意图或真实战术因果。",
        "- 低速球员的方向不可稳定识别，因此相应近距离组合被明确排除并计数。",
        "- Metrica 球员身份为匿名通道；SkillCorner 广播重建存在视野与检测误差。",
        "- 当前没有逐帧人工盯防真值，因此只能报告描述稳定性和阈值敏感性，不能报告准确率。",
        "- 累积时长基于离散抽样间隔近似，不等同于完整25/10 fps逐帧人工标注。",
        "",
        "## 三级研究框架",
        "",
        "1. 微观：Phase 2 的持球人、对手、队友、球门侧、阵型与惯性作用代理。",
        "2. 中观：本模块的盯防边、目标切换和多人协同关系。",
        "3. 宏观：长期累积的目标分配相似性、协同结构和目标熵。",
        "",
    ])


def main() -> None:
    """Run source-isolated base and threshold-sensitivity evaluations."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--sample-seconds", type=float, default=1.0)
    parser.add_argument("--sensitivity-seconds", type=float, default=5.0)
    args = parser.parse_args()
    output = args.project_root / "outputs" / "marking_network"
    output.mkdir(parents=True, exist_ok=True)
    base = MarkingNetworkConfig()
    validation = MarkingValidationConfig()
    summaries: list[dict[str, Any]] = []
    player_rows: list[dict[str, Any]] = []
    sensitivity: list[dict[str, Any]] = []
    review_candidates: list[dict[str, Any]] = []
    switch_rows: list[dict[str, Any]] = []
    switch_summaries: list[dict[str, Any]] = []
    for source, game, possession, observed_only in load_games(args.project_root):
        summary, players, snapshots = evaluate_game(
            game,
            possession,
            source=source,
            require_observed=observed_only,
            config=base,
            sample_seconds=args.sample_seconds,
        )
        summaries.append(summary)
        player_rows.extend(players)
        if source == "Metrica":
            events = load_metrica_events(
                args.project_root / "data" / "downloads" / "metrica" / game.game_id
            )
            alignment = audit_metrica_event_alignment(
                game, events, EventTrackingAlignmentConfig()
            )
            review_candidates.extend(
                build_review_candidates(game.game_id, snapshots, alignment.rows)
            )
            switches = extract_primary_target_switches(
                snapshots,
                maximum_gap_seconds=max(
                    base.maximum_switch_gap_seconds, args.sample_seconds + 1e-6
                ),
            )
            aligned_switches, switch_summary = align_switches_to_events(
                switches, alignment.rows, validation
            )
            switch_rows.extend(
                {"source": source, "game_id": game.game_id, **row}
                for row in aligned_switches
            )
            switch_summaries.append(
                {"source": source, "game_id": game.game_id, **switch_summary}
            )
        for distance in base.distance_sensitivity_metres:
            for angle in base.angle_sensitivity_degrees:
                config = MarkingNetworkConfig(
                    distance_threshold_metres=distance,
                    angle_threshold_degrees=angle,
                )
                row, _, _ = evaluate_game(
                    game,
                    possession,
                    source=source,
                    require_observed=observed_only,
                    config=config,
                    sample_seconds=args.sensitivity_seconds,
                )
                sensitivity.append({
                    "source": source,
                    "game_id": game.game_id,
                    "distance_threshold_metres": distance,
                    "angle_threshold_degrees": angle,
                    **{key: row[key] for key in (
                        "snapshot_count", "mean_edges_per_snapshot", "mean_edge_density",
                        "snapshots_with_edge_rate", "mean_normalized_entropy"
                    )},
                })
    pd.DataFrame(summaries).to_csv(output / "match_summary.csv", index=False)
    pd.DataFrame(player_rows).to_csv(output / "player_metrics.csv", index=False)
    pd.DataFrame(sensitivity).to_csv(output / "sensitivity.csv", index=False)
    pd.DataFrame(review_candidates).to_csv(output / "construct_validity_candidates.csv", index=False)
    pd.DataFrame(switch_rows).to_csv(output / "target_switch_event_alignment.csv", index=False)
    pd.DataFrame(switch_summaries).to_csv(output / "target_switch_alignment_summary.csv", index=False)
    review_path = output / "construct_validity_reviews.csv"
    if not review_path.exists():
        pd.DataFrame(columns=[
            "candidate_id", "analysis_id", "revision", "reviewer", "rating", "notes", "reviewed_at"
        ]).to_csv(review_path, index=False)
    source_summary: dict[str, Any] = {}
    for source in sorted({row["source"] for row in summaries}):
        rows = [row for row in summaries if row["source"] == source]
        source_summary[source] = {
            "game_count": len(rows),
            "mean_edges_per_snapshot": float(np.mean([row["mean_edges_per_snapshot"] for row in rows])),
            "mean_edge_density": float(np.mean([row["mean_edge_density"] for row in rows])),
            "snapshots_with_edge_rate": float(np.mean([row["snapshots_with_edge_rate"] for row in rows])),
            "mean_normalized_entropy": float(np.mean([row["mean_normalized_entropy"] for row in rows if row["mean_normalized_entropy"] is not None])),
        }
    visibility = summarize_visibility_normalization(summaries)
    comparison = visibility["comparison"]
    if comparison.get("available"):
        visibility_narrative = (
            f"SkillCorner 相对 Metrica 的平均绝对边数差异为 "
            f"{comparison['raw_edge_relative_gap']:+.1%}；以当前快照下所有可能攻防配对数为分母后，"
            f"边密度差异为 {comparison['edge_density_relative_gap']:+.1%}。"
            + (
                "归一化后差异缩小，说明原始边数包含可见球员数量造成的机械性偏差。"
                if comparison.get("mechanical_visibility_bias_reduced")
                else "归一化后差异未缩小，不能用可见人数单独解释，仍需来源内验证。"
            )
        )
    else:
        visibility_narrative = "缺少可比的分源输出，未进行可见性归一化比较。"
    threshold_stability = summarize_threshold_stability(sensitivity, validation)
    threshold_bits = [
        f"{source}：排序门槛{'\u901a\u8fc7' if row['rank_stability_passed'] else '\u672a\u901a\u8fc7'}，"
        f"熵稳定性门槛{'\u901a\u8fc7' if row['entropy_stability_passed'] else '\u672a\u901a\u8fc7'}"
        for source, row in threshold_stability.items()
    ]
    reviews_df = pd.read_csv(review_path)
    reviews = reviews_df.replace({np.nan: None}).to_dict(orient="records")
    construct_review = summarize_construct_reviews(reviews, validation)
    cross_layer = build_cross_layer_preregistration(construct_review, validation)
    total_switches = sum(row["switch_count"] for row in switch_summaries)
    weighted_near = sum(
        row["switch_count"] * (row["observed_near_event_rate"] or 0.0)
        for row in switch_summaries
    )
    observed_near_rate = weighted_near / total_switches if total_switches else None
    report = {
        "schema_version": 2,
        "parameters": base.to_dict(),
        "validation_parameters": validation.to_dict(),
        "source_summary": source_summary,
        "matches": summaries,
        "sensitivity": sensitivity,
        "visibility_normalization": {
            **visibility,
            "narrative": visibility_narrative,
        },
        "threshold_stability": threshold_stability,
        "threshold_stability_narrative": "；".join(threshold_bits) + "。绝对边水平对阈值敏感属定义结果，不作稳定性通过依据。",
        "construct_validity": construct_review,
        "construct_validity_candidates": review_candidates,
        "construct_validity_narrative": (
            f"已生成 {len(review_candidates)} 个定位球、射门、对抗或球权恢复候选场景。"
            f"当前有效人工复核 {construct_review['eligible_review_count']} 条，"
            f"门槛状态为 `{construct_review['status']}`。未人工标注的候选不计为支持证据。"
        ),
        "target_switch_alignment": switch_summaries,
        "switch_alignment_narrative": (
            f"Metrica 三场共识别 {total_switches} 次主要目标切换；"
            + (f"其中 {observed_near_rate:.1%} 位于经对齐审计的比赛事件前后 {validation.event_alignment_window_seconds:.1f} 秒内。" if observed_near_rate is not None else "无可用切换样本。")
            + "该结果只检查时间对应，不表示事件导致目标切换。"
        ),
        "cross_layer_preregistration": cross_layer,
        "provenance": {
            "metrica": "provider tracking; stable anonymous shirt-number channels",
            "skillcorner": "provider broadcast reconstruction; is_detected=true positions only",
            "velocity": "causal trailing-window fit",
        },
        "limitations": [
            "No frame-level human marking labels are available.",
            "Edges are threshold-based behavioural proxies, not tactical intent or causal proof.",
            "Providers remain source-isolated.",
            "Cross-layer confirmatory analysis remains blocked until the human construct-validity gate passes.",
        ],
    }
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "report.md").write_text(render_report(report), encoding="utf-8")


if __name__ == "__main__":
    main()
