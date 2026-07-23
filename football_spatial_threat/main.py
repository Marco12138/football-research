"""One-command entry point for real StatsBomb data ingestion and visualization."""

from __future__ import annotations

from pathlib import Path

from src.data.download_statsbomb import MATCH_ID, download_match_files
from src.data.load_events import load_events
from src.data.validate_events import print_summary, validate_match_files, write_summary
from src.visualization.plot_pass_map import plot_leverkusen_completed_pass_map, plot_leverkusen_pass_heatmap


PROJECT_ROOT = Path(__file__).resolve().parent
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "statsbomb" / f"match_{MATCH_ID}"
FIGURE_DIR = PROJECT_ROOT / "outputs" / "figures"
LOG_DIR = PROJECT_ROOT / "outputs" / "logs"


def main() -> None:
    """Download data, validate events, and generate the first pass-map visualization."""
    print("Downloading or reading cached StatsBomb Open Data files...")
    paths = download_match_files(RAW_DIR)
    for name, path in paths.items():
        print(f"  {name}: {path}")

    print("\nLoading events...")
    events = load_events(paths["events.json"])
    summary = validate_match_files(RAW_DIR, events)
    summary_path = write_summary(summary, LOG_DIR / "match_3895158_summary.txt")
    print_summary(summary)
    print(f"Summary log: {summary_path}")

    pass_map_path = plot_leverkusen_completed_pass_map(
        events,
        FIGURE_DIR / "leverkusen_pass_map_3895158.png",
        dpi=300,
    )
    print(f"Pass map saved: {pass_map_path}")

    heatmap_path = plot_leverkusen_pass_heatmap(
        events,
        FIGURE_DIR / "leverkusen_pass_heatmap_3895158.png",
        dpi=300,
    )
    print(f"Optional pass heatmap saved: {heatmap_path}")


if __name__ == "__main__":
    main()
