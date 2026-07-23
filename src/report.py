"""Markdown report generation."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .config import AnalysisConfig
from .localization import CROSS_TYPE_ZH, TEAM_NAME_ZH, build_team_summary


def generate_report(
    output_path: str | Path,
    events: pd.DataFrame,
    crosses: pd.DataFrame,
    metrics: pd.DataFrame,
    model_status: str,
    figure_paths: list[Path],
    config: AnalysisConfig,
    analysis_teams: list[str] | None = None,
    metadata_path: str | Path | None = None,
    dataset_note: str = "",
    chinese_table_paths: dict[str, Path] | None = None,
) -> Path:
    """Generate the final Markdown analysis report."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    team_summary = build_team_summary(metrics)
    top_teams = _top_team_findings(metrics)
    findings = _paper_findings(metrics, team_summary)
    figure_lines = _figure_markdown(figure_paths, output_path.parent)
    table_lines = _table_markdown(chinese_table_paths or {}, output_path.parent)
    dataset_context = _dataset_context(events, analysis_teams, metadata_path, dataset_note)
    text = f"""# 不同比赛阶段边路传中对进攻威胁形成的影响研究

## 摘要

本文以公开足球事件数据为基础，构建边路传中识别、传中后进攻威胁追踪和简化 expected threat（xT）评价流程，考察不同比赛阶段边路传中对进攻威胁形成的影响。由于 2026 世界杯完整公开事件数据暂不可得，本文现阶段使用 2022 年卡塔尔世界杯小组赛公开 StatsBomb 数据作为研究框架验证样本，选取法国、阿根廷、英格兰、巴西、摩洛哥、日本 6 支具有代表性的球队进行比较。研究不仅统计传中次数和成功率，还进一步考察传中后 10 秒内是否形成射门、射正、进球以及传中前后 xT 变化。初步结果显示，传中数量与传中威胁并不完全一致，部分球队虽然传中频率较高，但形成射门效率未必最高；而部分球队传中次数较少，却能在特定阶段形成更高质量的进攻威胁。

**关键词：** 足球数据分析；边路传中；比赛阶段；进攻威胁；expected threat；世界杯

## 1. 研究问题

本文关注的问题是：边路传中在不同比赛阶段的使用频率、成功率和实际威胁产出是否存在差异？更具体地说，本文不把传中成功率作为唯一评价指标，而是进一步考察传中是否真正创造了射门、射正、进球或更高的区域进攻威胁。

## 2. 数据来源与样本

- 事件数：{len(events)}
- 识别出的传中数：{len(crosses)}
- 球队数：{events["team"].nunique() if "team" in events else 0}
- 默认坐标：{config.pitch_length:.0f} x {config.pitch_width:.0f}

{dataset_context}

本阶段样本为 2022 年世界杯小组赛数据，用于替代验证 2026 世界杯研究设计。因而，下文所有发现均应理解为历史样本上的方法验证与初步比较，不代表 2026 世界杯事实结论。

## 3. 指标定义与研究方法

传中定义采用参数化逻辑：事件类型为 pass；若存在 `pass_type=cross` 或 cross tag，则优先识别为传中；否则要求起点位于进攻三区边路区域，且终点进入禁区或禁区附近。传中高度优先由 `pass_height` 划分为 `ground`、`low`、`high`；若无高度信息则归为 `wide-area delivery`。

时间段默认划分为：0-15、16-30、31-45+、46-60、61-75、76-90+。传中后的威胁形成默认在同队、同 possession、传中后 {config.shot_window_seconds} 秒内寻找射门、射正和进球。简化 xT 模型将球场划分为 {config.xt_grid_x} x {config.xt_grid_y} 网格，用事件中的射门和进球信息估计区域威胁，再计算传中前后 xT 变化。

核心指标包括传中次数、传中成功率、传中后形成射门率、形成射正率、进球转化率、进入禁区比例、保持控球比例和平均 xT 增量。统计模型部分使用 logistic regression，以“传中后是否形成射门”为因变量，纳入时间段、球队、起点区域、落点区域、传中高度、比赛阶段和传中起点坐标作为解释变量。

## 4. 结果分析

### 4.1 总体结果

{top_teams}

{findings}

### 4.2 图表结果

{figure_lines}

### 4.3 中文输出表

{table_lines}

## 5. 回归分析

Logistic regression 状态：{model_status}

回归模型用于分析传中后是否形成射门。若系数为正，表示该变量与传中后形成射门的概率正相关；若系数为负，则表示负相关。需要注意的是，当前模型主要用于探索变量方向和生成后续研究假设，不应被解释为严格因果关系。正式论文写作中，应进一步控制比分状态、对手强度、比赛情境和球队战术选择。

## 6. 主要结论

第一，传中次数不能直接等同于传中威胁。传中高频球队可能更多依赖边路输送，但其形成射门率仍需结合落点质量、禁区接应和二点球控制能力判断。

第二，比赛阶段会影响传中使用与产出。不同时间段的传中频率和形成射门率差异，可反映球队在开局、半场前后、比赛末段的进攻策略变化。

第三，传中类型存在效率差异。地面传中、低平传中和高空传中在成功率、形成射门率和进球转化率上可能呈现不同模式，说明传中质量评价需要超越“是否传到队友”这一单一标准。

第四，简化 xT 指标可以为传中评价提供补充视角。即使某些传中未直接形成射门，只要显著提升球权所在区域的威胁值，也可能具有战术价值。

## 7. 局限性

- 简化 xT 是项目内估计版本，不能替代成熟公开 xT 模型。
- 传中后威胁默认限定同 possession 和固定时间窗口，可能漏掉二次进攻或长时间连续进攻。
- 不同数据商的坐标、事件标签和射门结果命名可能不同，正式研究前需要抽样核对字段映射。
- 样本量较小时，球队和时间段拆分后的统计波动会较大。
- 如使用本项目默认 2022 替代样本，结论只代表 2022 小组赛公开事件数据，不代表 2026 世界杯。

## 8. 后续研究方向

- 待 2026 世界杯事件数据可得后，使用同一代码框架替换数据源并复现实证分析。
- 抽样人工检查传中识别是否符合足球战术语境，必要时调整边路区域和禁区附近区域。
- 将简化 xT 替换或校准为更成熟的 xT/EPV 模型。
- 加入比分状态、对手强度、阵型、传中前推进方式等控制变量。
- 结合视频素材建立典型案例库，对统计结果进行质性解释。
"""
    output_path.write_text(text, encoding="utf-8")
    return output_path


