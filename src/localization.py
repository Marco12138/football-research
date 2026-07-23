"""Chinese presentation helpers for tables and labels."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


TEAM_NAME_ZH = {
    "Argentina": "阿根廷",
    "Brazil": "巴西",
    "England": "英格兰",
    "France": "法国",
    "Japan": "日本",
    "Morocco": "摩洛哥",
}

CROSS_TYPE_ZH = {
    "ground": "地面传中",
    "low": "低平传中",
    "high": "高空传中",
    "wide-area delivery": "边路输送",
}

ZONE_ZH = {
    "box": "禁区",
    "near_box": "禁区附近",
    "left_wing_final_third": "进攻三区左路",
    "right_wing_final_third": "进攻三区右路",
    "central_final_third": "进攻三区中路",
    "final_third_outside_box": "进攻三区禁区外",
    "other": "其他区域",
}

METRIC_COLUMN_ZH = {
    "team": "球队英文名",
    "team_cn": "球队中文名",
    "time_period": "比赛时间段",
    "cross_type": "传中类型",
    "crosses_attempted": "传中次数",
    "crosses_completed": "成功传中次数",
    "cross_completion_rate": "传中成功率",
    "shots_after_cross": "传中后射门次数",
    "shot_creation_rate": "传中形成射门率",
    "shots_on_target_after_cross": "传中后射正次数",
    "shot_on_target_rate": "传中形成射正率",
    "goals_after_cross": "传中后进球次数",
    "goal_conversion_rate": "传中转化进球率",
    "box_entry_rate": "传中进入禁区比例",
    "retained_possession_rate": "传中后保持控球比例",
    "average_xT_added_by_cross": "平均xT增量",
}


def add_chinese_labels(frame: pd.DataFrame) -> pd.DataFrame:
    """Add Chinese display labels for teams, cross types, and zones when present."""
    output = frame.copy()
    if "team" in output.columns:
        output["team_cn"] = output["team"].map(TEAM_NAME_ZH).fillna(output["team"])
    if "cross_type" in output.columns:
        output["cross_type"] = output["cross_type"].map(CROSS_TYPE_ZH).fillna(output["cross_type"])
    for column in ["start_zone", "end_zone"]:
        if column in output.columns:
            output[column] = output[column].map(ZONE_ZH).fillna(output[column])
    return output


def save_chinese_tables(
    metrics: pd.DataFrame,
    crosses: pd.DataFrame,
    xt_by_team: pd.DataFrame,
    model_coefficients: pd.DataFrame,
    output_dir: str | Path,
) -> dict[str, Path]:
    """Save Chinese presentation tables for paper drafting."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "metrics": output_dir / "cross_metrics_zh.csv",
        "team_summary": output_dir / "team_summary_zh.csv",
        "xt": output_dir / "xt_by_team_zh.csv",
        "model": output_dir / "logistic_regression_coefficients_zh.csv",
        "cross_examples": output_dir / "cross_events_enriched_zh_sample.csv",
    }

    metrics_zh = _format_metrics_table(metrics)
    metrics_zh.to_csv(paths["metrics"], index=False)

    team_summary = build_team_summary(metrics)
    _format_team_summary(team_summary).to_csv(paths["team_summary"], index=False)

    xt_zh = add_chinese_labels(xt_by_team)
    xt_zh = xt_zh.rename(
        columns={
            "team_cn": "球队",
            "team": "球队英文名",
            "crosses_attempted": "传中次数",
            "average_xT_added_by_cross": "平均xT增量",
        }
    )
    xt_zh.to_csv(paths["xt"], index=False)

    model_zh = _format_model_table(model_coefficients)
    model_zh.to_csv(paths["model"], index=False)

    sample_columns = [
        "team",
        "player",
        "time_period",
        "cross_type",
        "start_zone",
        "end_zone",
        "is_completed",
        "created_shot",
        "created_shot_on_target",
        "created_goal",
        "xT_added",
    ]
    available_columns = [column for column in sample_columns if column in crosses.columns]
    cross_sample = add_chinese_labels(crosses[available_columns].head(200)) if available_columns else pd.DataFrame()
    cross_sample = cross_sample.rename(
        columns={
            "team_cn": "球队",
            "team": "球队英文名",
            "player": "球员",
            "time_period": "比赛时间段",
            "cross_type": "传中类型",
            "start_zone": "起点区域",
            "end_zone": "落点区域",
            "is_completed": "是否成功传中",
            "created_shot": "是否形成射门",
            "created_shot_on_target": "是否形成射正",
            "created_goal": "是否形成进球",
            "xT_added": "xT增量",
        }
    )
    cross_sample.to_csv(paths["cross_examples"], index=False)
    return paths


