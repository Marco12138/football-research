"""Parser for Metrica Sample Game 3 in the FIFA EPTS data-transfer format.

Sample Game 3 is published only as ``Sample_Game_3_metadata.xml`` (FIFA EPTS
metadata), ``Sample_Game_3_tracking.txt`` (colon/semicolon-separated channel
values), and ``Sample_Game_3_events.json`` (Metrica event records). The
metadata declares one ``DataFormatSpecification`` per frame range, so channel
slots change at substitutions; each slot is resolved to a stable provider
player ID through the declared ``PlayerChannel`` mapping rather than by
position in the file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import pandas as pd

from .coordinates import normalized_unit_to_pitch


EPTS_FILES = {
    "metadata": "Sample_Game_3_metadata.xml",
    "tracking": "Sample_Game_3_tracking.txt",
    "events": "Sample_Game_3_events.json",
}


def epts_paths(root: Path) -> dict[str, Path]:
    """Return the three expected EPTS files for one sample-game-3 root."""
    return {key: root / name for key, name in EPTS_FILES.items()}


def parse_epts_metadata(path: Path) -> dict[str, Any]:
    """Parse player rosters, channel maps, and frame-range specifications."""
    tree = ET.parse(path)
    root = tree.getroot()
    frame_rate = _float_text(root.findtext(".//FrameRate")) or 25.0

    team_labels: dict[str, str] = {}
    score = root.find(".//Score")
    if score is not None:
        local = score.get("idLocalTeam")
        visiting = score.get("idVisitingTeam")
        if local:
            team_labels[str(local)] = "Home"
        if visiting:
            team_labels[str(visiting)] = "Away"

    players: dict[str, dict[str, Any]] = {}
    for element in root.iter("Player"):
        player_id = element.get("id")
        team_id = element.get("teamId")
        if not player_id or not team_id:
            continue
        position_type = None
        for parameter in element.iter("ProviderParameter"):
            if parameter.findtext("Name") == "position_type":
                position_type = parameter.findtext("Value")
        players[str(player_id)] = {
            "team_id": str(team_id),
            "team_name": team_labels.get(str(team_id), str(team_id)),
            "name": element.findtext("Name"),
            "shirt_number": element.findtext("ShirtNumber"),
            "position_type": position_type,
        }

    channels: dict[str, str] = {}
    for element in root.iter("PlayerChannel"):
        channel_id = element.get("id")
        player_id = element.get("playerId")
        if channel_id and player_id:
            channels[str(channel_id)] = str(player_id)

    halves: list[tuple[int, int, int]] = []
    boundaries: dict[str, int | None] = {}
    for parameter in root.iter("ProviderParameter"):
        name = parameter.findtext("Name")
        if name in {
            "first_half_start",
            "first_half_end",
            "second_half_start",
            "second_half_end",
        }:
            value = parameter.findtext("Value")
            boundaries[str(name)] = int(value) if value else None
    if boundaries.get("first_half_start") and boundaries.get("first_half_end"):
        halves.append(
            (
                1,
                int(boundaries["first_half_start"]),
                int(boundaries["first_half_end"]),
            )
        )
    if boundaries.get("second_half_start") and boundaries.get("second_half_end"):
        halves.append(
            (
                2,
                int(boundaries["second_half_start"]),
                int(boundaries["second_half_end"]),
            )
        )

    specifications: list[dict[str, Any]] = []
    for spec in root.iter("DataFormatSpecification"):
        slots: list[tuple[str, str | None]] = []
        for register in spec:
            if register.tag != "SplitRegister":
                continue
            if register.get("separator") == ",":
                refs = [child.tag for child in register]
                if "BallChannelRef" in refs:
                    slots.append(("ball", None))
                continue
            for pair in register:
                player_id = None
                for ref in pair:
                    if ref.tag == "PlayerChannelRef":
                        channel = str(ref.get("playerChannelId") or "")
                        resolved = channels.get(channel)
                        if resolved is not None:
                            player_id = resolved
                slots.append(("player", player_id))
        specifications.append(
            {
                "start_frame": int(spec.get("startFrame") or 0),
                "end_frame": int(spec.get("endFrame") or 0),
                "slots": slots,
            }
        )
    specifications.sort(key=lambda item: item["start_frame"])
    return {
        "frame_rate": frame_rate,
        "players": players,
        "halves": halves,
        "specifications": specifications,
        "team_labels": team_labels,
    }


def load_epts_tracking_rows(
    tracking_path: Path,
    metadata: dict[str, Any],
    max_frames: int | None = None,
) -> pd.DataFrame:
    """Convert EPTS channel rows into the unified long-table schema."""
    specifications = metadata["specifications"]
    players = metadata["players"]
    frame_rate = float(metadata["frame_rate"] or 25.0)
    rows: list[dict[str, Any]] = []
    with tracking_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            frame_text, _, payload = line.partition(":")
            try:
                frame_number = int(frame_text)
            except ValueError:
                continue
            if max_frames is not None and frame_number > max_frames:
                break
            spec = _specification_for(specifications, frame_number)
            if spec is None:
                continue
            period = _period_for(metadata["halves"], frame_number)
            if period is None:
                continue
            timestamp = frame_number / frame_rate
            segments = payload.split(":")
            slots = spec["slots"]
            values = (
                segments[0].split(";") if segments and segments[0] else []
            )
            ball_values = (
                segments[1].split(";") if len(segments) > 1 else []
            )
            for slot_index, (kind, player_id) in enumerate(slots):
                if slot_index >= len(values):
                    break
                x_text, _, y_text = values[slot_index].partition(",")
                point = _unit_point(x_text, y_text)
                if point is None:
                    continue
                x, y = point
                if kind == "player" and player_id in players:
                    info = players[player_id]
                    shirt = str(info.get("shirt_number") or "").strip()
                    label = f"Player{shirt}" if shirt else player_id
                    team_name = str(info["team_name"])
                    rows.append(
                        {
                            "frame_id": str(frame_number),
                            "timestamp": timestamp,
                            "period": period,
                            "entity_type": "player",
                            "player_id": f"{team_name}-{label}",
                            "player_name": None,
                            "team_id": team_name.lower(),
                            "team_name": team_name,
                            "x": x,
                            "y": y,
                        }
                    )
            if ball_values:
                x_text, _, y_text = ball_values[0].partition(",")
                point = _unit_point(x_text, y_text)
                if point is not None:
                    rows.append(
                        {
                            "frame_id": str(frame_number),
                            "timestamp": timestamp,
                            "period": period,
                            "entity_type": "ball",
                            "player_id": None,
                            "player_name": None,
                            "team_id": None,
                            "team_name": None,
                            "x": point[0],
                            "y": point[1],
                        }
                    )
    return pd.DataFrame(rows)


def load_epts_events_dataframe(
    events_path: Path,
    metadata: dict[str, Any],
) -> pd.DataFrame:
    """Convert the EPTS event JSON into the CSV adapter's column schema."""
    payload = json.loads(events_path.read_text(encoding="utf-8"))
    records = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise ValueError(f"Metrica EPTS events JSON has no data list: {events_path}")
    players = metadata["players"]
    team_labels = metadata["team_labels"]
    rows: list[dict[str, Any]] = []
    for record in records:
        team = record.get("team") or {}
        team_name = team_labels.get(str(team.get("id") or ""))
        if team_name is None:
            team_name = str(team.get("name") or "")
        event_type = str((record.get("type") or {}).get("name") or "")
        subtype = record.get("subtypes") or {}
        if isinstance(subtype, list):
            subtype_names = [
                str(item.get("name"))
                for item in subtype
                if isinstance(item, dict) and item.get("name")
            ]
            subtype_name = ", ".join(subtype_names) or None
        elif isinstance(subtype, dict):
            subtype_name = subtype.get("name")
        else:
            subtype_name = None
        start = record.get("start") or {}
        end = record.get("end") or {}
        rows.append(
            {
                "Team": team_name,
                "Type": event_type,
                "Subtype": subtype_name,
                "Period": record.get("period"),
                "Start Frame": start.get("frame"),
                "Start Time [s]": start.get("time"),
                "End Frame": end.get("frame"),
                "End Time [s]": end.get("time"),
                "From": _player_label(record.get("from"), players),
                "To": _player_label(record.get("to"), players),
                "Start X": start.get("x"),
                "Start Y": start.get("y"),
                "End X": end.get("x"),
                "End Y": end.get("y"),
            }
        )
    return pd.DataFrame(rows)


