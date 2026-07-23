"""Prediction figure generation."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def plot_score_matrix(matrix: list[list[float]], output_path: Path) -> Path:
    """Plot the 0-5 score probability matrix."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    values = np.array(matrix)
    fig, ax = plt.subplots(figsize=(7.2, 5.8))
    image = ax.imshow(values.T * 100, origin="lower", cmap="YlGnBu")
    ax.set_xlabel("France goals")
    ax.set_ylabel("Spain goals")
    ax.set_xticks(range(values.shape[0]))
    ax.set_yticks(range(values.shape[1]))
    ax.set_title("France vs Spain score probability matrix, 90 minutes")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            ax.text(i, j, f"{values[i, j] * 100:.1f}%", ha="center", va="center", fontsize=8)
    fig.colorbar(image, ax=ax, label="Probability (%)")
    fig.tight_layout()
    fig.savefig(output_path, dpi=220)
    plt.close(fig)
    return output_path


def plot_outcome_probabilities(outcomes: dict[str, float], simulation: dict[str, object], output_path: Path) -> Path:
    """Plot 90-minute outcomes and advancement probabilities."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    labels = ["France 90", "Draw/ET", "Spain 90", "France advance", "Spain advance"]
    values = [
        outcomes["france_win_90"],
        outcomes["draw_90"],
        outcomes["spain_win_90"],
        simulation["france_advance_probability"],
        simulation["spain_advance_probability"],
    ]
    colors = ["#2457a6", "#8c8c8c", "#b51f2a", "#2457a6", "#b51f2a"]
    fig, ax = plt.subplots(figsize=(8.4, 4.8))
    bars = ax.bar(labels, [value * 100 for value in values], color=colors)
    ax.set_ylim(0, max(60, max(values) * 120))
    ax.set_ylabel("Probability (%)")
    ax.set_title("Outcome probabilities")
    ax.bar_label(bars, labels=[f"{value * 100:.1f}%" for value in values], padding=3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=220)
    plt.close(fig)
    return output_path


def plot_threat_grid(scenario_grid: dict[str, object], output_path: Path, title: str) -> Path:
    """Plot a scenario effective-threat heatmap with simulated player locations."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    threat = scenario_grid["effective_threat_grid"]
    x_grid = scenario_grid["x_grid"]
    y_grid = scenario_grid["y_grid"]
    frame = scenario_grid["frame_after"]
    fig, ax = plt.subplots(figsize=(8.8, 5.6))
    image = ax.contourf(x_grid, y_grid, threat, levels=18, cmap="magma")
    attackers = frame.loc[frame["role"].eq("attacker")]
    defenders = frame.loc[frame["role"].eq("defender")]
    ax.scatter(attackers["x"], attackers["y"], c="#2ca25f", s=70, edgecolor="white", label="attackers")
    ax.scatter(defenders["x"], defenders["y"], c="#de2d26", s=70, edgecolor="white", label="defenders")
    _draw_pitch(ax)
    ax.set_title(title)
    ax.legend(loc="upper left", frameon=False)
    fig.colorbar(image, ax=ax, label="Effective threat")
    fig.tight_layout()
    fig.savefig(output_path, dpi=220)
    plt.close(fig)
    return output_path


def plot_tactical_comparison(adjustments: dict[str, object], output_path: Path) -> Path:
    """Plot tactical adjustment components."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    components = list(adjustments["france"]["components"].keys())
    france = [adjustments["france"]["components"][component] * 100 for component in components]
    spain = [adjustments["spain"]["components"][component] * 100 for component in components]
    x = np.arange(len(components))
    width = 0.38
    fig, ax = plt.subplots(figsize=(9.2, 5.0))
    ax.bar(x - width / 2, france, width, label="France", color="#2457a6")
    ax.bar(x + width / 2, spain, width, label="Spain", color="#b51f2a")
    ax.axhline(0, color="#333333", linewidth=0.8)
    ax.set_ylabel("Lambda adjustment (%)")
    ax.set_title("Capped tactical adjustment components")
    ax.set_xticks(x)
    ax.set_xticklabels([component.replace("_adjustment", "").replace("_", "\n") for component in components])
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(output_path, dpi=220)
    plt.close(fig)
    return output_path


def _draw_pitch(ax) -> None:
    ax.set_xlim(0, 120)
    ax.set_ylim(0, 80)
    ax.set_aspect("equal")
    ax.plot([0, 120, 120, 0, 0], [0, 0, 80, 80, 0], color="white", linewidth=1.0)
    ax.plot([60, 60], [0, 80], color="white", linewidth=0.8)
    ax.plot([102, 120, 120, 102, 102], [18, 18, 62, 62, 18], color="white", linewidth=0.8)
    ax.plot([0, 18, 18, 0, 0], [18, 18, 62, 62, 18], color="white", linewidth=0.8)
    ax.set_xlabel("Pitch x")
    ax.set_ylabel("Pitch y")

