#!/usr/bin/env python3
"""Evaluate marking-network descriptions separately by tracking provider."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from football_analytics.config import MarkingNetworkConfig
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
from football_analytics.marking_network import (
    aggregate_marking_snapshots,
    compute_marking_snapshot,
)


def evaluate_game(
    game,
    possession,
    *,
    source: str,
    require_observed: bool,
    config: MarkingNetworkConfig,
    sample_seconds: float,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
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
    summary = {
        "source": source,
        "game_id": game.game_id,
        "observed_only": require_observed,
        "sample_seconds": sample_seconds,
        "snapshot_count": len(snapshots),
        "mean_available_players": round(float(np.mean(visible_counts)), 4) if visible_counts else None,
        "mean_edges_per_snapshot": round(float(np.mean(edge_counts)), 6) if edge_counts else None,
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
    return summary, players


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
        *source_lines,
        "",
        "Metrica 与 SkillCorner 从未合并训练或汇总为单一结论。SkillCorner 仅使用 `is_detected=true` 的提供方观测点。",
        "",
        "## 阈值敏感性",
        "",
        f"共运行 {len(report['sensitivity'])} 个来源/阈值组合。边数量随距离和角度阈值放宽而增加，属于定义的机械结果；研究价值在于球员排序和来源内结构是否保持，而非寻找最有利阈值。",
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
    summaries: list[dict[str, Any]] = []
    player_rows: list[dict[str, Any]] = []
    sensitivity: list[dict[str, Any]] = []
    for source, game, possession, observed_only in load_games(args.project_root):
        summary, players = evaluate_game(
            game,
            possession,
            source=source,
            require_observed=observed_only,
            config=base,
            sample_seconds=args.sample_seconds,
        )
        summaries.append(summary)
        player_rows.extend(players)
        for distance in base.distance_sensitivity_metres:
            for angle in base.angle_sensitivity_degrees:
                config = MarkingNetworkConfig(
                    distance_threshold_metres=distance,
                    angle_threshold_degrees=angle,
                )
                row, _ = evaluate_game(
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
                        "snapshot_count", "mean_edges_per_snapshot", "snapshots_with_edge_rate", "mean_normalized_entropy"
                    )},
                })
    pd.DataFrame(summaries).to_csv(output / "match_summary.csv", index=False)
    pd.DataFrame(player_rows).to_csv(output / "player_metrics.csv", index=False)
    pd.DataFrame(sensitivity).to_csv(output / "sensitivity.csv", index=False)
    source_summary: dict[str, Any] = {}
    for source in sorted({row["source"] for row in summaries}):
        rows = [row for row in summaries if row["source"] == source]
        source_summary[source] = {
            "game_count": len(rows),
            "mean_edges_per_snapshot": float(np.mean([row["mean_edges_per_snapshot"] for row in rows])),
            "snapshots_with_edge_rate": float(np.mean([row["snapshots_with_edge_rate"] for row in rows])),
            "mean_normalized_entropy": float(np.mean([row["mean_normalized_entropy"] for row in rows if row["mean_normalized_entropy"] is not None])),
        }
    report = {
        "schema_version": 1,
        "parameters": base.to_dict(),
        "source_summary": source_summary,
        "matches": summaries,
        "sensitivity": sensitivity,
        "provenance": {
            "metrica": "provider tracking; stable anonymous shirt-number channels",
            "skillcorner": "provider broadcast reconstruction; is_detected=true positions only",
            "velocity": "causal trailing-window fit",
        },
        "limitations": [
            "No frame-level human marking labels are available.",
            "Edges are threshold-based behavioural proxies, not tactical intent or causal proof.",
            "Providers remain source-isolated.",
        ],
    }
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "report.md").write_text(render_report(report), encoding="utf-8")


if __name__ == "__main__":
    main()
