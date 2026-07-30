"""Download and cache the pinned public sample match."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import requests

from ..settings import Settings


SAMPLE_ID = "leverkusen-dortmund-3895158"


def prepare_sample_inputs(
    settings: Settings,
    destination: str | Path,
) -> dict[str, Any]:
    """Download pinned sample files once and copy them into analysis inputs."""
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=True)
    base = (
        "https://raw.githubusercontent.com/statsbomb/open-data/"
        f"{settings.sample_commit}/data"
    )
    urls = {
        "events": f"{base}/events/{settings.sample_match_id}.json",
        "matches": f"{base}/matches/9/281.json",
        "lineups": f"{base}/lineups/{settings.sample_match_id}.json",
        "three_sixty": f"{base}/three-sixty/{settings.sample_match_id}.json",
    }
    inputs: dict[str, Any] = {}
    for key, url in urls.items():
        filename = "three-sixty.json" if key == "three_sixty" else f"{key}.json"
        cached = settings.sample_cache_dir / filename
        if not cached.exists():
            _download_json(url, cached)
        else:
            _validate_json(cached)
        destination_path = target / filename
        shutil.copy2(cached, destination_path)
        inputs[key] = str(destination_path)
    inputs["provenance"] = {
        "provider": "StatsBomb",
        "competition": "Bundesliga",
        "season": "2023/2024",
        "source_url": (
            "https://github.com/statsbomb/open-data/tree/"
            f"{settings.sample_commit}"
        ),
        "downloaded_at": None,
        "license_or_terms": (
            "StatsBomb Open Data terms; cite StatsBomb when publishing."
        ),
        "data_level": "events_and_freeze_frames",
        "historical_proxy": False,
        "public_distribution_allowed": True,
        "source_version": settings.sample_commit,
        "known_limitations": [
            "StatsBomb 360 contains event-time freeze frames, not continuous tracking."
        ],
    }
    return inputs


def _download_json(url: str, output: Path) -> None:
    """Download valid JSON atomically with a clear network error."""
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError(f"Failed to prepare sample data from {url}: {exc}") from exc
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary.replace(output)


def _validate_json(path: Path) -> None:
    """Raise when a cached sample file is malformed."""
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cached sample is invalid JSON: {path}") from exc