def build_team_summary(metrics: pd.DataFrame) -> pd.DataFrame:
    """Aggregate team-level metrics for paper tables and findings."""
    if metrics.empty:
        return pd.DataFrame()
    summary = (
        metrics.groupby("team", dropna=False)
        .agg(
            crosses_attempted=("crosses_attempted", "sum"),
            crosses_completed=("crosses_completed", "sum"),
            shots_after_cross=("shots_after_cross", "sum"),
            shots_on_target_after_cross=("shots_on_target_after_cross", "sum"),
            goals_after_cross=("goals_after_cross", "sum"),
            average_xT_added_by_cross=("average_xT_added_by_cross", "mean"),
        )
        .reset_index()
    )
    summary["cross_completion_rate"] = summary["crosses_completed"] / summary["crosses_attempted"]
    summary["shot_creation_rate"] = summary["shots_after_cross"] / summary["crosses_attempted"]
    summary["shot_on_target_rate"] = summary["shots_on_target_after_cross"] / summary["crosses_attempted"]
    summary["goal_conversion_rate"] = summary["goals_after_cross"] / summary["crosses_attempted"]
    return summary.sort_values("crosses_attempted", ascending=False)


def _format_metrics_table(metrics: pd.DataFrame) -> pd.DataFrame:
    """Format grouped metrics with Chinese headers."""
    output = add_chinese_labels(metrics)
    output = _round_numeric_columns(output)
    ordered = [
        "team_cn",
        "team",
        "time_period",
        "cross_type",
        "crosses_attempted",
        "crosses_completed",
        "cross_completion_rate",
        "shots_after_cross",
        "shot_creation_rate",
        "shots_on_target_after_cross",
        "shot_on_target_rate",
        "goals_after_cross",
        "goal_conversion_rate",
        "box_entry_rate",
        "retained_possession_rate",
        "average_xT_added_by_cross",
    ]
    output = output[[column for column in ordered if column in output.columns]]
    return output.rename(columns=METRIC_COLUMN_ZH)


def _format_team_summary(summary: pd.DataFrame) -> pd.DataFrame:
    """Format team summary with Chinese headers."""
    if summary.empty:
        return summary
    output = add_chinese_labels(summary)
    output = _round_numeric_columns(output)
    ordered = [
        "team_cn",
        "team",
        "crosses_attempted",
        "cross_completion_rate",
        "shot_creation_rate",
        "shot_on_target_rate",
        "goal_conversion_rate",
        "average_xT_added_by_cross",
    ]
    output = output[[column for column in ordered if column in output.columns]]
    return output.rename(columns=METRIC_COLUMN_ZH)


def _format_model_table(model_coefficients: pd.DataFrame) -> pd.DataFrame:
    """Format logistic-regression coefficients with Chinese interpretations."""
    if model_coefficients.empty:
        return pd.DataFrame(columns=["变量", "系数", "优势比", "中文解释"])
    output = model_coefficients.copy()
    output["变量"] = output["feature"].apply(_translate_feature)
    output["中文解释"] = output.apply(
        lambda row: f"{row['变量']} 与传中后形成射门的概率呈{'正' if row['coefficient'] > 0 else '负'}相关，其他变量保持不变。",
        axis=1,
    )
    output = output.rename(columns={"coefficient": "系数", "odds_ratio": "优势比"})
    output = _round_numeric_columns(output[["变量", "系数", "优势比", "中文解释"]])
    return output


def _translate_feature(feature: str) -> str:
    """Translate model feature names into compact Chinese labels."""
    text = feature
    replacements = {
        "categorical__time_period_": "比赛时间段=",
        "categorical__team_": "球队=",
        "categorical__start_zone_": "起点区域=",
        "categorical__end_zone_": "落点区域=",
        "categorical__cross_type_": "传中类型=",
        "numeric__period": "比赛阶段",
        "numeric__location_x": "传中起点x坐标",
        "numeric__location_y": "传中起点y坐标",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    for key, value in TEAM_NAME_ZH.items():
        text = text.replace(key, value)
    for key, value in CROSS_TYPE_ZH.items():
        text = text.replace(key, value)
    for key, value in ZONE_ZH.items():
        text = text.replace(key, value)
    return text


def _round_numeric_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Round numeric presentation columns for readable CSV output."""
    output = frame.copy()
    for column in output.select_dtypes(include="number").columns:
        output[column] = output[column].round(4)
    return output
