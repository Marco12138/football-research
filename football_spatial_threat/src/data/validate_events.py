"""Validation and summary utilities for the selected StatsBomb match."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


EXPECTED_MATCH_ID = 3895158
EXPECTED_HOME_TEAM = "Bayer Leverkusen"
EXPECTED_AWAY_TEAM = "Borussia Dortmund"
EXPECTED_MATCH_DATE = "2023-12-03"


def validate_match_files(raw_dir: str | Path, events: pd.DataFrame) -> dict[str, Any]:
    """Validate match identity and summarize event data."""
    raw_path = Path(raw_dir)
    matches = _read_json(raw_path / "matches.json")
    match = _find_match(matches, EXPECTED_MATCH_ID)
    home_team = _safe_nested(match, "home_team", "home_team_name")
    away_team = _safe_nested(match, "away_team", "away_team_name")
    match_date = match.get("match_date")
    if home_team != EXPECTED_HOME_TEAM or away_team != EXPECTED_AWAY_TEAM:
        raise ValueError(f"Unexpected match teams: {home_team} vs {away_team}")
    if match_date != EXPECTED_MATCH_DATE:
        raise ValueError(f"Unexpected match date: {match_date}")

    event_counts = events["event_type"].value_counts(dropna=False)
    passes = events[events["event_type"].eq("Pass")]
    completed_passes = passes[passes["pass_outcome"].isna()]
    three_sixty_path = raw_path / "three-sixty.json"
    three_sixty_loaded = False
    freeze_frame_count = 0
    if three_sixty_path.exists():
        three_sixty = _read_json(three_sixty_path)
        three_sixty_loaded = isinstance(three_sixty, list)
        freeze_frame_count = len(three_sixty) if three_sixty_loaded else 0

    return {
        "match_id": EXPECTED_MATCH_ID,
        "match_date": match_date,
        "home_team": home_team,
        "away_team": away_team,
        "score": f"{match.get('home_score')}-{match.get('away_score')}",
        "event_count": int(len(events)),
        "event_type_counts": event_counts.to_dict(),
        "pass_count": int(len(passes)),
        "completed_pass_count": int(len(completed_passes)),
        "three_sixty_loaded": three_sixty_loaded,
        "three_sixty_frame_count": int(freeze_frame_count),
    }


def write_summary(summary: dict[str, Any], output_path: str | Path) -> Path:
    """Write a readable data summary log."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "StatsBomb Open Data match summary",
        f"Match: {summary['home_team']} vs {summary['away_team']}",
        f"Date: {summary['match_date']}",
        f"Score: {summary['score']}",
        f"Match ID: {summary['match_id']}",
        f"Total events: {summary['event_count']}",
        f"Passes: {summary['pass_count']}",
        f"Completed passes: {summary['completed_pass_count']}",
        f"360 file loaded: {summary['three_sixty_loaded']}",
        f"360 freeze-frame rows: {summary['three_sixty_frame_count']}",
        "",
        "Event type counts:",
    ]
    for event_type, count in summary["event_type_counts"].items():
        lines.append(f"- {event_type}: {count}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def print_summary(summary: dict[str, Any]) -> None:
    """Print the most important validation outputs."""
    print(f"Match: {summary['home_team']} vs {summary['away_team']}")
    print(f"Date: {summary['match_date']} | Score: {summary['score']} | Match ID: {summary['match_id']}")
    print(f"Total events: {summary['event_count']}")
    print(f"Passes: {summary['pass_count']}")
    print(f"Completed passes: {summary['completed_pass_count']}")
    print(f"360 file loaded: {summary['three_sixty_loaded']} ({summary['three_sixty_frame_count']} freeze-frame rows)")
    print("Top event types:")
    for event_type, count in list(summary["event_type_counts"].items())[:10]:
        print(f"  {event_type}: {count}")


def _read_json(path: Path) -> Any:
    """Read one JSON file."""
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _find_match(matches: list[dict[str, Any]], match_id: int) -> dict[str, Any]:
    """Find one match object by match ID."""
    for match in matches:
        if int(match.get("match_id", -1)) == match_id:
            return match
    raise ValueError(f"Match {match_id} was not found in matches.json")


def _safe_nested(container: dict[str, Any], key: str, name_key: str) -> str | None:
    """Return a nested StatsBomb match-name field."""
    value = container.get(key)
    if isinstance(value, dict):
        return value.get(name_key)
    return None
