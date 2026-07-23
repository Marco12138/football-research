"""Configuration for the single-match football data MVP."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProjectConfig:
    """Project-wide paths, pitch dimensions, and default match metadata."""

    pitch_length: float = 120.0
    pitch_width: float = 80.0
    physical_pitch_length_m: float = 105.0
    physical_pitch_width_m: float = 68.0
    pressure_high_max_m: float = 2.0
    pressure_medium_max_m: float = 4.0
    pressure_sensitivity_min_m: float = 1.5
    pressure_sensitivity_max_m: float = 5.0
    pressure_sensitivity_step_m: float = 0.25
    match_id: int = 3895158
    team_for_plots: str = "Bayer Leverkusen"
    opponent: str = "Borussia Dortmund"
    match_date: str = "2023-12-03"
    match_label: str = "Bayer Leverkusen vs Borussia Dortmund | 3 December 2023"
    events_url: str = (
        "https://raw.githubusercontent.com/statsbomb/open-data/"
        "533862946a73/data/events/3895158.json"
    )
    statsbomb_360_commit: str = "533862946a73"
    three_sixty_url: str = (
        "https://raw.githubusercontent.com/statsbomb/open-data/"
        "533862946a73/data/three-sixty/3895158.json"
    )
    selected_pass_event_id: str = "9a617481-54c1-4e2b-924d-77932b3e49ae"
    comparison_pass_event_ids: tuple[str, str, str] = (
        "9a617481-54c1-4e2b-924d-77932b3e49ae",
        "29b4277f-1839-4869-8636-97fc53f88be0",
        "4f78f1ae-5ce7-45dd-b477-1b829b50c6d2",
    )


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
FIGURE_DIR = PROJECT_ROOT / "outputs" / "figures"
TABLE_DIR = PROJECT_ROOT / "outputs" / "tables"

DEFAULT_CONFIG = ProjectConfig()
