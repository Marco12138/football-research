"""Publication-ready football charts generated from structured analytics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Arc, Circle, Rectangle
import numpy as np
import pandas as pd

from ..domain import MatchInfo
from ..metrics.basic import TOUCH_PROXY_TYPES


def _configure_cjk_font() -> None:
    """Use a local CJK font when available and retain a portable fallback."""
    candidates = (
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
    )
    for candidate in candidates:
        if not candidate.exists():
            continue
        font_manager.fontManager.addfont(str(candidate))
        name = font_manager.FontProperties(fname=str(candidate)).get_name()
        matplotlib.rcParams["font.family"] = [name, "DejaVu Sans"]
        matplotlib.rcParams["axes.unicode_minus"] = False
        return


_configure_cjk_font()


def create_visualizations(
    events: pd.DataFrame,
    metrics: dict[str, Any],
    interaction_field: dict[str, Any],
    match: MatchInfo,
    segment_label: str,
    output_dir: str | Path,
) -> list[dict[str, Any]]:
    """Generate the five MVP charts and return API-ready metadata."""
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    charts = [
        _plot_event_map(events, match, segment_label, directory / "event_map.png"),
        _plot_touch_heatmap(
            events, match, segment_label, directory / "touch_heatmap.png"
        ),
        _plot_pass_network(
            metrics["pass_network"],
            match,
            segment_label,
            directory / "pass_network.png",
        ),
        _plot_shot_map(events, match, segment_label, directory / "shot_map.png"),
        _plot_interaction_field(
            interaction_field,
            match,
            segment_label,
            directory / "interaction_field.png",
        ),
    ]
    return charts


def _plot_event_map(
    events: pd.DataFrame,
    match: MatchInfo,
    segment: str,
    output: Path,
) -> dict[str, Any]:
    """Plot located on-ball events for the home team."""
    selected_types = ["Pass", "Carry", "Dribble", "Shot"]
    colors = {
        "Pass": "#2563eb",
        "Carry": "#0891b2",
        "Dribble": "#f59e0b",
        "Shot": "#dc2626",
    }
    labels = {
        "Pass": "传球",
        "Carry": "带球",
        "Dribble": "过人",
        "Shot": "射门",
    }
    data = events.loc[
        events["team"].eq(match.home_team)
        & events["event_type"].isin(selected_types)
        & events["location_x"].notna()
        & events["location_y"].notna()
    ]
    fig, ax = _pitch_figure()
    for event_type in selected_types:
        group = data.loc[data["event_type"].eq(event_type)]
        ax.scatter(
            group["location_x"],
            group["location_y"],
            s=22 if event_type != "Shot" else 58,
            color=colors[event_type],
            alpha=0.58,
            edgecolors="white",
            linewidths=0.35,
            label=labels[event_type],
            zorder=4,
        )
    _finish_pitch_chart(
        fig,
        ax,
        f"{match.home_team} 事件分布",
        match,
        segment,
    )
    ax.legend(loc="upper left", ncol=4, framealpha=0.94, fontsize=8)
    _save(fig, output)
    return _chart_metadata(
        "event_map",
        "足球场事件图",
        output,
        "展示主队在所选时段的传球、带球、过人和射门位置。",
    )


def _plot_touch_heatmap(
    events: pd.DataFrame,
    match: MatchInfo,
    segment: str,
    output: Path,
) -> dict[str, Any]:
    """Plot an event-based touch proxy heatmap."""
    data = events.loc[
        events["team"].eq(match.home_team)
        & events["event_type"].isin(TOUCH_PROXY_TYPES)
        & events["location_x"].notna()
        & events["location_y"].notna()
    ]
    fig, ax = _pitch_figure()
    if data.empty:
        ax.text(60, 40, "当前数据不支持该图表。", ha="center")
    else:
        heatmap, _, _ = np.histogram2d(
            data["location_x"],
            data["location_y"],
            bins=[24, 16],
            range=[[0, 120], [0, 80]],
        )
        image = ax.imshow(
            heatmap.T,
            extent=[0, 120, 0, 80],
            origin="lower",
            cmap="magma",
            alpha=0.78,
            zorder=2,
        )
        fig.colorbar(image, ax=ax, fraction=0.034, pad=0.025, label="触球代理事件")
    _finish_pitch_chart(
        fig,
        ax,
        f"{match.home_team} 触球热力图",
        match,
        segment,
    )
    _save(fig, output)
    return _chart_metadata(
        "touch_heatmap",
        "触球热力图",
        output,
        "基于事件持球动作的触球代理，不是官方连续位置触球统计。",
    )


def _plot_pass_network(
    network: dict[str, Any],
    match: MatchInfo,
    segment: str,
    output: Path,
) -> dict[str, Any]:
    """Plot a completed-pass network using mean event locations."""
    nodes = pd.DataFrame(network.get("nodes", []))
    edges = network.get("edges", [])
    fig, ax = _pitch_figure()
    if nodes.empty:
        ax.text(60, 40, "Current data does not support this view.", ha="center")
    else:
        positions = nodes.set_index("player")[["x", "y"]].to_dict(orient="index")
        for edge in edges:
            source = positions.get(edge["source"])
            target = positions.get(edge["target"])
            if source is None or target is None:
                continue
            ax.plot(
                [source["x"], target["x"]],
                [source["y"], target["y"]],
                color="#64748b",
                linewidth=0.5 + float(edge["passes"]) * 0.22,
                alpha=0.52,
                zorder=3,
            )
        node_sizes = 70 + nodes["touches"].astype(float) * 5
        ax.scatter(
            nodes["x"],
            nodes["y"],
            s=node_sizes,
            color="#2563eb",
            edgecolors="white",
            linewidths=1.1,
            zorder=5,
        )
        label_offsets = ((0, 9), (0, -11), (8, 0), (-8, 0))
        for index, (_, node) in enumerate(nodes.iterrows()):
            label = _short_name(str(node["player"]))
            offset_x, offset_y = label_offsets[index % len(label_offsets)]
            horizontal_alignment = (
                "left" if offset_x > 0 else "right" if offset_x < 0 else "center"
            )
            vertical_alignment = (
                "bottom" if offset_y > 0 else "top" if offset_y < 0 else "center"
            )
            ax.annotate(
                label,
                xy=(float(node["x"]), float(node["y"])),
                xytext=(offset_x, offset_y),
                textcoords="offset points",
                ha=horizontal_alignment,
                va=vertical_alignment,
                fontsize=6.5,
                color="#17212b",
                bbox={
                    "boxstyle": "square,pad=0.12",
                    "facecolor": "white",
                    "edgecolor": "none",
                    "alpha": 0.86,
                },
                zorder=6,
            )
    _finish_pitch_chart(
        fig,
        ax,
        f"{network.get('team', match.home_team)} 成功传球网络",
        match,
        segment,
    )
    _save(fig, output)
    return _chart_metadata(
        "pass_network",
        "成功传球网络",
        output,
        "连线表示至少完成两次成功传球的传球人与接球人组合。",
    )


def _plot_shot_map(
    events: pd.DataFrame,
    match: MatchInfo,
    segment: str,
    output: Path,
) -> dict[str, Any]:
    """Plot both teams' shot locations in attacking-direction coordinates."""
    shots = events.loc[
        events["event_type"].eq("Shot")
        & events["location_x"].notna()
        & events["location_y"].notna()
    ]
    fig, ax = _pitch_figure()
    colors = {match.home_team: "#2563eb", match.away_team: "#f59e0b"}
    for team in (match.home_team, match.away_team):
        group = shots.loc[shots["team"].eq(team)]
        sizes = 70 + pd.to_numeric(group["shot_xg"], errors="coerce").fillna(0.08) * 430
        goals = group["shot_outcome"].eq("Goal")
        ax.scatter(
            group.loc[~goals, "location_x"],
            group.loc[~goals, "location_y"],
            s=sizes.loc[~goals],
            color=colors[team],
            alpha=0.64,
            edgecolors="white",
            label=team,
            zorder=5,
        )
        ax.scatter(
            group.loc[goals, "location_x"],
            group.loc[goals, "location_y"],
            s=sizes.loc[goals] + 70,
            color=colors[team],
            marker="*",
            edgecolors="black",
            linewidths=0.8,
            zorder=6,
        )
    _finish_pitch_chart(fig, ax, "射门图", match, segment)
    ax.legend(loc="upper left", framealpha=0.94, fontsize=8)
    _save(fig, output)
    return _chart_metadata(
        "shot_map",
        "射门图",
        output,
        "圆点大小按 StatsBomb xG 绘制，星形表示进球。",
    )


