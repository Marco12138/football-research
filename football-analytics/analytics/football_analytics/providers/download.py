"""User-triggered downloads for explicitly public football datasets."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests


STATSBOMB_COMMIT = "b0bc9f22dd77c206ddedc1d742893b3bbe64baec"
STATSBOMB_WC2022_MATCH_ID = 3869685
SKILLCORNER_MATCH_ID = 1886347
SKILLCORNER_COMMIT = "6f44036298f3eb15cb619ae44e8656a1f463fade"
METRICA_COMMIT = "e706dd506b360d69d9d123d5b8026e7294b13996"

STATSBOMB_MATCH_DATASETS = {
    "statsbomb-world-cup-2022": {
        "match_id": 3869685,
        "competition_id": 43,
        "season_id": 106,
        "slug": "world-cup-2022",
    },
    "statsbomb-euro-2024-3930166": {
        "match_id": 3930166,
        "competition_id": 55,
        "season_id": 282,
        "slug": "euro-2024",
    },
    "statsbomb-euro-2024-3930159": {
        "match_id": 3930159,
        "competition_id": 55,
        "season_id": 282,
        "slug": "euro-2024",
    },
    "statsbomb-bundesliga-2023-24-3895052": {
        "match_id": 3895052,
        "competition_id": 9,
        "season_id": 281,
        "slug": "bundesliga-2023-24",
    },
    "statsbomb-bundesliga-2023-24-3895074": {
        "match_id": 3895074,
        "competition_id": 9,
        "season_id": 281,
        "slug": "bundesliga-2023-24",
    },
    "statsbomb-bundesliga-2023-24-3895167": {
        "match_id": 3895167,
        "competition_id": 9,
        "season_id": 281,
        "slug": "bundesliga-2023-24",
    },
    "statsbomb-bundesliga-2023-24-3895232": {
        "match_id": 3895232,
        "competition_id": 9,
        "season_id": 281,
        "slug": "bundesliga-2023-24",
    },
    "statsbomb-bundesliga-2023-24-3895333": {
        "match_id": 3895333,
        "competition_id": 9,
        "season_id": 281,
        "slug": "bundesliga-2023-24",
    },
}

SKILLCORNER_MATCH_DATASETS = {
    f"skillcorner-match-{match_id}": match_id
    for match_id in (
        1886347,
        1899585,
        1925299,
        1953632,
        1996435,
        2006229,
        2011166,
        2013725,
        2015213,
        2017461,
    )
}


@dataclass(frozen=True)
class DownloadItem:
    """One public file and its validation rule."""

    url: str
    output: Path
    validator: Callable[[Path], None]


def download_open_dataset(
    dataset_id: str,
    project_root: str | Path,
    force: bool = False,
    download_root: str | Path | None = None,
) -> dict[str, object]:
    """Download one allow-listed public sample after an explicit user action."""
    root = Path(project_root)
    items, attribution, size_note = _download_plan(
        dataset_id,
        root,
        download_root=Path(download_root) if download_root is not None else None,
    )
    downloaded: list[str] = []
    reused: list[str] = []
    for item in items:
        if item.output.exists() and not force:
            item.validator(item.output)
            reused.append(str(item.output))
            continue
        _stream_download(item.url, item.output, force=force)
        item.validator(item.output)
        downloaded.append(str(item.output))
    if dataset_id in STATSBOMB_MATCH_DATASETS:
        outputs = {item.output.name: item.output for item in items}
        _validate_statsbomb_360_alignment(
            outputs["events.json"],
            outputs["three-sixty.json"],
        )
    return {
        "dataset_id": dataset_id,
        "attribution": attribution,
        "size_note": size_note,
        "downloaded": downloaded,
        "reused": reused,
    }


def _download_plan(
    dataset_id: str,
    project_root: Path,
    download_root: Path | None = None,
) -> tuple[list[DownloadItem], str, str]:
    """Build a fixed allow-list of public-source download URLs."""
    base = download_root or project_root / "data" / "downloads"
    if dataset_id in STATSBOMB_MATCH_DATASETS:
        spec = STATSBOMB_MATCH_DATASETS[dataset_id]
        match_id = int(spec["match_id"])
        target = base / "statsbomb" / str(spec["slug"]) / str(match_id)
        raw = (
            "https://raw.githubusercontent.com/hudl/open-data/"
            f"{STATSBOMB_COMMIT}/data"
        )
        return (
            [
                DownloadItem(
                    f"{raw}/events/{match_id}.json",
                    target / "events.json",
                    _validate_json,
                ),
                DownloadItem(
                    f"{raw}/matches/{spec['competition_id']}/{spec['season_id']}.json",
                    target / "matches.json",
                    _validate_json,
                ),
                DownloadItem(
                    f"{raw}/lineups/{match_id}.json",
                    target / "lineups.json",
                    _validate_json,
                ),
                DownloadItem(
                    f"{raw}/three-sixty/{match_id}.json",
                    target / "three-sixty.json",
                    _validate_json,
                ),
            ],
            "Data: StatsBomb Open Data; cite StatsBomb when publishing.",
            f"One match ({match_id}): events, match list, lineups, and 360 freeze frames.",
        )
    if dataset_id == "openfootball-world-cup-2026":
        target = base / "openfootball" / "world-cup-2026"
        return (
            [
                DownloadItem(
                    (
                        "https://raw.githubusercontent.com/openfootball/"
                        "worldcup.json/master/2026/worldcup.json"
                    ),
                    target / "worldcup.json",
                    _validate_json,
                )
            ],
            "Source: OpenFootball World Cup data (CC0).",
            "Small schedule and results JSON only; no events or tracking.",
        )
    if dataset_id == "metrica-sample-game-1":
        target = base / "metrica" / "sample-game-1"
        raw = (
            "https://raw.githubusercontent.com/metrica-sports/sample-data/"
            f"{METRICA_COMMIT}/data/Sample_Game_1"
        )
        names = (
            "Sample_Game_1_RawTrackingData_Home_Team.csv",
            "Sample_Game_1_RawTrackingData_Away_Team.csv",
            "Sample_Game_1_RawEventsData.csv",
        )
        return (
            [
                DownloadItem(
                    f"{raw}/{name}",
                    target / name,
                    _validate_csv,
                )
                for name in names
            ],
            "Source: Metrica Sports Sample Data; acknowledgement requested.",
            "About 66 MB; anonymized home/away tracking plus events.",
        )
    if dataset_id == "metrica-sample-game-2":
        target = base / "metrica" / "sample-game-2"
        raw = (
            "https://raw.githubusercontent.com/metrica-sports/sample-data/"
            "e706dd506b360d69d9d123d5b8026e7294b13996/data/Sample_Game_2"
        )
        names = (
            "Sample_Game_2_RawTrackingData_Home_Team.csv",
            "Sample_Game_2_RawTrackingData_Away_Team.csv",
            "Sample_Game_2_RawEventsData.csv",
        )
        return (
            [
                DownloadItem(f"{raw}/{name}", target / name, _validate_csv)
                for name in names
            ],
            "Source: Metrica Sports Sample Data; acknowledgement requested.",
            "About 62 MB; anonymized home/away tracking plus synchronized events.",
        )
    if dataset_id == "metrica-sample-game-3":
        target = base / "metrica" / "sample-game-3"
        raw = (
            "https://raw.githubusercontent.com/metrica-sports/sample-data/"
            "e706dd506b360d69d9d123d5b8026e7294b13996/data/Sample_Game_3"
        )
        return (
            [
                DownloadItem(
                    f"{raw}/Sample_Game_3_metadata.xml",
                    target / "Sample_Game_3_metadata.xml",
                    _validate_xml,
                ),
                DownloadItem(
                    f"{raw}/Sample_Game_3_tracking.txt",
                    target / "Sample_Game_3_tracking.txt",
                    _validate_epts_tracking,
                ),
                DownloadItem(
                    f"{raw}/Sample_Game_3_events.json",
                    target / "Sample_Game_3_events.json",
                    _validate_json,
                ),
            ],
            "Source: Metrica Sports Sample Data; acknowledgement requested.",
            "About 55 MB; EPTS FIFA tracking TXT, metadata XML, and event JSON.",
        )
    if dataset_id in SKILLCORNER_MATCH_DATASETS:
        match_id = SKILLCORNER_MATCH_DATASETS[dataset_id]
        target = base / "skillcorner" / str(match_id)
        raw = (
            "https://raw.githubusercontent.com/SkillCorner/opendata/"
            f"{SKILLCORNER_COMMIT}/data/matches/{match_id}"
        )
        media = (
            "https://media.githubusercontent.com/media/SkillCorner/opendata/"
            f"{SKILLCORNER_COMMIT}/data/matches/{match_id}"
        )
        names = {
            "match": f"{match_id}_match.json",
            "tracking": f"{match_id}_tracking_extrapolated.jsonl",
            "dynamic": f"{match_id}_dynamic_events.csv",
            "phases": f"{match_id}_phases_of_play.csv",
        }
        return (
            [
                DownloadItem(
                    f"{raw}/{names['match']}",
                    target / names["match"],
                    _validate_json,
                ),
                DownloadItem(
                    f"{media}/{names['tracking']}",
                    target / names["tracking"],
                    _validate_jsonl,
                ),
                DownloadItem(
                    f"{raw}/{names['dynamic']}",
                    target / names["dynamic"],
                    _validate_csv,
                ),
                DownloadItem(
                    f"{raw}/{names['phases']}",
                    target / names["phases"],
                    _validate_csv,
                ),
            ],
            "Source: SkillCorner Open Data (MIT); credit SkillCorner.",
            "About 95 MB; broadcast tracking, roster, dynamic events, and phases.",
        )
    raise KeyError(f"Dataset is not allow-listed for download: {dataset_id}")


def _stream_download(url: str, output: Path, force: bool) -> None:
    """Stream one file with a resumable partial file and atomic completion."""
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix(output.suffix + ".part")
    if force:
        partial.unlink(missing_ok=True)
        output.unlink(missing_ok=True)
    resume_from = partial.stat().st_size if partial.exists() else 0
    headers = {"Range": f"bytes={resume_from}-"} if resume_from else {}
    try:
        with requests.get(
            url,
            headers=headers,
            stream=True,
            timeout=(20, 120),
        ) as response:
            response.raise_for_status()
            if resume_from and response.status_code != 206:
                partial.unlink(missing_ok=True)
                resume_from = 0
            mode = "ab" if resume_from else "wb"
            with partial.open(mode) as handle:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        handle.write(chunk)
    except requests.RequestException as exc:
        raise RuntimeError(f"Public dataset download failed: {url}: {exc}") from exc
    partial.replace(output)


def _validate_json(path: Path) -> None:
    """Validate a complete JSON file."""
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Downloaded JSON is invalid: {path}") from exc


def _validate_statsbomb_360_alignment(
    events_path: Path,
    three_sixty_path: Path,
) -> None:
    """Require every 360 UUID to reference an event in the same source version."""
    events = json.loads(events_path.read_text(encoding="utf-8"))
    frames = json.loads(three_sixty_path.read_text(encoding="utf-8"))
    event_ids = {str(event.get("id")) for event in events}
    frame_ids = {str(frame.get("event_uuid")) for frame in frames}
    missing = frame_ids - event_ids
    if missing:
        raise ValueError(
            "StatsBomb events and 360 files are version-mismatched: "
            f"{len(missing)} freeze-frame UUIDs have no matching event."
        )


def _validate_jsonl(path: Path) -> None:
    """Validate that a non-empty JSONL file begins with an object."""
    if path.stat().st_size < 100:
        raise ValueError(f"Downloaded JSONL is unexpectedly small: {path}")
    with path.open("r", encoding="utf-8") as handle:
        first = handle.readline()
    try:
        payload = json.loads(first)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Downloaded JSONL is invalid: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"Downloaded JSONL must contain objects: {path}")


def _validate_csv(path: Path) -> None:
    """Validate a non-empty UTF-8-compatible CSV header."""
    if path.stat().st_size < 20:
        raise ValueError(f"Downloaded CSV is unexpectedly small: {path}")
    with path.open("r", encoding="utf-8-sig") as handle:
        header = handle.readline()
    if "," not in header:
        raise ValueError(f"Downloaded CSV has no comma-delimited header: {path}")


def _validate_xml(path: Path) -> None:
    """Validate a parseable XML metadata file."""
    import xml.etree.ElementTree as ET

    try:
        ET.parse(path)
    except ET.ParseError as exc:
        raise ValueError(f"Downloaded XML is invalid: {path}") from exc


def _validate_epts_tracking(path: Path) -> None:
    """Validate that an EPTS tracking TXT starts with channel rows."""
    if path.stat().st_size < 100:
        raise ValueError(f"Downloaded EPTS tracking is unexpectedly small: {path}")
    with path.open("r", encoding="utf-8") as handle:
        first = handle.readline()
    if ":" not in first or ";" not in first:
        raise ValueError(
            f"Downloaded EPTS tracking lacks channel separators: {path}"
        )
