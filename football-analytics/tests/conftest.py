"""Shared isolated fixtures for analytics and API tests."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

TEST_VAR = Path(tempfile.mkdtemp(prefix="football-analytics-tests-"))
os.environ["FOOTBALL_ANALYTICS_VAR_DIR"] = str(TEST_VAR)
os.environ["FOOTBALL_ANALYTICS_DATABASE_URL"] = (
    f"sqlite:///{TEST_VAR / 'tests.db'}"
)
os.environ["FOOTBALL_ANALYTICS_EVALUATION_DIR"] = str(
    TEST_VAR / "evaluation"
)


@pytest.fixture
def statsbomb_files(tmp_path: Path) -> dict[str, Path]:
    """Write a compact match with events, lineups, and matching360 frames."""
    events = [
        _event("e1", 1, 1, 0, 0, "Starting XI", "Home FC"),
        _event(
            "e2",
            2,
            1,
            0,
            10,
            "Pass",
            "Home FC",
            player=("Home One", 101),
            location=[30, 30],
            extra={
                "pass": {
                    "recipient": {"id": 102, "name": "Home Two"},
                    "end_location": [48, 34],
                    "height": {"id": 1, "name": "Ground Pass"},
                }
            },
        ),
        _event(
            "e3",
            3,
            1,
            0,
            20,
            "Carry",
            "Home FC",
            player=("Home Two", 102),
            location=[50, 34],
        ),
        _event(
            "e4",
            4,
            1,
            0,
            30,
            "Shot",
            "Home FC",
            player=("Home Two", 102),
            location=[105, 39],
            extra={"shot": {"outcome": {"id": 97, "name": "Goal"}, "statsbomb_xg": 0.35}},
        ),
        _event(
            "e5",
            5,
            2,
            46,
            0,
            "Pass",
            "Away FC",
            player=("Away One", 201),
            location=[40, 45],
            extra={
                "pass": {
                    "recipient": {"id": 202, "name": "Away Two"},
                    "end_location": [62, 42],
                    "outcome": {"id": 9, "name": "Incomplete"},
                }
            },
        ),
        _event(
            "e6",
            6,
            2,
            46,
            10,
            "Shot",
            "Away FC",
            player=("Away Two", 202),
            location=[100, 42],
            extra={"shot": {"outcome": {"id": 96, "name": "Saved"}, "statsbomb_xg": 0.12}},
        ),
    ]
    matches = [
        {
            "match_id": 1,
            "match_date": "2026-01-01",
            "kick_off": "12:00:00.000",
            "home_score": 1,
            "away_score": 0,
            "home_team": {"home_team_id": 10, "home_team_name": "Home FC"},
            "away_team": {"away_team_id": 20, "away_team_name": "Away FC"},
            "competition": {"competition_id": 1, "competition_name": "Test League"},
            "season": {"season_id": 1, "season_name": "2026"},
        }
    ]
    lineups = [
        {
            "team_name": "Home FC",
            "lineup": [
                {"player_id": 101, "player_name": "Home One", "jersey_number": 8, "positions": [{"position": "Center Midfield"}]},
                {"player_id": 102, "player_name": "Home Two", "jersey_number": 9, "positions": [{"position": "Center Forward"}]},
            ],
        },
        {
            "team_name": "Away FC",
            "lineup": [
                {"player_id": 201, "player_name": "Away One", "jersey_number": 5, "positions": [{"position": "Center Back"}]},
                {"player_id": 202, "player_name": "Away Two", "jersey_number": 11, "positions": [{"position": "Right Wing"}]},
            ],
        },
    ]
    three_sixty = [
        _frame("e2", [[30, 30], [48, 34]], [[36, 31], [56, 36]]),
        _frame("e4", [[105, 39], [94, 32]], [[101, 40], [112, 42]]),
        _frame("e5", [[40, 45], [62, 42]], [[45, 44], [68, 39]]),
        _frame("e6", [[100, 42], [90, 35]], [[96, 42], [108, 37]]),
    ]
    paths = {}
    for name, payload in {
        "events": events,
        "matches": matches,
        "lineups": lineups,
        "three_sixty": three_sixty,
    }.items():
        filename = "three-sixty.json" if name == "three_sixty" else f"{name}.json"
        path = tmp_path / filename
        path.write_text(json.dumps(payload), encoding="utf-8")
        paths[name] = path
    return paths


def _event(
    event_id: str,
    index: int,
    period: int,
    minute: int,
    second: int,
    event_type: str,
    team: str,
    player: tuple[str, int] | None = None,
    location: list[float] | None = None,
    extra: dict | None = None,
) -> dict:
    """Create a minimal nested StatsBomb event."""
    event = {
        "id": event_id,
        "index": index,
        "period": period,
        "minute": minute,
        "second": second,
        "timestamp": f"00:{minute:02d}:{second:02d}.000",
        "type": {"id": index, "name": event_type},
        "team": {"id": 10 if team == "Home FC" else 20, "name": team},
        "possession": 1 if period == 1 else 2,
        "play_pattern": {"id": 1, "name": "Regular Play"},
    }
    if player:
        event["player"] = {"id": player[1], "name": player[0]}
    if location:
        event["location"] = location
    event.update(extra or {})
    return event


def _frame(
    event_uuid: str,
    teammates: list[list[float]],
    opponents: list[list[float]],
) -> dict:
    """Create one anonymous StatsBomb360 freeze-frame."""
    players = [
        {
            "teammate": True,
            "actor": index == 0,
            "keeper": False,
            "location": location,
        }
        for index, location in enumerate(teammates)
    ]
    players.extend(
        {
            "teammate": False,
            "actor": False,
            "keeper": False,
            "location": location,
        }
        for location in opponents
    )
    return {
        "event_uuid": event_uuid,
        "freeze_frame": players,
        "visible_area": [0, 0, 120, 0, 120, 80, 0, 80],
    }
