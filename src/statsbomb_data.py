"""Collect and standardize StatsBomb open-data for the World Cup sample."""

from __future__ import annotations

import argparse
import json
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

from .config import DEFAULT_CONFIG, REQUIRED_COLUMNS
from .data_loader import normalize_events
from .team_profiles import DEFAULT_SAMPLE_TEAMS, build_team_metadata


COMPETITION_ID = 43
WORLD_CUP_2022_SEASON_ID = 106
BASE_URLS = [
    "https://cdn.jsdelivr.net/gh/statsbomb/open-data@master/data",
    "https://raw.githubusercontent.com/statsbomb/open-data/master/data",
]
DEFAULT_TEMPLATE_ZIP = Path("/Users/hamiltonyoung/Desktop/科研-足球/未命名文件夹/open-data-master.zip")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for StatsBomb data collection."""
    parser = argparse.ArgumentParser(description="Collect selected 2022 World Cup group-stage data from StatsBomb open-data.")
    parser.add_argument("--competition", default="world_cup_2022", choices=["world_cup_2022"], help="Supported competition preset.")
    parser.add_argument("--stage", default="group", choices=["group"], help="Competition stage preset.")
    parser.add_argument("--teams", nargs="*", default=DEFAULT_SAMPLE_TEAMS, help="Teams to include when selecting matches.")
    parser.add_argument("--source", default="auto", choices=["auto", "remote", "local"], help="Read from remote URLs, local open-data, or local first then remote.")
    parser.add_argument("--open-data-root", default=None, help="Path to a usable StatsBomb open-data checkout or its data directory.")
    parser.add_argument("--raw-dir", default="data/raw/statsbomb_open_data", help="Directory for cached raw JSON files.")
    parser.add_argument("--processed-dir", default="data/processed", help="Directory for processed CSV outputs.")
    parser.add_argument("--template-zip", default=str(DEFAULT_TEMPLATE_ZIP), help="Optional zip path to inspect and report if unusable.")
    parser.add_argument("--sleep", type=float, default=0.05, help="Pause between remote event downloads.")
    return parser.parse_args()


def collect_worldcup_2022_group_stage(
    teams: list[str] | None = None,
    source: str = "auto",
    open_data_root: str | Path | None = None,
    raw_dir: str | Path = "data/raw/statsbomb_open_data",
    processed_dir: str | Path = "data/processed",
    template_zip: str | Path | None = DEFAULT_TEMPLATE_ZIP,
    sleep: float = 0.05,
) -> dict[str, Path | int | str]:
    """Collect, standardize, and save the selected 2022 World Cup group-stage dataset."""
    teams = teams or DEFAULT_SAMPLE_TEAMS
    raw_dir = Path(raw_dir)
    processed_dir = Path(processed_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    zip_status = inspect_template_zip(template_zip) if template_zip else ""
    local_data_root = _resolve_data_root(open_data_root) if open_data_root else None

    competitions = _load_json("competitions.json", raw_dir=raw_dir, source=source, local_data_root=local_data_root)
    competition = _find_worldcup_2022_competition(competitions)
    matches = _load_json(
        f"matches/{COMPETITION_ID}/{WORLD_CUP_2022_SEASON_ID}.json",
        raw_dir=raw_dir,
        source=source,
        local_data_root=local_data_root,
    )
    selected_matches = _select_group_stage_matches(matches, teams)
    if not selected_matches:
        raise RuntimeError("No 2022 World Cup group-stage matches found for the selected teams.")

    event_frames = []
    for match in selected_matches:
        match_id = match["match_id"]
        events_json = _load_json(
            f"events/{match_id}.json",
            raw_dir=raw_dir,
            source=source,
            local_data_root=local_data_root,
        )
        event_frames.append(_standardize_match_events(events_json, match, competition, teams))
        if sleep > 0:
            time.sleep(sleep)

    events = pd.concat(event_frames, ignore_index=True)
    events = events.sort_values(["match_id", "period", "minute", "second"]).reset_index(drop=True)

    match_counts = _count_team_matches(selected_matches, teams)
    metadata = build_team_metadata(teams=teams, match_counts=match_counts)
    matches_table = _matches_to_frame(selected_matches, teams)

    events_path = processed_dir / "worldcup_2022_group_stage_selected_events.csv"
    metadata_path = processed_dir / "team_sample_metadata.csv"
    matches_path = processed_dir / "worldcup_2022_group_stage_selected_matches.csv"

    events.to_csv(events_path, index=False)
    metadata.to_csv(metadata_path, index=False)
    matches_table.to_csv(matches_path, index=False)

    return {
        "events_path": events_path,
        "metadata_path": metadata_path,
        "matches_path": matches_path,
        "matches": len(selected_matches),
        "events": len(events),
        "zip_status": zip_status,
    }


def inspect_template_zip(path: str | Path | None) -> str:
    """Inspect a user-provided open-data zip and return a non-fatal status message."""
    if not path:
        return "no template zip provided"
    path = Path(path)
    if not path.exists():
        return f"template zip not found: {path}"
    if zipfile.is_zipfile(path):
        return f"template zip is readable: {path}"
    return f"template zip is not a readable zip and was skipped: {path}"


def _standardize_match_events(events_json: list[dict], match: dict, competition: dict, sample_teams: list[str]) -> pd.DataFrame:
    """Flatten one StatsBomb event JSON file into the project's standard columns."""
    raw = pd.json_normalize(events_json)
    raw["match_id"] = match["match_id"]
    raw["home_team"] = match.get("home_team", {}).get("home_team_name", "")
    raw["away_team"] = match.get("away_team", {}).get("away_team_name", "")
    raw["match_date"] = match.get("match_date", "")
    raw["competition_name"] = competition.get("competition_name", "FIFA World Cup")
    raw["season_name"] = competition.get("season_name", "2022")
    raw["competition_stage"] = match.get("competition_stage", {}).get("name", "")
    normalized = normalize_events(raw, config=DEFAULT_CONFIG, provider="statsbomb")
    normalized["team_in_sample"] = normalized["team"].isin(sample_teams)
    normalized["analysis_sample"] = "worldcup_2022_group_stage_selected_teams"
    return normalized