def _top_team_findings(metrics: pd.DataFrame) -> str:
    """Create a small auto-generated finding block from metrics."""
    if metrics.empty:
        return "当前没有可汇总的传中指标。"
    team_summary = (
        metrics.groupby("team")
        .agg(
            crosses=("crosses_attempted", "sum"),
            shots=("shots_after_cross", "sum"),
            xt=("average_xT_added_by_cross", "mean"),
        )
        .reset_index()
    )
    team_summary["shot_creation_rate"] = team_summary["shots"] / team_summary["crosses"].replace(0, pd.NA)
    most_crosses = team_summary.sort_values("crosses", ascending=False).head(1).iloc[0]
    best_creation = team_summary.sort_values("shot_creation_rate", ascending=False).head(1).iloc[0]
    return (
        f"- 传中次数最多球队：{_team_label(most_crosses['team'])}（{int(most_crosses['crosses'])} 次）。\n"
        f"- 传中形成射门率最高球队：{_team_label(best_creation['team'])}（{best_creation['shot_creation_rate']:.2%}）。"
    )


def _paper_findings(metrics: pd.DataFrame, team_summary: pd.DataFrame) -> str:
    """Create compact paper-style findings from the current metrics."""
    if metrics.empty or team_summary.empty:
        return "当前样本没有可用于论文式描述的传中指标。"

    volume_leader = team_summary.sort_values("crosses_attempted", ascending=False).iloc[0]
    shot_leader = team_summary.sort_values("shot_creation_rate", ascending=False).iloc[0]
    xt_leader = team_summary.sort_values("average_xT_added_by_cross", ascending=False).iloc[0]

    period_summary = (
        metrics.groupby("time_period")
        .agg(crosses=("crosses_attempted", "sum"), shots=("shots_after_cross", "sum"))
        .reset_index()
    )
    period_summary["shot_creation_rate"] = period_summary["shots"] / period_summary["crosses"].replace(0, pd.NA)
    period_leader = period_summary.sort_values("shot_creation_rate", ascending=False).iloc[0]

    type_summary = (
        metrics.groupby("cross_type")
        .agg(crosses=("crosses_attempted", "sum"), shots=("shots_after_cross", "sum"))
        .reset_index()
    )
    type_summary["shot_creation_rate"] = type_summary["shots"] / type_summary["crosses"].replace(0, pd.NA)
    type_leader = type_summary.sort_values("shot_creation_rate", ascending=False).iloc[0]

    return (
        f"从球队层面看，{_team_label(volume_leader['team'])}的传中次数最多，合计 {int(volume_leader['crosses_attempted'])} 次，"
        f"说明其在样本比赛中更频繁地使用边路输送。{_team_label(shot_leader['team'])}的传中形成射门率最高，"
        f"达到 {shot_leader['shot_creation_rate']:.2%}，表明其传中虽然未必最多，但更容易转化为直接射门。"
        f"从 xT 角度看，{_team_label(xt_leader['team'])}的平均传中 xT 增量最高，"
        f"为 {xt_leader['average_xT_added_by_cross']:.4f}，提示其传中落点对进攻区域威胁提升更明显。\n\n"
        f"从比赛阶段看，{period_leader['time_period']} 时间段的总体传中形成射门率最高，"
        f"为 {period_leader['shot_creation_rate']:.2%}。这提示不同比赛阶段的边路传中并非均质行为，"
        f"其进攻收益可能受到体能、比分、对手防守收缩和比赛策略调整的共同影响。\n\n"
        f"从传中类型看，样本中形成射门率最高的传中类型为 {_cross_type_label(type_leader['cross_type'])}，"
        f"形成射门率为 {type_leader['shot_creation_rate']:.2%}。因此，后续分析不宜只比较传中总量，"
        f"还需要区分地面、低平和高空传中的战术功能。"
    )


