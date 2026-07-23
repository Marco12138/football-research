"""Pass-map visualizations for the selected StatsBomb match."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


LEVERKUSEN = "Bayer Leverkusen"
MATCH_TITLE = "Bayer Leverkusen Completed Passes\nvs Borussia Dortmund | 3 December 2023"


def plot_leverkusen_completed_pass_map(events: pd.DataFrame, output_path: str | Path, dpi: int = 300) -> Path:
    """Plot Bayer Leverkusen completed passes with start/end arrows."""
    passes = select_completed_passes(events, LEVERKUSEN)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        _plot_with_mplsoccer(passes, path, dpi)
    except ImportError:
        _plot_with_matplotlib_fallback(passes, path, dpi)
    return path


def plot_leverkusen_pass_heatmap(events: pd.DataFrame, output_path: str | Path, dpi: int = 300) -> Path:
    """Plot a simple two-dimensional heatmap of Bayer Leverkusen completed-pass origins."""
    passes = select_completed_passes(events, LEVERKUSEN)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 8))
    _draw_simple_pitch(ax)
    heatmap, xedges, yedges = np.histogram2d(
        passes["location_x"].dropna(),
        passes["location_y"].dropna(),
        bins=[24, 16],
        range=[[0, 120], [0, 80]],
    )
    image = ax.imshow(
        heatmap.T,
        extent=[xedges[0], xedges[-1], yedges[0], yedges[-1]],
        origin="lower",
        cmap="Reds",
        alpha=0.72,
    )
    ax.set_title("Bayer Leverkusen Completed Pass Origins\nvs Borussia Dortmund | 3 December 2023", fontsize=14)
    ax.text(60, -5, "Data: StatsBomb Open Data", ha="center", va="center", fontsize=9)
    fig.colorbar(image, ax=ax, fraction=0.035, pad=0.03, label="Completed pass origins")
    plt.tight_layout()
    fig.savefig(path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return path


def select_completed_passes(events: pd.DataFrame, team: str) -> pd.DataFrame:
    """Return completed pass events for one team."""
    passes = events[
        events["team"].eq(team)
        & events["event_type"].eq("Pass")
        & events["pass_outcome"].isna()
        & events["location_x"].notna()
        & events["location_y"].notna()
        & events["pass_end_x"].notna()
        & events["pass_end_y"].notna()
    ].copy()
    return passes.reset_index(drop=True)


def _plot_with_mplsoccer(passes: pd.DataFrame, output_path: Path, dpi: int) -> None:
    """Plot a pass map using mplsoccer."""
    from mplsoccer import Pitch

    pitch = Pitch(pitch_type="statsbomb", pitch_color="white", line_color="#222222", linewidth=1.2)
    fig, ax = pitch.draw(figsize=(12, 8))
    pitch.arrows(
        passes["location_x"],
        passes["location_y"],
        passes["pass_end_x"],
        passes["pass_end_y"],
        ax=ax,
        width=1.4,
        headwidth=4,
        headlength=4,
        color="#D71920",
        alpha=0.45,
        zorder=3,
    )
    pitch.scatter(
        passes["location_x"],
        passes["location_y"],
        ax=ax,
        s=10,
        color="#111111",
        alpha=0.32,
        zorder=4,
    )
    ax.set_title(MATCH_TITLE, fontsize=15, pad=16)
    ax.text(60, -4, "Data: StatsBomb Open Data", ha="center", va="center", fontsize=9)
    fig.savefig(output_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def _plot_with_matplotlib_fallback(passes: pd.DataFrame, output_path: Path, dpi: int) -> None:
    """Plot a pass map with a simple matplotlib pitch fallback."""
    fig, ax = plt.subplots(figsize=(12, 8))
    _draw_simple_pitch(ax)
    for _, row in passes.iterrows():
        ax.annotate(
            "",
            xy=(row["pass_end_x"], row["pass_end_y"]),
            xytext=(row["location_x"], row["location_y"]),
            arrowprops={"arrowstyle": "->", "linewidth": 0.8, "color": "#D71920", "alpha": 0.42},
            zorder=3,
        )
    ax.scatter(passes["location_x"], passes["location_y"], s=10, c="#111111", alpha=0.32, zorder=4)
    ax.set_title(MATCH_TITLE, fontsize=15, pad=16)
    ax.text(60, -5, "Data: StatsBomb Open Data", ha="center", va="center", fontsize=9)
    plt.tight_layout()
    fig.savefig(output_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def _draw_simple_pitch(ax) -> None:
    """Draw a simplified StatsBomb 120 x 80 pitch."""
    ax.set_xlim(0, 120)
    ax.set_ylim(0, 80)
    ax.set_aspect("equal")
    ax.add_patch(plt.Rectangle((0, 0), 120, 80, fill=False, color="#222222", linewidth=1.2))
    ax.axvline(60, color="#222222", linewidth=1.0)
    ax.add_patch(plt.Rectangle((0, 18), 18, 44, fill=False, color="#222222", linewidth=1.0))
    ax.add_patch(plt.Rectangle((102, 18), 18, 44, fill=False, color="#222222", linewidth=1.0))
    ax.add_patch(plt.Rectangle((0, 30), 6, 20, fill=False, color="#222222", linewidth=0.9))
    ax.add_patch(plt.Rectangle((114, 30), 6, 20, fill=False, color="#222222", linewidth=0.9))
    ax.add_patch(plt.Circle((60, 40), 9.15, fill=False, color="#222222", linewidth=1.0))
    ax.arrow(8, 74, 16, 0, width=0.4, head_width=2.2, head_length=3.0, color="#111111", length_includes_head=True)
    ax.text(8, 76, "Attack direction", fontsize=9)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