def _load_json(relative_path: str, raw_dir: Path, source: str, local_data_root: Path | None) -> list[dict]:
    """Load JSON from local open-data, cache, or remote source."""
    cache_path = raw_dir / relative_path
    if source in {"auto", "local"} and local_data_root:
        local_path = local_data_root / relative_path
        if local_path.exists():
            data = _read_json(local_path)
            _write_json(cache_path, data)
            return data

    if cache_path.exists():
        return _read_json(cache_path)

    if source == "local":
        raise FileNotFoundError(f"Local open-data file not found: {relative_path}")

    data = _download_json(relative_path)
    _write_json(cache_path, data)
    return data


def _download_json(relative_path: str) -> list[dict]:
    """Download JSON from StatsBomb open-data mirrors."""
    errors = []
    for base_url in BASE_URLS:
        url = f"{base_url}/{relative_path}"
        try:
            request = Request(url, headers={"User-Agent": "Mozilla/5.0 football-research"})
            with urlopen(request, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            errors.append(f"{url}: {exc}")
    raise RuntimeError("Could not download StatsBomb open-data JSON. " + " | ".join(errors))


def _select_group_stage_matches(matches: list[dict], teams: list[str]) -> list[dict]:
    """Select group-stage matches where either team is in the requested sample."""
    team_set = set(teams)
    selected = []
    seen_match_ids = set()
    for match in matches:
        stage = match.get("competition_stage", {}).get("name", "")
        home = match.get("home_team", {}).get("home_team_name", "")
        away = match.get("away_team", {}).get("away_team_name", "")
        if stage == "Group Stage" and (home in team_set or away in team_set):
            match_id = match["match_id"]
            if match_id not in seen_match_ids:
                selected.append(match)
                seen_match_ids.add(match_id)
    return selected


def _matches_to_frame(matches: list[dict], teams: list[str]) -> pd.DataFrame:
    """Create a compact selected-match table."""
    team_set = set(teams)
    rows = []
    for match in matches:
        home = match.get("home_team", {}).get("home_team_name", "")
        away = match.get("away_team", {}).get("away_team_name", "")
        rows.append(
            {
                "match_id": match.get("match_id"),
                "match_date": match.get("match_date", ""),
                "competition_stage": match.get("competition_stage", {}).get("name", ""),
                "home_team": home,
                "away_team": away,
                "sample_teams_in_match": "; ".join([team for team in [home, away] if team in team_set]),
            }
        )
    return pd.DataFrame(rows)


def _count_team_matches(matches: list[dict], teams: list[str]) -> dict[str, int]:
    """Count selected group-stage matches for each sample team."""
    counts = {team: 0 for team in teams}
    for match in matches:
        for team_key in ["home_team", "away_team"]:
            team = match.get(team_key, {}).get(f"{team_key}_name", "")
            if team in counts:
                counts[team] += 1
    return counts


def _find_worldcup_2022_competition(competitions: list[dict]) -> dict:
    """Locate the StatsBomb 2022 men's FIFA World Cup competition row."""
    for competition in competitions:
        if (
            competition.get("competition_id") == COMPETITION_ID
            and competition.get("season_id") == WORLD_CUP_2022_SEASON_ID
            and competition.get("competition_name") == "FIFA World Cup"
        ):
            return competition
    raise RuntimeError("Could not find StatsBomb FIFA World Cup 2022 competition metadata.")


def _resolve_data_root(path: str | Path | None) -> Path | None:
    """Resolve either an open-data checkout root or its nested data directory."""
    if not path:
        return None
    root = Path(path)
    if (root / "competitions.json").exists():
        return root
    if (root / "data" / "competitions.json").exists():
        return root / "data"
    return root


def _read_json(path: Path) -> list[dict]:
    """Read JSON from disk."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path: Path, data: list[dict]) -> None:
    """Write JSON to disk, creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)


def main() -> None:
    """Run StatsBomb data collection from the command line."""
    args = parse_args()
    result = collect_worldcup_2022_group_stage(
        teams=args.teams,
        source=args.source,
        open_data_root=args.open_data_root,
        raw_dir=args.raw_dir,
        processed_dir=args.processed_dir,
        template_zip=args.template_zip,
        sleep=args.sleep,
    )
    print("StatsBomb data collection complete")
    print(f"Matches: {result['matches']}")
    print(f"Events: {result['events']}")
    print(f"Events CSV: {result['events_path']}")
    print(f"Metadata CSV: {result['metadata_path']}")
    print(f"Matches CSV: {result['matches_path']}")
    print(result["zip_status"])
    print("Required columns present:", ", ".join(REQUIRED_COLUMNS))


if __name__ == "__main__":
    main()

