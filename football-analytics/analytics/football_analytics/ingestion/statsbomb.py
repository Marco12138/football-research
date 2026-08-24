"""StatsBomb Open Data ingestion and capability validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from ..domain import DatasetBundle, MatchInfo


EVENT_COLUMNS = [
    "event_id",
    "index",
    "match_id",
    "period",
    "minute",
    "second",
    "elapsed_seconds",
    "timestamp",
    "team",
    "team_id",
    "player",
    "player_id",
    "event_type",
    "location_x",
    "location_y",
    "end_location_x",
    "end_location_y",
    "pass_recipient",
    "pass_recipient_id",
    "pass_outcome",
    "pass_type",
    "pass_height",
    "dribble_outcome",
    "shot_outcome",
    "shot_type",
    "shot_xg",
    "possession_id",
    "possession_team",
    "play_pattern",
    "under_pressure",
]


def load_statsbomb_bundle(
    events_path: str | Path,
    matches_path: str | Path | None = None,
    lineups_path: str | Path | None = None,
    three_sixty_path: str | Path | None = None,
    match_id: int | None = None,
    provenance: dict[str, Any] | None = None,
) -> DatasetBundle:
    """Load one StatsBomb match and report which analyses are supported."""
    raw_events = _read_json_list(events_path, "events")
    if not raw_events:
        raise ValueError("StatsBomb events file is empty.")

    matches = (
        _read_json_list(matches_path, "matches") if matches_path is not None else []
    )
    lineups = (
        _read_json_list(lineups_path, "lineups") if lineups_path is not None else []
    )
    three_sixty_rows = (
        _read_json_list(three_sixty_path, "three-sixty")
        if three_sixty_path is not None
        else []
    )

    selected_match = _select_match(matches, match_id)
    resolved_match_id = match_id or _safe_int(
        selected_match.get("match_id") if selected_match else None
    )
    events = _flatten_events(raw_events, resolved_match_id)
    match, metadata_issue = _build_match_info(events, selected_match, resolved_match_id)

    quality_issues: list[str] = []
    if metadata_issue:
        quality_issues.append(metadata_issue)
    quality_issues.extend(_validate_lineups(lineups))

    embedded_shot_frames = _index_embedded_shot_frames(raw_events)
    three_sixty = {
        **embedded_shot_frames,
        **_index_three_sixty(three_sixty_rows),
    }
    event_ids = set(events["event_id"].dropna().astype(str))
    frame_ids = set(three_sixty)
    matched_frames = event_ids & frame_ids
    if frame_ids and not matched_frames:
        quality_issues.append(
            "StatsBomb events and 360 event UUIDs do not overlap; "
            "Interaction Field is unavailable for this upload."
        )
    elif frame_ids and len(matched_frames) < len(frame_ids):
        quality_issues.append(
            f"{len(frame_ids) - len(matched_frames)} of {len(frame_ids)} "
            "360 records do not match an event UUID."
        )

    capabilities = {
        "events": True,
        "match_metadata": bool(selected_match),
        "lineups": bool(lineups),
        "player_positions": bool(matched_frames),
        "interaction_field": bool(matched_frames),
        "speed": False,
        "orientation": False,
    }
    if not lineups:
        quality_issues.append(
            "Lineups were not supplied; the player list is inferred from event actors."
        )
    if not three_sixty:
        quality_issues.append(
            "StatsBomb 360 was not supplied; position and Interaction Field views are unavailable."
        )

    return DatasetBundle(
        events=events,
        raw_events=raw_events,
        match=match,
        lineups=lineups,
        three_sixty=three_sixty,
        capabilities=capabilities,
        quality_issues=quality_issues,
        provenance=provenance or {
            "provider": "StatsBomb",
            "source_url": str(Path(events_path)),
            "license_or_terms": (
                "StatsBomb Open Data terms; cite StatsBomb when publishing."
            ),
            "competition": match.competition,
            "season": match.season,
            "downloaded_at": None,
            "data_level": (
                "events_and_freeze_frames"
                if three_sixty
                else "events"
            ),
            "historical_proxy": False,
            "public_distribution_allowed": False,
            "known_limitations": list(quality_issues),
        },
    )


def _flatten_events(
    events: list[dict[str, Any]],
    match_id: int | None,
) -> pd.DataFrame:
    """Flatten provider-specific nested event records into one stable schema."""
    rows: list[dict[str, Any]] = []
    for event in events:
        location = _list_value(event.get("location"))
        pass_data = event.get("pass") if isinstance(event.get("pass"), dict) else {}
        carry_data = event.get("carry") if isinstance(event.get("carry"), dict) else {}
        shot_data = event.get("shot") if isinstance(event.get("shot"), dict) else {}
        dribble_data = (
            event.get("dribble")
            if isinstance(event.get("dribble"), dict)
            else {}
        )
        end_location = _list_value(
            pass_data.get("end_location") or carry_data.get("end_location")
        )
        rows.append(
            {
                "event_id": event.get("id"),
                "index": event.get("index"),
                "match_id": match_id,
                "period": event.get("period"),
                "minute": event.get("minute"),
                "second": event.get("second"),
                "elapsed_seconds": _elapsed_seconds(event),
                "timestamp": event.get("timestamp"),
                "team": _nested_name(event, "team"),
                "team_id": _nested_id(event, "team"),
                "player": _nested_name(event, "player"),
                "player_id": _nested_id(event, "player"),
                "event_type": _nested_name(event, "type"),
                "location_x": _coordinate(location, 0),
                "location_y": _coordinate(location, 1),
                "end_location_x": _coordinate(end_location, 0),
                "end_location_y": _coordinate(end_location, 1),
                "pass_recipient": _nested_name(pass_data, "recipient"),
                "pass_recipient_id": _nested_id(pass_data, "recipient"),
                "pass_outcome": _nested_name(pass_data, "outcome"),
                "pass_type": _nested_name(pass_data, "type"),
                "pass_height": _nested_name(pass_data, "height"),
                "dribble_outcome": _nested_name(dribble_data, "outcome"),
                "shot_outcome": _nested_name(shot_data, "outcome"),
                "shot_type": _nested_name(shot_data, "type"),
                "shot_xg": shot_data.get("statsbomb_xg"),
                "possession_id": event.get("possession"),
                "possession_team": _nested_name(event, "possession_team"),
                "play_pattern": _nested_name(event, "play_pattern"),
                "under_pressure": bool(event.get("under_pressure", False)),
            }
        )
    frame = pd.DataFrame(rows, columns=EVENT_COLUMNS)
    for column in (
        "index",
        "match_id",
        "period",
        "minute",
        "second",
        "elapsed_seconds",
        "team_id",
        "player_id",
        "pass_recipient_id",
        "location_x",
        "location_y",
        "end_location_x",
        "end_location_y",
        "shot_xg",
        "possession_id",
    ):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame.sort_values(["index"], kind="stable").reset_index(drop=True)


def _build_match_info(
    events: pd.DataFrame,
    match: dict[str, Any] | None,
    match_id: int | None,
) -> tuple[MatchInfo, str | None]:
    """Build match metadata and disclose when home/away order is inferred."""
    if match:
        return (
            MatchInfo(
                match_id=_safe_int(match.get("match_id")) or match_id,
                home_team=_object_name(
                    match.get("home_team"), "home_team_name"
                )
                or "Unknown home",
                away_team=_object_name(
                    match.get("away_team"), "away_team_name"
                )
                or "Unknown away",
                match_date=match.get("match_date"),
                kick_off=match.get("kick_off"),
                home_score=_safe_int(match.get("home_score")),
                away_score=_safe_int(match.get("away_score")),
                competition=_object_name(
                    match.get("competition"), "competition_name"
                ),
                season=_object_name(match.get("season"), "season_name"),
            ),
            None,
        )

    teams = [str(value) for value in events["team"].dropna().unique()]
    home_team = teams[0] if teams else "Unknown team 1"
    away_team = teams[1] if len(teams) > 1 else "Unknown team 2"
    return (
        MatchInfo(match_id=match_id, home_team=home_team, away_team=away_team),
        "matches.json was not supplied; home/away order and match date are inferred or unavailable.",
    )


def _select_match(
    matches: list[dict[str, Any]],
    match_id: int | None,
) -> dict[str, Any] | None:
    """Select requested match metadata or the only available row."""
    if not matches:
        return None
    if match_id is not None:
        selected = next(
            (row for row in matches if _safe_int(row.get("match_id")) == match_id),
            None,
        )
        if selected is None:
            raise ValueError(f"match_id {match_id} was not found in matches.json.")
        return selected
    if len(matches) == 1:
        return matches[0]
    raise ValueError("matches.json contains multiple matches; match_id is required.")


def _index_three_sixty(
    rows: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Validate and index StatsBomb 360 records by event UUID."""
    indexed: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        event_uuid = row.get("event_uuid")
        if not isinstance(event_uuid, str) or not event_uuid:
            raise ValueError(f"three-sixty row {index} is missing event_uuid.")
        if not isinstance(row.get("freeze_frame"), list):
            raise ValueError(f"three-sixty row {index} is missing freeze_frame.")
        if event_uuid in indexed:
            raise ValueError(f"Duplicate three-sixty event_uuid: {event_uuid}")
        indexed[event_uuid] = {
            **row,
            "source": "statsbomb_360",
        }
    return indexed


