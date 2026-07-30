"""Internal domain objects shared by ingestion and analysis modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd


@dataclass
class MatchInfo:
    """Known metadata for one football match."""

    match_id: int | None
    home_team: str
    away_team: str
    match_date: str | None = None
    kick_off: str | None = None
    home_score: int | None = None
    away_score: int | None = None
    competition: str | None = None
    season: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return match metadata in API-ready form."""
        return {
            "match_id": self.match_id,
            "home_team": self.home_team,
            "away_team": self.away_team,
            "match_date": self.match_date,
            "kick_off": self.kick_off,
            "home_score": self.home_score,
            "away_score": self.away_score,
            "competition": self.competition,
            "season": self.season,
        }


@dataclass
class DatasetBundle:
    """Loaded and validated event, lineup, and freeze-frame data."""

    events: pd.DataFrame
    raw_events: list[dict[str, Any]]
    match: MatchInfo
    lineups: list[dict[str, Any]]
    three_sixty: dict[str, dict[str, Any]]
    capabilities: dict[str, bool]
    quality_issues: list[str] = field(default_factory=list)
    source_label: str = "StatsBomb Open Data"
    provenance: dict[str, Any] = field(default_factory=dict)
