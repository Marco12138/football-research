"""Markdown and tabular output writers."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .score_model import top_scores


def write_json(payload: dict[str, object], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
    return output_path


def write_summary_csv(payload: dict[str, object], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final = payload["final_prediction"]
    rows = [
        ("lambda_france_base", final["lambda_france_base"]),
        ("lambda_france_adjusted", final["lambda_france_adjusted"]),
        ("lambda_spain_base", final["lambda_spain_base"]),
        ("lambda_spain_adjusted", final["lambda_spain_adjusted"]),
        ("france_win_90", final["outcome_probabilities"]["france_win_90"]),
        ("draw_90", final["outcome_probabilities"]["draw_90"]),
        ("spain_win_90", final["outcome_probabilities"]["spain_win_90"]),
        ("france_advance_probability", final["simulation"]["france_advance_probability"]),
        ("spain_advance_probability", final["simulation"]["spain_advance_probability"]),
        ("extra_time_probability", final["simulation"]["extra_time_probability"]),
        ("penalty_probability", final["simulation"]["penalty_probability"]),
    ]
    for score in final["top_scores"]:
        rows.append((f"score_{score['score']}", score["probability"]))
    with output_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["metric", "value"])
        writer.writerows(rows)
    return output_path


def write_markdown_report(payload: dict[str, object], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final = payload["final_prediction"]
    base = payload["base_model"]
    tactical = payload["tactical_adjustments"]
    missing = payload["missing_data"]
    top5 = final["top_scores"]
    prior_rows = payload["manual_prior_comparison"]
    market_rows = payload["market_comparison"]
    lines = [
        "# France vs Spain prematch probability report",
        "",
        "## 1. 数据截止时间",
        "",
        f"- 比赛：{payload['match']['home_team']} vs {payload['match']['away_team']}",
        f"- 赛事：{payload['match']['competition']} {payload['match']['round_name']}",
        f"- 开球时间：{payload['match']['kickoff_utc']}",
        f"- 模型运行时间：{payload['run_metadata']['generated_at_utc']}",
        f"- 预测数据截止：{payload['run_metadata']['prediction_cutoff_utc']}",
        "- 守门规则：国家队比分源只有日期粒度，因此所有 2026-07-14 当日比赛均排除。",
        "",
        "## 2. 数据来源",
        "",
    ]
    for source in payload["sources"]:
        lines.append(f"- {source['name']}: {source['url']}")
        lines.append(f"  - 抓取时间 UTC：{source['retrieved_at_utc']}")
        lines.append(f"  - 是否进入模型：{source['used_as_model_input']}")
        lines.append(f"  - 说明：{source['notes']}")
    lines.extend(
        [
            "",
            "## 3. 数据缺失情况",
            "",
        ]
    )
    for item in missing:
        lines.append(f"- {item}")
    lines.extend(
        [
            "",
            "## 4. 模型方法",
            "",
            "- 第一层：独立 Poisson 基础比分模型，输入为 2023-07-14 至预测截止前的国家队已完成比赛、时间衰减进攻/防守表现、内部 Elo、赛事权重、中立场和半决赛低风险系数。",
            "- 第二层：使用 effective_threat 场景模拟做空间战术修正。该层只允许在基础 lambda 的 ±15% 内小幅修正。",
            "- Monte Carlo：使用调整后的 lambda 运行 50,000 次，90 分钟平局后模拟加时赛；加时仍平时用接近 50/50 的点球先验。",
            "- 预测不是确定结论；它是可复盘、可校准的赛前概率记录。",
            "",
            "## 5. 基础预测",
            "",
            f"- France base lambda: {final['lambda_france_base']:.3f}",
            f"- Spain base lambda: {final['lambda_spain_base']:.3f}",
            f"- 90分钟法国胜：{base['outcome_probabilities']['france_win_90']:.3%}",
            f"- 90分钟平局：{base['outcome_probabilities']['draw_90']:.3%}",
            f"- 90分钟西班牙胜：{base['outcome_probabilities']['spain_win_90']:.3%}",
            f"- Over 2.5：{base['outcome_probabilities']['over_2_5']:.3%}",
            f"- Both teams to score：{base['outcome_probabilities']['both_teams_to_score']:.3%}",
            "",
            "## 6. 空间模型修正",
            "",
            f"- France tactical adjustment: {tactical['france']['total_tactical_adjustment']:.3%}",
            f"- Spain tactical adjustment: {tactical['spain']['total_tactical_adjustment']:.3%}",
            f"- France adjusted lambda: {final['lambda_france_adjusted']:.3f}",
            f"- Spain adjusted lambda: {final['lambda_spain_adjusted']:.3f}",
            "",
            "| Team | positional | transition | pressure | lineup | set piece | total |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for team_key, label in [("france", "France"), ("spain", "Spain")]:
        components = tactical[team_key]["components"]
        lines.append(
            f"| {label} | {components['positional_attack_adjustment']:.3%} | "
            f"{components['transition_adjustment']:.3%} | {components['pressure_adjustment']:.3%} | "
            f"{components['lineup_adjustment']:.3%} | {components['set_piece_adjustment']:.3%} | "
            f"{tactical[team_key]['total_tactical_adjustment']:.3%} |"
        )
    lines.extend(
        [
            "",
            "## 7. 最终概率",
            "",
            f"- France 90分钟获胜概率：{final['outcome_probabilities']['france_win_90']:.3%}",
            f"- 平局概率：{final['outcome_probabilities']['draw_90']:.3%}",
            f"- Spain 90分钟获胜概率：{final['outcome_probabilities']['spain_win_90']:.3%}",
            f"- France 晋级概率：{final['simulation']['france_advance_probability']:.3%}",
            f"- Spain 晋级概率：{final['simulation']['spain_advance_probability']:.3%}",
            f"- 进入加时赛概率：{final['simulation']['extra_time_probability']:.3%}",
            "",
            "## 8. 最可能比分",
            "",
            "| Score | Probability |",
            "|---|---:|",
        ]
    )
    for score in top5:
        lines.append(f"| {score['score']} | {score['probability']:.3%} |")
    lines.extend(
        [
            "",
            f"最终预测比分：90分钟最可能比分为 {top5[0]['score']}。若需要一个叙述性赛果，模型倾向于低比分胶着局，但晋级结果仍由加时和点球尾部概率决定。",
            "",
            "## 9. 战术解释",
            "",
            "- 西班牙阵地战：场景模拟给西班牙边路和肋部稳定占位加分，但禁区收益受法国中低位防守密度限制。",
            "- 法国转换：法国第一脚纵向传递和边锋冲刺场景提高单次转换威胁，是法国 lambda 被上修的主要来源。",
            "- 法国阵地战：面对西班牙前压和中场压缩，法国传球价值折损明显，因此阵地进攻修正没有压过基础统计模型。",
            "",
            "## 10. 不确定性",
            "",
            "- 2026 世界杯官方事件级 xG、射门、压迫和 tracking 数据赛前未作为可下载结构化输入获得。",
            "- 最终首发、临场伤病、停赛确认和点球手顺序未获得官方结构化数据。",
            "- 空间层是 scenario simulation，不是真实 StatsBomb 360、SkillCorner 或 tracking。",
            "- Poisson 独立进球假设不能完整描述红牌、加时策略、比分状态和点球心理因素。",
            "",
            "## 11. 外部市场比较",
            "",
            "| Metric | Model | Market implied | Difference |",
            "|---|---:|---:|---:|",
        ]
    )
    for row in market_rows:
        market_value = row.get("market_implied_probability")
        market_text = "" if market_value is None else f"{market_value:.3%}"
        lines.append(
            f"| {row['metric']} | {row['model_probability']:.3%} | {market_text} | "
            f"{row['difference']:.3%} |"
        )
    lines.extend(
        [
            "",
            "## 12. 与人工先验比较",
            "",
            "| Metric | Model | Manual prior | Difference |",
            "|---|---:|---:|---:|",
        ]
    )
    for row in prior_rows:
        lines.append(
            f"| {row['metric']} | {row['model_probability']:.3%} | "
            f"{row['manual_prior_probability']:.3%} | {row['difference_model_minus_prior']:.3%} |"
        )
    lines.extend(
        [
            "",
            "差异解释：模型更依赖 2023-2026 已完成赛果、时间衰减、内部 Elo 和半决赛低风险参数；人工先验可能更重视主观淘汰赛经验、球星决定性和加时倾向。",
            "",
            "## 13. 赛后验证方案",
            "",
            "- 记录实际 90 分钟比分、加时/点球结果、首发、换人、红黄牌、xG、射门、压迫和定位球事件。",
            "- 比较实际比分在赛前比分矩阵中的概率分位。",
            "- 校准 France/Draw/Spain 90分钟概率与晋级概率，更新 decay_rate、knockout_low_risk_factor 和空间修正权重。",
            "- 若赛后获得 tracking/360 数据，将本报告的 scenario simulation 替换为真实空间事件并复算战术修正。",
        ]
    )
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def enrich_top_scores(final_prediction: dict[str, object]) -> None:
    final_prediction["top_scores"] = top_scores(final_prediction["score_probability_matrix_0_to_5"], limit=5)

