"""Core football visualizations for the MVP."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon
import numpy as np
import pandas as pd

from .config import DEFAULT_CONFIG


def plot_pass_map(passes: pd.DataFrame, output_path: str | Path, team: str | None = None) -> Path:
    """Plot pass start/end locations with success and failure styling."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    data = passes.copy()
    if team:
        data = data[data["team"].eq(team)].copy()

    fig, ax = plt.subplots(figsize=(12, 8))
    _draw_pitch(ax)
    completed = data[data["pass_outcome"].isna()]
    incomplete = data[data["pass_outcome"].notna()]
    _draw_pass_arrows(ax, completed, color="#1f77b4", alpha=0.42, linestyle="-")
    _draw_pass_arrows(ax, incomplete, color="#d62728", alpha=0.24, linestyle="--")
    ax.set_title(_title("Pass Map", team), fontsize=15, pad=14)
    ax.text(60, -5, "Data: StatsBomb Open Data", ha="center", va="center", fontsize=9)
    ax.legend(handles=_pass_legend_handles(), loc="upper left", framealpha=0.9)
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return output


def plot_pass_success_map(clean_events: pd.DataFrame, output_path: str | Path, team: str | None = None) -> Path:
    """Plot completed and incomplete passes from cleaned event data."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    data = clean_events[clean_events["event_type"].astype(str).str.lower().eq("pass")].copy()
    if team:
        data = data[data["team"].eq(team)].copy()

    fig, ax = _new_pitch_figure()
    completed = data[_is_completed_pass(data["pass_outcome"])]
    incomplete = data[~_is_completed_pass(data["pass_outcome"])]
    _draw_pass_arrows(ax, completed, color="#1565c0", alpha=0.48, linestyle="-")
    _draw_pass_arrows(ax, incomplete, color="#c62828", alpha=0.26, linestyle="--")
    ax.set_title(_title("Pass Success Map", team), fontsize=15, pad=14)
    ax.text(60, -5, "Data: StatsBomb Open Data", ha="center", va="center", fontsize=9)
    ax.legend(handles=_pass_legend_handles(), loc="upper left", framealpha=0.9)
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return output


def plot_heatmap(passes: pd.DataFrame, output_path: str | Path, team: str | None = None) -> Path:
    """Plot a simple pass-origin heatmap on a pitch background."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    data = passes.copy()
    if team:
        data = data[data["team"].eq(team)].copy()
    fig, ax = plt.subplots(figsize=(12, 8))
    _draw_pitch(ax)
    x = pd.to_numeric(data["location_x"], errors="coerce").dropna()
    y = pd.to_numeric(data["location_y"], errors="coerce").dropna()
    heatmap, xedges, yedges = np.histogram2d(x, y, bins=[24, 16], range=[[0, 120], [0, 80]])
    image = ax.imshow(heatmap.T, extent=[0, 120, 0, 80], origin="lower", cmap="Reds", alpha=0.72)
    fig.colorbar(image, ax=ax, fraction=0.035, pad=0.03, label="Pass origins")
    ax.set_title(_title("Pass Origin Heatmap", team), fontsize=15, pad=14)
    ax.text(60, -5, "Data: StatsBomb Open Data", ha="center", va="center", fontsize=9)
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return output