def epts_roster(metadata: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return provider-documented roster rows keyed by tracking player ID."""
    roster: dict[str, dict[str, Any]] = {}
    for player_id, info in sorted(metadata["players"].items()):
        shirt = str(info.get("shirt_number") or "").strip()
        if not shirt:
            continue
        team_name = str(info["team_name"])
        roster[f"{team_name}-Player{shirt}"] = {
            "provider_player_id": player_id,
            "team_name": team_name,
            "jersey_number": int(float(shirt)),
            "position_name": info.get("position_type"),
        }
    return roster


def _player_label(
    reference: dict[str, Any] | None,
    players: dict[str, dict[str, Any]],
) -> str | None:
    """Return the shirt-number label used by the tracking identity schema."""
    if not reference:
        return None
    info = players.get(str(reference.get("id") or ""))
    if not info:
        return None
    shirt = str(info.get("shirt_number") or "").strip()
    return f"Player{shirt}" if shirt else None


def _specification_for(
    specifications: list[dict[str, Any]],
    frame_number: int,
) -> dict[str, Any] | None:
    """Return the frame-range specification covering one frame."""
    for spec in specifications:
        if spec["start_frame"] <= frame_number <= spec["end_frame"]:
            return spec
    return None


def _period_for(
    halves: list[tuple[int, int, int]],
    frame_number: int,
) -> int | None:
    """Return the match period for one global EPTS frame number."""
    for period, start, end in halves:
        if start <= frame_number <= end:
            return period
    return None


def _unit_point(x_text: str, y_text: str) -> tuple[float, float] | None:
    """Convert one EPTS unit coordinate pair, skipping NaN channels."""
    try:
        x = float(x_text)
        y = float(y_text)
    except (TypeError, ValueError):
        return None
    if x != x or y != y:  # NaN guard without importing math per row
        return None
    return normalized_unit_to_pitch(x, y)


def _float_text(value: Any) -> float | None:
    """Parse one optional XML text float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
