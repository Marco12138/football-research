"""Data acquisition and prematch filtering."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from .config import MatchConfig, SourceConfig


def fetch_results_csv(source: SourceConfig, output_path: Path) -> tuple[pd.DataFrame, dict[str, str]]:
    """Download the international results CSV and cache the exact input file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    retrieved_at = datetime.now(timezone.utc).isoformat()
    response = requests.get(source.results_csv_url, timeout=30)
    response.raise_for_status()
    output_path.write_bytes(response.content)
    results = pd.read_csv(output_path)
    results["date"] = pd.to_datetime(results["date"], utc=True)
    results["home_score"] = pd.to_numeric(results["home_score"], errors="coerce")
    results["away_score"] = pd.to_numeric(results["away_score"], errors="coerce")
    metadata = {
        "source_name": source.results_source_name,
        "url": source.results_csv_url,
        "retrieved_at_utc": retrieved_at,
        "cached_path": str(output_path),
        "rows": str(len(results)),
    }
    return results, metadata


def filter_completed_prematch_results(results: pd.DataFrame, match: MatchConfig) -> tuple[pd.DataFrame, dict[str, str]]:
    """Keep only completed matches whose date is safely before the target match date."""
    has_score = results["home_score"].notna() & results["away_score"].notna()
    in_window = (results["date"] >= match.data_start) & (results["date"] < match.kickoff_utc)
    coarse_date_guard = results["date"].dt.date < match.kickoff_utc.date()
    filtered = results.loc[has_score & in_window & coarse_date_guard].copy()
    filtered["neutral"] = filtered["neutral"].astype(str).str.upper().eq("TRUE")
    guard = {
        "data_start_utc": match.data_start.isoformat(),
        "data_cutoff_utc": match.kickoff_utc.isoformat(),
        "coarse_date_guard": "Excluded every result dated on or after kickoff date because the source is date-granular.",
        "max_match_date_used": filtered["date"].max().date().isoformat() if len(filtered) else "NONE",
        "completed_rows_used": str(len(filtered)),
    }
    return filtered, guard


def build_source_manifest(
    source: SourceConfig,
    results_metadata: dict[str, str],
    guard: dict[str, str],
) -> list[dict[str, object]]:
    """Return the source manifest written into JSON and Markdown outputs."""
    return [
        {
            "name": results_metadata["source_name"],
            "url": results_metadata["url"],
            "retrieved_at_utc": results_metadata["retrieved_at_utc"],
            "used_as_model_input": True,
            "notes": "National-team match dates, teams, scores, tournament labels, venues and neutral flags.",
            "guard": guard,
        },
        {
            "name": "FIFA match centre",
            "url": source.fifa_match_centre_url,
            "retrieved_at_utc": results_metadata["retrieved_at_utc"],
            "used_as_model_input": False,
            "notes": "Fixture metadata cross-check: France vs Spain, FIFA World Cup semi-final, Dallas Stadium, 2026-07-14 19:00 UTC.",
        },
        {
            "name": "World Football Elo Ratings",
            "url": source.world_football_elo_url,
            "retrieved_at_utc": results_metadata["retrieved_at_utc"],
            "used_as_model_input": False,
            "notes": f"External rating snapshot for audit only: {source.external_elo_snapshot}. Internal Elo is computed from the results CSV.",
        },
        {
            "name": "AP prematch preview",
            "url": source.ap_preview_url,
            "retrieved_at_utc": results_metadata["retrieved_at_utc"],
            "used_as_model_input": False,
            "notes": "Prematch context and tournament form cross-check; not used to set lambdas.",
        },
        {
            "name": "FourFourTwo World Cup scores page",
            "url": source.fourfourtwo_scores_url,
            "retrieved_at_utc": results_metadata["retrieved_at_utc"],
            "used_as_model_input": False,
            "notes": "Public score cross-check for recent World Cup knockout results; not used if absent from CSV input.",
        },
        {
            "name": "Team-news preview",
            "url": source.team_news_url,
            "retrieved_at_utc": results_metadata["retrieved_at_utc"],
            "used_as_model_input": False,
            "notes": "Prematch availability note; final official lineups are marked unavailable.",
        },
        {
            "name": "Public betting-odds article",
            "url": source.market_odds_url,
            "retrieved_at_utc": results_metadata["retrieved_at_utc"],
            "used_as_model_input": False,
            "notes": "External market comparison only; default model does not calibrate with market odds.",
        },
    ]


def config_as_report_dict(match: MatchConfig, source: SourceConfig) -> dict[str, object]:
    """Serialize stable config context for JSON output."""
    payload = asdict(match)
    payload["kickoff_utc"] = match.kickoff_utc.isoformat()
    payload["data_start"] = match.data_start.isoformat()
    payload["source_urls"] = {
        "results_csv_url": source.results_csv_url,
        "fifa_match_centre_url": source.fifa_match_centre_url,
        "world_football_elo_url": source.world_football_elo_url,
    }
    return payload