def plot_player_positions(positions: pd.DataFrame, output_path: str | Path, ball_xy: tuple[float, float] | None = None) -> Path:
    """Plot one frame of optional player position data."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 8))
    _draw_pitch(ax)
    for team, group in positions.groupby("team", dropna=False):
        ax.scatter(group["x"], group["y"], s=70, label=str(team), alpha=0.85)
        for _, row in group.iterrows():
            ax.text(row["x"] + 0.8, row["y"] + 0.8, str(row["player_id"]), fontsize=8)
    if ball_xy is not None:
        ax.scatter([ball_xy[0]], [ball_xy[1]], s=90, c="white", edgecolors="black", label="Ball", zorder=6)
    ax.arrow(8, 74, 18, 0, width=0.45, head_width=2.2, head_length=3, color="#111111", length_includes_head=True)
    ax.text(8, 76, "Attack direction", fontsize=9)
    ax.set_title("Player Position Map", fontsize=15, pad=14)
    ax.legend(loc="upper left", framealpha=0.9)
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return output


def plot_360_pass_frame(
    event: Mapping[str, Any],
    freeze_frame: Mapping[str, Any],
    output_path: str | Path,
    pressure_metrics: Mapping[str, Any] | None = None,
) -> Path:
    """Plot one real StatsBomb 360 pass freeze-frame on a full pitch."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    players = freeze_frame.get("freeze_frame") or []
    if not players:
        raise ValueError("The selected StatsBomb 360 event has no visible players.")

    pass_data = event.get("pass") or {}
    start = event.get("location") or []
    end = pass_data.get("end_location") or []
    if len(start) < 2 or len(end) < 2:
        raise ValueError("The selected pass requires start and end coordinates.")

    fig, ax = _new_pitch_figure()
    if ax.get_ylim()[0] < ax.get_ylim()[1]:
        ax.invert_yaxis()
    _draw_visible_area(ax, freeze_frame.get("visible_area"))

    for player in players:
        location = player.get("location") or []
        if len(location) < 2:
            continue
        x, y = location[:2]
        teammate = bool(player.get("teammate"))
        actor = bool(player.get("actor"))
        keeper = bool(player.get("keeper"))
        color = "#f9a825" if keeper else ("#1565c0" if teammate else "#c62828")
        marker = "*" if actor else ("D" if keeper else ("o" if teammate else "s"))
        size = 230 if actor else (115 if keeper else 85)
        ax.scatter(
            [x],
            [y],
            s=size,
            marker=marker,
            c=color,
            edgecolors="white",
            linewidths=1.2,
            zorder=6,
        )
        if actor:
            passer = _nested_name(event, "player") or "Passer"
            ax.annotate(
                passer,
                xy=(x, y),
                xytext=(-7, 15),
                textcoords="offset points",
                fontsize=9,
                fontweight="bold",
                color="#0d47a1",
                ha="right",
                zorder=8,
            )

    if pressure_metrics:
        _draw_nearest_defender_link(ax, pressure_metrics, annotate=True)

    ax.annotate(
        "",
        xy=(end[0], end[1]),
        xytext=(start[0], start[1]),
        arrowprops={"arrowstyle": "-|>", "linewidth": 2.4, "color": "#111111"},
        zorder=7,
    )
    ax.scatter(
        [end[0]],
        [end[1]],
        s=145,
        facecolors="none",
        edgecolors="#111111",
        linewidths=1.8,
        zorder=7,
    )
    ax.annotate(
        "Pass target",
        xy=(end[0], end[1]),
        xytext=(6, 10),
        textcoords="offset points",
        fontsize=8.5,
        color="#111111",
        zorder=8,
    )
    ax.annotate(
        "Attack direction",
        xy=(29, 74),
        xytext=(8, 74),
        arrowprops={"arrowstyle": "-|>", "linewidth": 1.5, "color": "#222222"},
        ha="left",
        va="center",
        fontsize=9,
        zorder=8,
    )

    passer = _nested_name(event, "player") or "Unknown passer"
    recipient = _nested_name(pass_data, "recipient") or "Unknown recipient"
    minute = event.get("minute", "?")
    second = int(event.get("second", 0) or 0)
    pressure_label = "under pressure" if event.get("under_pressure") else "not under pressure"
    distance_label = ""
    if pressure_metrics:
        distance_label = (
            f" | nearest defender "
            f"{float(pressure_metrics['nearest_defender_distance_m']):.2f} m"
        )
    ax.set_title(
        f"Bayer Leverkusen StatsBomb 360 Pass Frame\n"
        f"{passer} to {recipient} | {minute}:{second:02d} | "
        f"{pressure_label}{distance_label}",
        fontsize=15,
        pad=14,
    )
    ax.text(
        60,
        84,
        f"Data: StatsBomb Open Data | snapshot: {DEFAULT_CONFIG.statsbomb_360_commit}",
        ha="center",
        va="center",
        fontsize=8.5,
    )
    ax.legend(
        handles=_freeze_frame_legend_handles(include_nearest=bool(pressure_metrics)),
        loc="upper left",
        framealpha=0.94,
    )
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return output