def _plot_interaction_field(
    field: dict[str, Any],
    match: MatchInfo,
    segment: str,
    output: Path,
) -> dict[str, Any]:
    """Plot the normalized home-minus-away scalar interaction field."""
    fig, ax = _pitch_figure()
    available = bool(field.get("available"))
    if not available:
        ax.text(
            60,
            40,
            "当前数据不支持场面控制力分布。",
            ha="center",
            va="center",
            wrap=True,
        )
    else:
        advantage = np.asarray(field["advantage_field"], dtype=float)
        image = ax.imshow(
            advantage,
            extent=[0, 120, 0, 80],
            origin="lower",
            cmap="coolwarm",
            vmin=-1,
            vmax=1,
            alpha=0.78,
            zorder=2,
        )
        x_grid, y_grid = np.meshgrid(field["x"], field["y"])
        ax.contour(
            x_grid,
            y_grid,
            advantage,
            levels=[-0.5, -0.1, 0.1, 0.5],
            colors="#334155",
            linewidths=0.55,
            alpha=0.55,
            zorder=3,
        )
        colorbar = fig.colorbar(
            image,
            ax=ax,
            fraction=0.034,
            pad=0.025,
        )
        colorbar.set_label(
            f"{match.away_team}优势 ← 0 → {match.home_team}优势",
            fontsize=8,
        )
    _finish_pitch_chart(fig, ax, "场面控制力分布", match, segment)
    _save(fig, output)
    return _chart_metadata(
        "interaction_field",
        "场面控制力分布",
        output,
        (
            "归一化的双方空间影响差值；属于实验模型，不是真实流体场。"
        ),
        available=available,
    )


