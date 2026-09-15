"""Plot honest source-separated closeout and target-dynamics comparisons."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def plot_results(destination: Path, summary: dict) -> None:
    """Render full-horizon RMSE and source-specific gains without omitting losses."""
    data = pd.DataFrame(summary["target_summary"])
    data = data[(data.state == "all") & (data.baseline == "strong_intercept")]
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for model in ("cv", "strong_intercept", "region", "ball_only", "opponent_only", "multi_anchor"):
        rows = data[data.model == model].sort_values("horizon_seconds")
        ax.plot(rows.horizon_seconds, rows.candidate_rmse, marker="o", label=model)
    ax.set(xlabel="Prediction horizon (seconds)", ylabel="Mean held-out 2D RMSE (metres)", title="Metrica: frozen-target feasibility / 3 held-out matches")
    ax.set_xticks([1, 2, 3]); ax.legend(fontsize=8); ax.grid(alpha=.2)
    fig.text(.02, .005, "Data: Metrica Sports sample data. Exploratory; not player intention or tactical quality.", fontsize=8)
    fig.savefig(destination/"figures/target_rmse.png", dpi=180); plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained", sharey=True)
    for ax, source in zip(axes, ("Metrica", "SkillCorner")):
        rows = [r for r in summary["closeout_summary"] if r["source"] == source and r["state"] == "all"]
        ax.bar([r["comparison"] for r in rows], [r["mean_fold_gain_pct"] for r in rows], color="#247d83")
        ax.axhline(0, color="#333333", lw=.8); ax.set(title=source, xlabel="Comparison (distinct baselines)")
    axes[0].set_ylabel("Mean held-out RMSE improvement (%)")
    fig.suptitle("A/B/C/D preserved; E = joint intercept + refitted interactions")
    fig.savefig(destination/"figures/closeout_gain.png", dpi=180); plt.close(fig)
