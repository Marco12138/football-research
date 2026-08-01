"""SkillCorner broadcast-tracking open-data adapter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from ..config import TrackingConfig
from ..tracking import load_tracking_dataframe
from .base import FootballDataProvider, ProviderCapabilities
from .coordinates import centered_metric_to_pitch


class SkillCornerProvider(FootballDataProvider):
    """Map SkillCorner JSONL tracking and match rosters to unified frames."""

    provider_id = "skillcorner"
    display_name = "SkillCorner Open Data"

    def get_capabilities(
        self,
        source: str | Path | None = None,
    ) -> ProviderCapabilities:
        """Return source-aware SkillCorner capabilities."""
        if source is None:
            return ProviderCapabilities(
                results=True,
                aggregate_statistics=True,
                lineups=True,
                continuous_tracking=True,
                ball_tracking=True,
                dynamic_events=True,
                phases_of_play=True,
            )
        files = _resolve_files(Path(source))
        return ProviderCapabilities(
            results=files["match"].exists(),
            aggregate_statistics=files["dynamic_events"].exists(),
            lineups=files["match"].exists(),
            continuous_tracking=files["tracking"].exists(),
            ball_tracking=files["tracking"].exists(),
            dynamic_events=files["dynamic_events"].exists(),
            phases_of_play=files["phases"].exists(),
        )

    def inspect_source(self, source: str | Path) -> dict[str, Any]:
        """Inspect one downloaded match directory."""
        root = Path(source)
        files = _resolve_files(root)
        return {
            "exists": root.is_dir(),
            "path": str(root),
            "files": {key: value.exists() for key, value in files.items()},
            "capabilities": self.get_capabilities(root).to_dict(),
        }

    def load_matches(self, source: str | Path) -> list[dict[str, Any]]:
        """Load one SkillCorner match metadata record."""
        payload = json.loads(
            _resolve_files(Path(source))["match"].read_text(encoding="utf-8")
        )
        if not isinstance(payload, dict):
            raise ValueError("SkillCorner match metadata must be a JSON object.")
        return [payload]

    def load_events(self, source: str | Path) -> pd.DataFrame:
        """Load documented dynamic events as provider-native columns."""
        path = _resolve_files(Path(source))["dynamic_events"]
        if not path.exists():
            raise FileNotFoundError(f"SkillCorner dynamic events not found: {path}")
        return pd.read_csv(path, low_memory=False)

    def load_phases(self, source: str | Path) -> pd.DataFrame:
        """Load documented phase-of-play intervals."""
        path = _resolve_files(Path(source))["phases"]
        if not path.exists():
            raise FileNotFoundError(f"SkillCorner phases not found: {path}")
        return pd.read_csv(path)

    def load_tracking(
        self,
        source: str | Path,
        max_frames: int | None = None,
        start_frame: int | None = None,
        config: TrackingConfig | None = None,
    ):
        """Load broadcast tracking with roster-based player-name mapping."""
        root = Path(source)
        files = _resolve_files(root)
        match = self.load_matches(root)[0]
        roster = {
            int(player["id"]): player
            for player in match.get("players", [])
            if player.get("id") is not None
        }
        pitch_length = float(match.get("pitch_length") or 105)
        pitch_width = float(match.get("pitch_width") or 68)
        home = match.get("home_team") or {}
        away = match.get("away_team") or {}
        team_names = {
            str(home.get("id")): home.get("name") or home.get("short_name"),
            str(away.get("id")): away.get("name") or away.get("short_name"),
        }

        rows: list[dict[str, Any]] = []
        selected_frames = 0
        for frame in _jsonl_rows(files["tracking"]):
            period = frame.get("period")
            frame_number = frame.get("frame")
            if period not in (1, 2) or frame_number is None:
                continue
            if start_frame is not None and int(frame_number) < start_frame:
                continue
            timestamp = _timestamp_seconds(frame.get("timestamp"))
            if timestamp is None:
                continue
            for player_row in frame.get("player_data") or []:
                player_id = player_row.get("player_id")
                if player_id is None:
                    continue
                roster_row = roster.get(int(player_id), {})
                team_id = roster_row.get("team_id")
                x, y = centered_metric_to_pitch(
                    player_row["x"],
                    player_row["y"],
                    pitch_length,
                    pitch_width,
                )
                rows.append(
                    {
                        "frame_id": str(frame_number),
                        "timestamp": timestamp,
                        "period": period,
                        "entity_type": "player",
                        "player_id": str(player_id),
                        "player_name": (
                            roster_row.get("short_name")
                            or _full_name(roster_row)
                            or None
                        ),
                        "team_id": str(team_id) if team_id is not None else None,
                        "team_name": team_names.get(str(team_id)),
                        "x": x,
                        "y": y,
                        "is_provider_extrapolated": not bool(
                            player_row.get("is_detected", False)
                        ),
                    }
                )
            ball = frame.get("ball_data") or {}
            if ball.get("x") is not None and ball.get("y") is not None:
                ball_x, ball_y = centered_metric_to_pitch(
                    ball["x"],
                    ball["y"],
                    pitch_length,
                    pitch_width,
                )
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
                        "x": ball_x,
                        "y": ball_y,
                    }
                )
            selected_frames += 1
            if max_frames is not None and selected_frames >= max_frames:
                break
        if not rows:
            raise ValueError("SkillCorner JSONL contains no usable tracking frames.")
        sequence = load_tracking_dataframe(
            pd.DataFrame(rows),
            config=config,
            source_label=files["tracking"].name,
            metadata={
                "provider": self.display_name,
                "match_id": match.get("id"),
                "home_team": team_names.get(str(home.get("id"))),
                "away_team": team_names.get(str(away.get("id"))),
                "native_coordinates": (
                    f"metres centred on a {pitch_length:g} x {pitch_width:g} pitch"
                ),
                "direction_standard": "x=0 left, x=120 right",
                "home_team_side_by_period": match.get("home_team_side"),
                "roster_identity_mapping": "player_id matched to match.json roster",
                "limitations": self.get_limitations(),
            },
        )
        _attach_skillcorner_context(
            sequence,
            files["dynamic_events"],
            files["phases"],
        )
        extrapolated = {
            (str(row["frame_id"]), str(row["player_id"]))
            for row in rows
            if row.get("entity_type") == "player"
            and row.get("is_provider_extrapolated")
        }
        for frame in sequence.frames:
            frame.frame_source = "skillcorner_broadcast_tracking"
            for player in frame.players:
                player.identity_source = "skillcorner_match_roster"
                player.is_provider_extrapolated = (
                    str(frame.frame_id), str(player.player_id)
                ) in extrapolated
                # Preserve the legacy API marker while exposing provider
                # extrapolation separately for evaluation and calibration.
                player.is_interpolated = bool(player.is_provider_extrapolated)
        sequence.quality["provider_extrapolated_player_observations"] = len(
            extrapolated
        )
        sequence.quality.setdefault("warnings", []).extend(
            self.get_limitations()
        )
        return sequence

    def get_attribution(self) -> str:
        """Return license and requested credit."""
        return "Source: SkillCorner Open Data (MIT); credit SkillCorner."

    def get_limitations(self) -> list[str]:
        """Return limitations disclosed in the official repository."""
        return [
            "Broadcast tracking contains detected and extrapolated positions.",
            "SkillCorner reports approximately 97% player-identity accuracy.",
            "Speed and acceleration require smoothing and anomaly control.",
        ]


def _resolve_files(root: Path) -> dict[str, Path]:
    """Resolve one match directory using its numeric name."""
    match_id = root.name
    return {
        "match": root / f"{match_id}_match.json",
        "tracking": root / f"{match_id}_tracking_extrapolated.jsonl",
        "dynamic_events": root / f"{match_id}_dynamic_events.csv",
        "phases": root / f"{match_id}_phases_of_play.csv",
    }


def _jsonl_rows(path: Path) -> Iterator[dict[str, Any]]:
    """Stream and validate JSONL rows without loading a full match into RAM."""
    if not path.exists():
        raise FileNotFoundError(f"SkillCorner tracking JSONL not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"SkillCorner JSONL line {line_number} is invalid JSON."
                ) from exc
            if not isinstance(payload, dict):
                raise ValueError(
                    f"SkillCorner JSONL line {line_number} must be an object."
                )
            yield payload


def _timestamp_seconds(value: Any) -> float | None:
    """Convert HH:MM:SS.ss provider timestamps to period seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    parts = value.split(":")
    if len(parts) != 3:
        return None
    return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])


