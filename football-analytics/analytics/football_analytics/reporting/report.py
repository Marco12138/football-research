"""Rule-based research summary and Markdown report writer."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_rule_summary(
    metrics: dict[str, Any],
    interaction_field: dict[str, Any],
) -> list[str]:
    """Create cautious, deterministic coach-facing findings."""
    findings: list[str] = []
    teams = metrics.get("teams", [])
    if len(teams) >= 2:
        first, second = teams[0], teams[1]
        first_rate = first.get("pass_completion_rate")
        second_rate = second.get("pass_completion_rate")
        if first_rate is not None and second_rate is not None:
            leader = first if first_rate >= second_rate else second
            other = second if leader is first else first
            difference = abs(first_rate - second_rate)
            findings.append(
                f"{leader['team']}传球成功率更高（{leader['pass_completion_rate']:.1%}），"
                f"比{other['team']}高{difference:.1%}；需要结合传球区域判断这种优势"
                "是否真正转化为向前推进。"
            )
        xg_values = [team.get("xg") for team in (first, second)]
        if all(value is not None for value in xg_values):
            xg_leader = first if first["xg"] >= second["xg"] else second
            xg_other = second if xg_leader is first else first
            findings.append(
                f"{xg_leader['team']}的累计 xG 为{xg_leader['xg']:.2f}，"
                f"{xg_other['team']}为{xg_other['xg']:.2f}；这反映本场射门机会质量，"
                "不等同于长期进攻能力。"
            )
        progressive_leader = (
            first
            if (first.get("progressive_passes") or 0)
            >= (second.get("progressive_passes") or 0)
            else second
        )
        findings.append(
            f"{progressive_leader['team']}完成"
            f"{progressive_leader.get('progressive_passes') or 0}次渐进传球、"
            f"{progressive_leader.get('final_third_entries') or 0}次传球进入进攻三区，"
            "可优先回看这些推进后的接应和二点保护。"
        )
        danger_rows = [
            team for team in (first, second)
            if (team.get("turnovers_leading_to_shot") or 0) > 0
        ]
        if danger_rows:
            danger = max(
                danger_rows,
                key=lambda team: team["turnovers_leading_to_shot"],
            )
            findings.append(
                f"{danger['team']}有{danger['turnovers_leading_to_shot']}次失误在"
                "15秒内被对手转化为射门，训练可聚焦丢球后的第一反应和中路保护。"
            )

    if interaction_field.get("available"):
        summary = interaction_field["summary"]
        findings.append(
            f"实验性场面控制力分布显示，主队明确优势区域占"
            f"{summary['home_advantage_area_rate']:.1%}，客队占"
            f"{summary['away_advantage_area_rate']:.1%}；该结果来自"
            f"{interaction_field['frame_count_used']}个事件时刻定格画面，"
            "只能用于定位值得回看的空间片段。"
        )
    else:
        findings.append(
            "当前数据没有可匹配的球员位置帧，场面控制力分布数据不足；"
            "传球、射门和事件指标仍可独立使用。"
        )
    return findings[:5]


def write_markdown_report(
    result: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Write a Chinese coach-facing report with evidence boundaries."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    match = result["match"]
    segment = result["segment"]
    metrics = result["metrics"]
    provenance = result.get("provenance") or {}
    report_title = (
        "# 2022 世界杯历史演示复盘报告"
        if provenance.get("historical_proxy")
        else "# 足球比赛复盘报告"
    )
    lines = [
        report_title,
        "",
        "## 比赛信息",
        "",
        f"- 比赛：{match['home_team']} vs {match['away_team']}",
        f"- 日期：{match.get('match_date') or '数据不足'}",
        f"- 时段：{segment['label']}",
        f"- 数据源：{result['data_source']}",
        f"- 提供方：{provenance.get('provider', '数据不足')}",
        f"- 来源网址：{provenance.get('source_url', '数据不足')}",
        f"- 许可 / 条款：{provenance.get('license_or_terms', '数据不足')}",
        f"- 数据层级：{provenance.get('data_level', '数据不足')}",
        f"- 历史演示数据：{'是' if provenance.get('historical_proxy') else '否'}",
        "",
        "## 核心指标",
        "",
        f"- 事件数：{metrics['event_count']}",
        f"- 传球数：{metrics['pass_count']}",
        f"- 成功传球：{metrics['completed_pass_count']}",
        f"- 射门数：{metrics['shot_count']}",
        f"- 触球代理事件：{metrics['touch_proxy_count']}",
        "",
        "| 球队 | 传球 | 成功率 | 射门 | 进球 | xG | 渐进传球 | 进入进攻三区 | 失误致射门 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for team in metrics["teams"]:
        completion = (
            "数据不足"
            if team["pass_completion_rate"] is None
            else f"{team['pass_completion_rate']:.1%}"
        )
        lines.append(
            f"| {team['team']} | {team['passes']} | {completion} | "
            f"{team['shots']} | {team['goals']} | "
            f"{team.get('xg') if team.get('xg') is not None else '数据不足'} | "
            f"{team.get('progressive_passes', '数据不足')} | "
            f"{team.get('final_third_entries', '数据不足')} | "
            f"{team.get('turnovers_leading_to_shot', '数据不足')} |"
        )

    lines.extend(["", "## 本场观察", ""])
    lines.extend(f"- {finding}" for finding in result["summary"])
    lines.extend(
        [
            "",
            "## 关键片段研究卡",
            "",
            "以下分数来自透明规则，不是机器学习预测概率。",
            "",
            "| 时间 | 球队 / 球员 | 事件 | 规则评分 | 主要原因 |",
            "|---|---|---|---:|---|",
        ]
    )
    for moment in metrics.get("brief_key_moments", []):
        reasons = "、".join(moment.get("reason_labels", [])[:3])
        lines.append(
            f"| {moment['clock']} | {moment.get('team') or '数据不足'} / "
            f"{moment.get('player') or '数据不足'} | "
            f"{moment.get('category_label') or moment.get('event_type')} | "
            f"{moment.get('importance_score', 0):.1f} | "
            f"{reasons or '数据不足'} |"
        )
    lines.extend(["", "## 比赛图表", ""])
    for chart in result["visualizations"]:
        lines.extend(
            [
                f"### {chart['title']}",
                "",
                chart["description"],
                "",
                f"![{chart['title']}](figures/{chart['filename']})",
                "",
            ]
        )

    lines.extend(
        [
            "## 场面控制力分布假设",
            "",
            "- 该分布是高斯标量影响模型，不是真实流体模拟。",
            "- 主客队影响分别叠加，再通过归一化差值表示空间优势。",
            "- 全场结果最多抽取 200 个事件时刻定格画面求平均。",
            "- 速度与方向参数只有在数据真实提供相应观测时才生效。",
            "",
            "## 这份分析不能说明什么",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in result["limitations"])
    lines.extend(
        [
            "",
            "## 下一步复盘问题",
            "",
            "- 哪些渐进传球能够稳定转化为禁区触球或射门？",
            "- 失误后的第一名防守者和中路保护是否及时？",
            "- 场面控制力分布能否帮助教练发现传统事件图遗漏的接应与封堵？",
            "",
            "Data: StatsBomb Open Data",
        ]
    )
    output.write_text("\n".join(lines), encoding="utf-8")
    return output