def plot_pass_pressure_comparison(
    cases: Sequence[tuple[Mapping[str, Any], Mapping[str, Any]]],
    comparison: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """Plot three matched pass events across geometric pressure conditions."""
    if len(cases) != 3 or len(comparison) != 3:
        raise ValueError("The pressure comparison requires exactly three pass cases.")

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(17, 8.2))
    band_titles = {
        "high": ("High geometric pressure", "#c62828"),
        "medium": ("Medium geometric pressure", "#ef6c00"),
        "low": ("Low geometric pressure", "#2e7d32"),
    }

    for ax, (event, frame), (_, row) in zip(axes, cases, comparison.iterrows()):
        _draw_pitch(ax)
        ax.set_xlim(75, 120)
        ax.set_ylim(80, 0)
        ax.set_xlabel("")
        ax.set_ylabel("")
        _draw_visible_area(ax, frame.get("visible_area"))
        _draw_comparison_players(ax, frame)

        pass_data = event.get("pass") or {}
        start = event.get("location") or []
        end = pass_data.get("end_location") or []
        ax.annotate(
            "",
            xy=(end[0], end[1]),
            xytext=(start[0], start[1]),
            arrowprops={"arrowstyle": "-|>", "linewidth": 2.1, "color": "#111111"},
            zorder=8,
        )
        ax.scatter(
            [end[0]],
            [end[1]],
            s=110,
            facecolors="none",
            edgecolors="#111111",
            linewidths=1.6,
            zorder=8,
        )
        _draw_nearest_defender_link(ax, row.to_dict(), annotate=False)

        band = str(row["distance_pressure_band"])
        band_title, title_color = band_titles[band]
        minute = int(row["minute"])
        second = int(row["second"])
        ax.set_title(
            f"{band_title}\n"
            f"{row['passer']} to {row['recipient']} | {minute}:{second:02d}",
            color=title_color,
            fontsize=11.5,
            fontweight="bold",
            pad=10,
        )
        flag = "Yes" if bool(row["statsbomb_under_pressure"]) else "No"
        ax.text(
            97.5,
            77.2,
            f"Nearest defender: {float(row['nearest_defender_distance_m']):.2f} m\n"
            f"StatsBomb under_pressure: {flag}",
            ha="center",
            va="bottom",
            fontsize=8.5,
            bbox={"facecolor": "white", "edgecolor": "#cccccc", "alpha": 0.9, "pad": 3},
            zorder=10,
        )

    fig.suptitle(
        "Bayer Leverkusen Completed Ground-Pass Box Entries\n"
        "Nearest-defender distance comparison at the pass moment",
        fontsize=16,
        y=0.97,
    )
    fig.legend(
        handles=_freeze_frame_legend_handles(include_nearest=True),
        loc="lower center",
        bbox_to_anchor=(0.5, 0.015),
        ncol=6,
        framealpha=0.96,
        fontsize=9,
    )
    fig.text(
        0.5,
        0.075,
        f"Data: StatsBomb Open Data | snapshot: {DEFAULT_CONFIG.statsbomb_360_commit} | "
        "metres estimated by scaling 120 x 80 coordinates to 105 x 68",
        ha="center",
        fontsize=8.5,
    )
    fig.subplots_adjust(left=0.025, right=0.985, top=0.84, bottom=0.13, wspace=0.08)
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return output


def _draw_pass_arrows(ax, frame: pd.DataFrame, color: str, alpha: float, linestyle: str) -> None:
    """Draw pass arrows for a subset of pass events."""
    for _, row in frame.iterrows():
        if pd.isna(row["location_x"]) or pd.isna(row["location_y"]) or pd.isna(row["end_location_x"]) or pd.isna(row["end_location_y"]):
            continue
        ax.annotate(
            "",
            xy=(row["end_location_x"], row["end_location_y"]),
            xytext=(row["location_x"], row["location_y"]),
            arrowprops={"arrowstyle": "->", "linewidth": 0.8, "color": color, "alpha": alpha, "linestyle": linestyle},
            zorder=3,
        )


def _pass_legend_handles() -> list[Line2D]:
    """Return proxy handles for pass-map legend entries."""
    return [
        Line2D([0], [0], color="#1f77b4", lw=2, linestyle="-", label="Completed pass"),
        Line2D([0], [0], color="#d62728", lw=2, linestyle="--", label="Incomplete pass"),
    ]