def _full_name(player: dict[str, Any]) -> str:
    """Join a roster first and last name without creating placeholders."""
    return " ".join(
        str(player.get(key) or "").strip()
        for key in ("first_name", "last_name")
        if str(player.get(key) or "").strip()
    )


def _attach_skillcorner_context(
    sequence,
    dynamic_events_path: Path,
    phases_path: Path,
) -> None:
    """Attach dynamic-event starts and active phases to loaded frames."""
    event_columns = [
        "event_id",
        "frame_start",
        "event_type",
        "event_subtype",
        "player_name",
        "team_shortname",
    ]
    phase_columns = [
        "index",
        "frame_start",
        "frame_end",
        "team_in_possession_shortname",
        "team_in_possession_phase_type",
        "team_out_of_possession_phase_type",
    ]
    events = (
        pd.read_csv(
            dynamic_events_path,
            usecols=lambda column: column in event_columns,
            low_memory=False,
        )
        if dynamic_events_path.exists()
        else pd.DataFrame()
    )
    phases = (
        pd.read_csv(
            phases_path,
            usecols=lambda column: column in phase_columns,
        )
        if phases_path.exists()
        else pd.DataFrame()
    )
    event_map: dict[int, dict[str, Any]] = {}
    for _, row in events.iterrows():
        frame_start = pd.to_numeric(row.get("frame_start"), errors="coerce")
        if pd.isna(frame_start):
            continue
        event_map.setdefault(
            int(frame_start),
            {
                "event_id": str(row.get("event_id")),
                "event_type": str(row.get("event_type") or "Dynamic event"),
                "subtype": (
                    None
                    if pd.isna(row.get("event_subtype"))
                    else str(row.get("event_subtype"))
                ),
                "team": (
                    None
                    if pd.isna(row.get("team_shortname"))
                    else str(row.get("team_shortname"))
                ),
                "player": (
                    None
                    if pd.isna(row.get("player_name"))
                    else str(row.get("player_name"))
                ),
            },
        )
    phase_rows = sorted(
        phases.to_dict("records"),
        key=lambda row: int(row.get("frame_start", -1)),
    )
    event_count = 0
    phase_count = 0
    phase_index = 0
    for frame in sequence.frames:
        frame_number = int(frame.frame_id)
        event = event_map.get(frame_number)
        while (
            phase_index < len(phase_rows)
            and int(phase_rows[phase_index].get("frame_end", -1))
            < frame_number
        ):
            phase_index += 1
        phase = (
            phase_rows[phase_index]
            if phase_index < len(phase_rows)
            and int(phase_rows[phase_index].get("frame_start", -1))
            <= frame_number
            <= int(phase_rows[phase_index].get("frame_end", -1))
            else None
        )
        if event:
            frame.event = dict(event)
            event_count += 1
        if phase:
            phase_type = phase.get("team_in_possession_phase_type")
            if frame.event is None:
                frame.event = {
                    "event_id": f"phase-{phase.get('index')}",
                    "event_type": "Phase of play",
                    "team": phase.get("team_in_possession_shortname"),
                }
            frame.event["phase"] = phase_type
            frame.event["opponent_phase"] = phase.get(
                "team_out_of_possession_phase_type"
            )
            phase_count += 1
    sequence.metadata["provider_context"] = {
        "dynamic_event_rows": int(len(events)),
        "phase_rows": int(len(phases)),
        "event_starts_attached_to_loaded_clip": event_count,
        "frames_with_phase_context": phase_count,
    }
