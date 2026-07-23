"""Visualization functions for crossing threat analysis."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import AnalysisConfig
from .localization import CROSS_TYPE_ZH, TEAM_NAME_ZH


def configure_chinese_matplotlib() -> None:
    """Configure matplotlib with common Chinese fonts and readable symbols."""
    plt.rcParams["font.sans-serif"] = [
        "PingFang SC",
        "Hiragino Sans GB",
        "Songti SC",
        "Microsoft YaHei",
        "SimHei",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


def create_all_figures(metrics: pd.DataFrame, crosses: pd.DataFrame, xt_by_team: pd.DataFrame, output_dir: str | Path, config: AnalysisConfig) -> list[Path]:
    """Create all required project figures and return their paths."""
    configure_chinese_matplotlib()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    figure_paths = [
        plot_cross_attempts_by_period(metrics, output_dir),
        plot_shot_creation_rate_by_period(metrics, output_dir),
        plot_completion_vs_creation(metrics, output_dir),
        plot_cross_heatmap(crosses, output_dir, config),
        plot_cross_type_efficiency(metrics, output_dir),
        plot_xt_ranking(xt_by_team, output_dir),
    ]
    return [path for path in figure_paths if path is not None]


def plot_cross_attempts_by_period(metrics: pd.DataFrame, output_dir: Path) -> Path:
    """Plot cross attempts by team and time period."""
    path = output_dir / "cross_attempts_by_team_period.png"
    if metrics.empty:
        return _write_empty_figure(path, "暂无传中数据")
    table = metrics.pivot_table(index="time_period", columns="team", values="crosses_attempted", aggfunc="sum", fill_value=0)
    table = table.rename(columns=TEAM_NAME_ZH)
    ax = table.plot(kind="bar", figsize=(11, 6))
    ax.set_title("图1 各球队不同时间段传中次数")
    ax.set_xlabel("比赛时间段")
    ax.set_ylabel("传中次数")
    ax.legend(title="球队", bbox_to_anchor=(1.02, 1), loc="upper left")
    plt.tight_layout()
    plt.savefig(path, dpi=160)
    plt.close()
    return path


def plot_shot_creation_rate_by_period(metrics: pd.DataFrame, output_dir: Path) -> Path:
    """Plot shot creation rate after crosses by team and time period."""
    path = output_dir / "shot_creation_rate_by_team_period.png"
    if metrics.empty:
        return _write_empty_figure(path, "暂无传中数据")
    summary = (
        metrics.groupby(["team", "time_period"])
        .agg(shots=("shots_after_cross", "sum"), crosses=("crosses_attempted", "sum"))
        .reset_index()
    )
    summary["shot_creation_rate"] = np.where(summary["crosses"] > 0, summary["shots"] / summary["crosses"], 0)
    table = summary.pivot(index="time_period", columns="team", values="shot_creation_rate")
    table = table.rename(columns=TEAM_NAME_ZH)
    ax = table.plot(kind="line", marker="o", figsize=(11, 6))
    ax.set_title("图2 各球队不同时间段传中形成射门率")
    ax.set_xlabel("比赛时间段")
    ax.set_ylabel("传中形成射门率")
    ax.legend(title="球队", bbox_to_anchor=(1.02, 1), loc="upper left")
    plt.tight_layout()
    plt.savefig(path, dpi=160)
    plt.close()
    return path


def plot_completion_vs_creation(metrics: pd.DataFrame, output_dir: Path) -> Path:
    """Plot cross completion rate against shot creation rate."""
    path = output_dir / "completion_vs_shot_creation.png"
    if metrics.empty:
        return _write_empty_figure(path, "暂无传中数据")
    summary = (
        metrics.groupby("team")
        .agg(
            completed=("crosses_completed", "sum"),
            crosses=("crosses_attempted", "sum"),
            shots=("shots_after_cross", "sum"),
        )
        .reset_index()
    )
    summary["cross_completion_rate"] = np.where(summary["crosses"] > 0, summary["completed"] / summary["crosses"], 0)
    summary["shot_creation_rate"] = np.where(summary["crosses"] > 0, summary["shots"] / summary["crosses"], 0)
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.scatter(summary["cross_completion_rate"], summary["shot_creation_rate"], s=80)
    for _, row in summary.iterrows():
        label = TEAM_NAME_ZH.get(row["team"], row["team"])
        ax.annotate(label, (row["cross_completion_rate"], row["shot_creation_rate"]), xytext=(5, 5), textcoords="offset points")
    ax.set_title("图3 传中成功率与形成射门率关系")
    ax.set_xlabel("传中成功率")
    ax.set_ylabel("传中形成射门率")
    ax.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(path, dpi=160)
    plt.close()
    return path


def plot_cross_heatmap(crosses: pd.DataFrame, output_dir: Path, config: AnalysisConfig) -> Path:
    """Plot cross start and landing locations on a pitch."""
    path = output_dir / "cross_start_end_heatmap.png"
    if crosses.empty:
        return _write_empty_figure(path, "暂无传中数据")
    try:
        from mplsoccer import Pitch

        pitch = Pitch(pitch_type="statsbomb", pitch_color="white", line_color="black")
        fig, axes = pitch.grid(ncols=2, figheight=6, title_height=0.08, endnote_height=0.02)
        ax_start, ax_end = axes["pitch"][0], axes["pitch"][1]
        pitch.kdeplot(crosses["location_x"], crosses["location_y"], ax=ax_start, fill=True, levels=80, cmap="Reds")
        pitch.scatter(crosses["location_x"], crosses["location_y"], ax=ax_start, s=12, c="black", alpha=0.45)
        ax_start.set_title("图4a 传中起点分布")
        pitch.kdeplot(crosses["end_location_x"], crosses["end_location_y"], ax=ax_end, fill=True, levels=80, cmap="Blues")
        pitch.scatter(crosses["end_location_x"], crosses["end_location_y"], ax=ax_end, s=12, c="black", alpha=0.45)
        ax_end.set_title("图4b 传中落点分布")
        plt.savefig(path, dpi=160)
        plt.close(fig)
    except Exception:
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        for ax, x_col, y_col, title in [
            (axes[0], "location_x", "location_y", "图4a 传中起点分布"),
            (axes[1], "end_location_x", "end_location_y", "图4b 传中落点分布"),
        ]:
            ax.hist2d(crosses[x_col], crosses[y_col], bins=[12, 8], range=[[0, config.pitch_length], [0, config.pitch_width]], cmap="viridis")
            ax.set_xlim(0, config.pitch_length)
            ax.set_ylim(0, config.pitch_width)
            ax.set_title(title)
            ax.set_xlabel("x")
            ax.set_ylabel("y")
        plt.tight_layout()
        plt.savefig(path, dpi=160)
        plt.close()
    return path


def plot_cross_type_efficiency(metrics: pd.DataFrame, output_dir: Path) -> Path:
    """Plot efficiency comparison for cross types."""
    path = output_dir / "cross_type_efficiency.png"
    if metrics.empty:
        return _write_empty_figure(path, "暂无传中数据")
    summary = (
        metrics.groupby("cross_type")
        .agg(
            crosses=("crosses_attempted", "sum"),
            completed=("crosses_completed", "sum"),
            shots=("shots_after_cross", "sum"),
            goals=("goals_after_cross", "sum"),
        )
        .reset_index()
    )
    summary["completion_rate"] = np.where(summary["crosses"] > 0, summary["completed"] / summary["crosses"], 0)
    summary["shot_creation_rate"] = np.where(summary["crosses"] > 0, summary["shots"] / summary["crosses"], 0)
    summary["goal_conversion_rate"] = np.where(summary["crosses"] > 0, summary["goals"] / summary["crosses"], 0)
    summary["cross_type"] = summary["cross_type"].map(CROSS_TYPE_ZH).fillna(summary["cross_type"])
    ax = summary.set_index("cross_type")[["completion_rate", "shot_creation_rate", "goal_conversion_rate"]].rename(
        columns={
            "completion_rate": "传中成功率",
            "shot_creation_rate": "形成射门率",
            "goal_conversion_rate": "进球转化率",
        }
    ).plot(kind="bar", figsize=(9, 6))
    ax.set_title("图5 不同传中类型效率对比")
    ax.set_xlabel("传中类型")
    ax.set_ylabel("比率")
    plt.xticks(rotation=0)
    plt.tight_layout()
    plt.savefig(path, dpi=160)
    plt.close()
    return path


def plot_xt_ranking(xt_by_team: pd.DataFrame, output_dir: Path) -> Path:
    """Plot team ranking by average xT added by cross."""
    path = output_dir / "team_average_xt_added_ranking.png"
    if xt_by_team.empty:
        return _write_empty_figure(path, "暂无xT数据")
    data = xt_by_team.sort_values("average_xT_added_by_cross", ascending=True)
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(data["team"].map(TEAM_NAME_ZH).fillna(data["team"]), data["average_xT_added_by_cross"])
    ax.set_title("图6 各球队传中平均xT增量排名")
    ax.set_xlabel("传中平均xT增量")
    plt.tight_layout()
    plt.savefig(path, dpi=160)
    plt.close()
    return path


def _write_empty_figure(path: Path, message: str) -> Path:
    """Write a placeholder figure when data are unavailable."""
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.text(0.5, 0.5, message, ha="center", va="center")
    ax.axis("off")
    plt.tight_layout()
    plt.savefig(path, dpi=160)
    plt.close()
    return path
