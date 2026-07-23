"""Download and cache the selected StatsBomb Open Data match files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests


MATCH_ID = 3895158
COMPETITION_ID = 9
SEASON_ID = 281

STATSBOMB_URLS = {
    "matches.json": f"https://raw.githubusercontent.com/statsbomb/open-data/master/data/matches/{COMPETITION_ID}/{SEASON_ID}.json",
    "events.json": f"https://raw.githubusercontent.com/statsbomb/open-data/master/data/events/{MATCH_ID}.json",
    "lineups.json": f"https://raw.githubusercontent.com/statsbomb/open-data/master/data/lineups/{MATCH_ID}.json",
    "three-sixty.json": f"https://raw.githubusercontent.com/statsbomb/open-data/master/data/three-sixty/{MATCH_ID}.json",
}


def download_match_files(output_dir: str | Path, force: bool = False, timeout: int = 30) -> dict[str, Path]:
    """Download matches, events, lineups, and 360 JSON files with local caching.

    Args:
        output_dir: Directory where the four JSON files will be stored.
        force: If True, redownload files even when cached copies exist.
        timeout: HTTP timeout in seconds.

    Returns:
        Mapping from logical file name to local path.

    Raises:
        RuntimeError: If a request fails, returns a non-200 status, or produces invalid JSON.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    downloaded: dict[str, Path] = {}
    for filename, url in STATSBOMB_URLS.items():
        local_path = output_path / filename
        if local_path.exists() and not force:
            _read_json(local_path)
            downloaded[filename] = local_path
            continue
        payload = _download_json(url, timeout=timeout)
        local_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        downloaded[filename] = local_path
    return downloaded


def _download_json(url: str, timeout: int) -> Any:
    """Download one URL and validate that the response body is JSON."""
    try:
        response = requests.get(url, timeout=timeout)
    except requests.RequestException as exc:
        raise RuntimeError(f"Network error while downloading {url}: {exc}") from exc
    if response.status_code != 200:
        raise RuntimeError(f"Failed to download {url}: HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        snippet = response.text[:200].replace("\n", " ")
        raise RuntimeError(f"Downloaded content is not valid JSON from {url}. First bytes: {snippet!r}") from exc


def _read_json(path: Path) -> Any:
    """Read and validate one cached JSON file."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cached file is not valid JSON: {path}") from exc


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[2]
    target_dir = project_root / "data" / "raw" / "statsbomb" / f"match_{MATCH_ID}"
    paths = download_match_files(target_dir)
    for name, path in paths.items():
        print(f"{name}: {path}")