def _freeze_frame_legend_handles(include_nearest: bool = False) -> list[Line2D]:
    """Return stable legend handles for the 360 player roles."""
    handles = [
        Line2D([0], [0], marker="*", color="none", markerfacecolor="#1565c0", markeredgecolor="white", markersize=13, label="Passer"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#1565c0", markeredgecolor="white", markersize=8, label="Teammate"),
        Line2D([0], [0], marker="s", color="none", markerfacecolor="#c62828", markeredgecolor="white", markersize=8, label="Opponent"),
        Line2D([0], [0], marker="D", color="none", markerfacecolor="#f9a825", markeredgecolor="white", markersize=8, label="Goalkeeper"),
        Line2D([0], [0], color="#666666", lw=1.2, linestyle="--", label="Visible area"),
    ]
    if include_nearest:
        handles.append(
            Line2D(
                [0],
                [0],
                marker="o",
                color="#d32f2f",
                markerfacecolor="none",
                markersize=10,
                linestyle="--",
                label="Nearest defender",
            )
        )
    return handles


def _draw_comparison_players(ax, freeze_frame: Mapping[str, Any]) -> None:
    """Draw anonymous 360 player roles for a comparison panel."""
    for player in freeze_frame.get("freeze_frame") or []:
        location = player.get("location") or []
        if len(location) < 2:
            continue
        teammate = bool(player.get("teammate"))
        actor = bool(player.get("actor"))
        keeper = bool(player.get("keeper"))
        color = "#f9a825" if keeper else ("#1565c0" if teammate else "#c62828")
        marker = "*" if actor else ("D" if keeper else ("o" if teammate else "s"))
        size = 190 if actor else (90 if keeper else 66)
        ax.scatter(
            [location[0]],
            [location[1]],
            s=size,
            marker=marker,
            c=color,
            edgecolors="white",
            linewidths=1.0,
            zorder=6,
        )


def _draw_nearest_defender_link(
    ax,
    pressure_metrics: Mapping[str, Any],
    annotate: bool,
) -> None:
    """Draw the passer-to-nearest-defender segment and highlight the opponent."""
    passer_x = float(pressure_metrics["passer_x"])
    passer_y = float(pressure_metrics["passer_y"])
    defender_x = float(pressure_metrics["nearest_defender_x"])
    defender_y = float(pressure_metrics["nearest_defender_y"])
    distance_m = float(pressure_metrics["nearest_defender_distance_m"])
    ax.plot(
        [passer_x, defender_x],
        [passer_y, defender_y],
        color="#d32f2f",
        linewidth=1.6,
        linestyle="--",
        zorder=8,
    )
    ax.scatter(
        [defender_x],
        [defender_y],
        s=190,
        facecolors="none",
        edgecolors="#d32f2f",
        linewidths=2.0,
        zorder=9,
    )
    if annotate:
        midpoint_x = (passer_x + defender_x) / 2
        midpoint_y = (passer_y + defender_y) / 2
        ax.annotate(
            f"{distance_m:.2f} m",
            xy=(midpoint_x, midpoint_y),
            xytext=(-34, -18),
            textcoords="offset points",
            fontsize=8.5,
            color="#b71c1c",
            fontweight="bold",
            bbox={"facecolor": "white", "edgecolor": "#ef9a9a", "alpha": 0.92, "pad": 2},
            zorder=10,
        )


def _draw_visible_area(ax, visible_area: Any) -> None:
    """Draw the StatsBomb 360 visible-area polygon when available."""
    if not isinstance(visible_area, list) or len(visible_area) < 6 or len(visible_area) % 2:
        return
    points = np.asarray(visible_area, dtype=float).reshape(-1, 2)
    polygon = Polygon(
        points,
        closed=True,
        facecolor="#90caf9",
        edgecolor="#666666",
        linewidth=1.2,
        linestyle="--",
        alpha=0.12,
        zorder=2,
    )
    ax.add_patch(polygon)


def _nested_name(container: Mapping[str, Any], key: str) -> str | None:
    """Return a nested StatsBomb name field when available."""
    value = container.get(key)
    return value.get("name") if isinstance(value, Mapping) else None


def _new_pitch_figure():
    """Create a pitch figure, preferring mplsoccer when it is available."""
    try:
        from mplsoccer import Pitch
    except ImportError:
        fig, ax = plt.subplots(figsize=(12, 8))
        _draw_pitch(ax)
        return fig, ax

    pitch = Pitch(pitch_type="statsbomb", pitch_color="#f7f7f4", line_color="#222222", linewidth=1.1)
    return pitch.draw(figsize=(12, 8))


def _draw_pitch(ax) -> None:
    """Draw a simple 120 x 80 pitch using matplotlib."""
    ax.set_xlim(0, DEFAULT_CONFIG.pitch_length)
    ax.set_ylim(0, DEFAULT_CONFIG.pitch_width)
    ax.set_aspect("equal")
    ax.add_patch(plt.Rectangle((0, 0), 120, 80, fill=False, color="#222222", linewidth=1.2))
    ax.axvline(60, color="#222222", linewidth=1.0)
    ax.add_patch(plt.Rectangle((0, 18), 18, 44, fill=False, color="#222222", linewidth=1.0))
    ax.add_patch(plt.Rectangle((102, 18), 18, 44, fill=False, color="#222222", linewidth=1.0))
    ax.add_patch(plt.Rectangle((0, 30), 6, 20, fill=False, color="#222222", linewidth=0.9))
    ax.add_patch(plt.Rectangle((114, 30), 6, 20, fill=False, color="#222222", linewidth=0.9))
    ax.add_patch(plt.Circle((60, 40), 9.15, fill=False, color="#222222", linewidth=1.0))
    ax.set_xlabel("x")
    ax.set_ylabel("y")


def _title(chart_name: str, team: str | None) -> str:
    """Return a consistent chart title."""
    subject = team or "All Teams"
    return f"{subject} {chart_name}\n{DEFAULT_CONFIG.match_label}"


def _is_completed_pass(pass_outcome: pd.Series) -> pd.Series:
    """StatsBomb records completed passes with an empty pass_outcome."""
    outcome = pass_outcome.fillna("").astype(str).str.strip()
    return outcome.eq("") | outcome.str.lower().isin({"nan", "none", "null"})