def _pitch_figure() -> tuple[plt.Figure, plt.Axes]:
    """Create a stable full-pitch figure."""
    fig, ax = plt.subplots(figsize=(12, 7.6))
    ax.set_xlim(0, 120)
    ax.set_ylim(0, 80)
    ax.set_aspect("equal")
    ax.set_facecolor("#f7f8f5")
    ax.add_patch(Rectangle((0, 0), 120, 80, fill=False, edgecolor="#334155", lw=1.2, zorder=7))
    ax.plot([60, 60], [0, 80], color="#334155", lw=1.0, zorder=7)
    ax.add_patch(Circle((60, 40), 10, fill=False, edgecolor="#334155", lw=1.0, zorder=7))
    ax.add_patch(Circle((60, 40), 0.6, color="#334155", zorder=7))
    for x, box_x, six_x, arc_angle in ((0, 0, 0, 310), (120, 102, 114, 130)):
        ax.add_patch(Rectangle((box_x, 18), 18, 44, fill=False, edgecolor="#334155", lw=1.0, zorder=7))
        ax.add_patch(Rectangle((six_x, 30), 6, 20, fill=False, edgecolor="#334155", lw=1.0, zorder=7))
        penalty_x = 12 if x == 0 else 108
        ax.add_patch(Circle((penalty_x, 40), 0.45, color="#334155", zorder=7))
        ax.add_patch(Arc((penalty_x, 40), 20, 20, theta1=arc_angle, theta2=arc_angle + 100, edgecolor="#334155", lw=1.0, zorder=7))
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    return fig, ax


def _finish_pitch_chart(
    fig: plt.Figure,
    ax: plt.Axes,
    title: str,
    match: MatchInfo,
    segment: str,
) -> None:
    """Apply common chart title, direction, and source text."""
    ax.set_title(
        f"{title}\n{match.home_team} vs {match.away_team} | {segment}",
        fontsize=14,
        pad=12,
    )
    ax.annotate(
        "Standardized attack direction",
        xy=(29, 4),
        xytext=(8, 4),
        arrowprops={"arrowstyle": "-|>", "color": "#334155", "lw": 1.2},
        fontsize=8,
        va="center",
        zorder=9,
    )
    fig.text(0.5, 0.025, "Data: StatsBomb Open Data", ha="center", fontsize=8)


def _chart_metadata(
    chart_id: str,
    title: str,
    output: Path,
    description: str,
    available: bool = True,
) -> dict[str, Any]:
    """Return one stable visualization descriptor."""
    return {
        "id": chart_id,
        "title": title,
        "type": "png",
        "filename": output.name,
        "available": available,
        "description": description,
    }


def _short_name(name: str) -> str:
    """Return a compact network node label."""
    parts = [part for part in name.split() if part]
    return parts[-1][:10] if parts else "Unknown"


def _save(fig: plt.Figure, output: Path) -> None:
    """Save one non-empty PNG and close the figure."""
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)