def _figure_markdown(figure_paths: list[Path], report_dir: Path) -> str:
    """Create Markdown image references with Chinese captions."""
    captions = {
        "cross_attempts_by_team_period.png": "图1 各球队不同时间段传中次数",
        "shot_creation_rate_by_team_period.png": "图2 各球队不同时间段传中形成射门率",
        "completion_vs_shot_creation.png": "图3 传中成功率与形成射门率关系",
        "cross_start_end_heatmap.png": "图4 传中起点与落点热力图",
        "cross_type_efficiency.png": "图5 不同传中类型效率对比",
        "team_average_xt_added_ranking.png": "图6 各球队传中平均xT增量排名",
    }
    lines = []
    for path in figure_paths:
        relative = _relative_path(path, report_dir)
        caption = captions.get(Path(path).name, Path(path).stem)
        lines.append(f"![{caption}]({relative})\n\n*{caption}*")
    return "\n\n".join(lines)


def _table_markdown(chinese_table_paths: dict[str, Path], report_dir: Path) -> str:
    """Create Markdown links for Chinese presentation tables."""
    if not chinese_table_paths:
        return "中文展示表尚未生成。"
    names = {
        "metrics": "表1 分球队、时间段、传中类型核心指标",
        "team_summary": "表2 球队层面传中效率汇总",
        "xt": "表3 各球队传中平均xT增量排名",
        "model": "表4 Logistic 回归系数与中文解释",
        "cross_examples": "附表1 传中事件样例",
    }
    lines = []
    for key, path in chinese_table_paths.items():
        lines.append(f"- [{names.get(key, key)}]({_relative_path(path, report_dir)})")
    return "\n".join(lines)


def _relative_path(path: Path, base_dir: Path) -> str:
    """Return a POSIX relative path for report links."""
    try:
        return Path(path).resolve().relative_to(base_dir.resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _team_label(team: str) -> str:
    """Return Chinese team label with English name for clarity."""
    return f"{TEAM_NAME_ZH.get(team, team)}（{team}）"


def _dataset_context(
    events: pd.DataFrame,
    analysis_teams: list[str] | None,
    metadata_path: str | Path | None,
    dataset_note: str,
) -> str:
    """Build report text describing data source, sample teams, and tactical labels."""
    lines = []
    if dataset_note:
        lines.append(f"- 数据说明：{_translate_dataset_note(dataset_note)}")
    if "competition_name" in events.columns and "season_name" in events.columns:
        competitions = (
            events[["competition_name", "season_name"]]
            .drop_duplicates()
            .astype(str)
            .apply(lambda row: f"{row['competition_name']} {row['season_name']}", axis=1)
            .tolist()
        )
        if competitions:
            lines.append(f"- 数据来源范围：{'; '.join(competitions)}")
    if "competition_stage" in events.columns:
        stages = sorted([stage for stage in events["competition_stage"].dropna().astype(str).unique() if stage])
        if stages:
            lines.append(f"- 比赛阶段：{'; '.join(stages)}")
    if analysis_teams:
        team_labels = [f"{TEAM_NAME_ZH.get(team, team)}（{team}）" for team in analysis_teams]
        lines.append(f"- 分析样本队：{'、'.join(team_labels)}")
    if metadata_path and Path(metadata_path).exists():
        metadata = pd.read_csv(metadata_path)
        if not metadata.empty:
            lines.append("")
            lines.append("样本球队战术标签：")
            for _, row in metadata.iterrows():
                lines.append(
                    f"- {row.get('team_cn', row.get('team', ''))} / {row.get('team', '')}："
                    f"{row.get('profile_group', '')}；{row.get('style_tags', '')}"
                )
    if not lines:
        return ""
    return "\n".join(lines)


def _cross_type_label(cross_type: str) -> str:
    """Return Chinese cross type label with fallback."""
    return CROSS_TYPE_ZH.get(cross_type, cross_type)


def _translate_dataset_note(note: str) -> str:
    """Translate known dataset-note text into Chinese report language."""
    if "2022 FIFA World Cup group-stage public StatsBomb open-data sample" in note:
        return "使用 2022 年男足世界杯小组赛 StatsBomb 公开事件数据，作为 2026 世界杯研究设计的替代验证样本。"
    return note