def _index_embedded_shot_frames(
    events: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Convert provider-supplied shot freeze frames into replay snapshots."""
    indexed: dict[str, dict[str, Any]] = {}
    for event in events:
        if _nested_name(event, "type") != "Shot":
            continue
        event_id = event.get("id")
        shot = event.get("shot")
        event_location = _list_value(event.get("location"))
        if (
            not isinstance(event_id, str)
            or not isinstance(shot, dict)
            or not isinstance(shot.get("freeze_frame"), list)
            or len(event_location) < 2
        ):
            continue
        players = [
            {
                "teammate": True,
                "actor": True,
                "keeper": False,
                "location": event_location[:2],
            }
        ]
        for player in shot["freeze_frame"]:
            if not isinstance(player, dict):
                continue
            location = _list_value(player.get("location"))
            if len(location) < 2:
                continue
            position = player.get("position")
            position_name = (
                position.get("name") if isinstance(position, dict) else None
            )
            players.append(
                {
                    "teammate": bool(player.get("teammate")),
                    "actor": False,
                    "keeper": position_name == "Goalkeeper",
                    "location": location[:2],
                }
            )
        indexed[event_id] = {
            "event_uuid": event_id,
            "freeze_frame": players,
            "visible_area": None,
            "source": "embedded_shot_freeze_frame",
        }
    return indexed


def _validate_lineups(lineups: list[dict[str, Any]]) -> list[str]:
    """Return non-fatal lineup data-quality issues."""
    issues: list[str] = []
    for index, team in enumerate(lineups):
        if not isinstance(team.get("lineup"), list):
            issues.append(f"lineups row {index} has no lineup list.")
    return issues


def _read_json_list(path: str | Path, label: str) -> list[dict[str, Any]]:
    """Read a JSON list with errors suitable for API responses."""
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"{label} file not found: {source}")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label} is not valid JSON: {exc.msg}") from exc
    if not isinstance(payload, list) or not all(
        isinstance(item, dict) for item in payload
    ):
        raise ValueError(f"{label} must be a JSON list of objects.")
    return payload


def _elapsed_seconds(event: dict[str, Any]) -> float:
    """Convert StatsBomb match minute/second fields to elapsed seconds."""
    minute = float(event.get("minute") or 0)
    second = float(event.get("second") or 0)
    timestamp = event.get("timestamp")
    fraction = 0.0
    if isinstance(timestamp, str):
        try:
            timestamp_seconds = float(timestamp.rsplit(":", 1)[-1])
            fraction = timestamp_seconds - int(timestamp_seconds)
        except (TypeError, ValueError):
            fraction = 0.0
    return minute * 60 + second + fraction


def _nested_name(container: dict[str, Any], key: str) -> str | None:
    """Return a nested StatsBomb name."""
    value = container.get(key)
    return value.get("name") if isinstance(value, dict) else None


def _object_name(value: Any, provider_key: str) -> str | None:
    """Read a StatsBomb metadata name with provider-specific fallback."""
    if not isinstance(value, dict):
        return None
    return value.get(provider_key) or value.get("name")


def _nested_id(container: dict[str, Any], key: str) -> int | None:
    """Return a nested StatsBomb ID."""
    value = container.get(key)
    return _safe_int(value.get("id")) if isinstance(value, dict) else None


def _list_value(value: Any) -> list[Any]:
    """Return a list value or an empty list."""
    return value if isinstance(value, list) else []


def _coordinate(value: list[Any], index: int) -> float | None:
    """Read a numeric coordinate without raising on missing locations."""
    if len(value) <= index:
        return None
    try:
        return float(value[index])
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    """Convert provider values to integer IDs when possible."""
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
