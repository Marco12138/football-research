"""Metrica Sports anonymized tracking and event sample adapter."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pandas as pd

from ..config import TrackingConfig
from ..tracking import load_tracking_dataframe
from .base import FootballDataProvider, ProviderCapabilities
from .coordinates import normalized_unit_to_pitch
from .metrica_epts import (
    epts_paths,
    epts_roster,
    load_epts_events_dataframe,
    load_epts_tracking_rows,
    parse_epts_metadata,
)


def _is_epts_root(root: Path) -> bool:
    """Return whether one sample root uses the EPTS FIFA format."""
    return root.name == "sample-game-3" or epts_paths(root)["metadata"].exists()


class MetricaProvider(FootballDataProvider):
    """Convert Metrica's wide 0-1 tracking CSVs to unified frames.

    Sample Games 1 and 2 ship as wide CSV files; Sample Game 3 ships only in
    the FIFA EPTS format (metadata XML, channel tracking text, event JSON)
    and is parsed by the dedicated EPTS adapter with the same output schema.
    """

    provider_id = "metrica"
    display_name = "Metrica Sports Sample Data"

    def get_capabilities(
        self,
        source: str | Path | None = None,
    ) -> ProviderCapabilities:
        """Return available layers for the CSV or EPTS sample formats."""
        if source is None:
            return ProviderCapabilities(
                continuous_tracking=True,
                ball_tracking=True,
                dynamic_events=True,
            )
        root = Path(source)
        if _is_epts_root(root):
            files = epts_paths(root)
            return ProviderCapabilities(
                continuous_tracking=(
                    files["metadata"].exists() and files["tracking"].exists()
                ),
                ball_tracking=files["tracking"].exists(),
                dynamic_events=files["events"].exists(),
            )
        files = _resolve_files(root)
        return ProviderCapabilities(
            continuous_tracking=(
                files["home"].exists() and files["away"].exists()
            ),
            ball_tracking=files["home"].exists(),
            dynamic_events=files["events"].exists(),
        )

    def inspect_source(self, source: str | Path) -> dict[str, Any]:
        """Inspect the standard Sample Game files in either format."""
        root = Path(source)
        if _is_epts_root(root):
            files = epts_paths(root)
            return {
                "exists": root.is_dir(),
                "path": str(root),
                "format": "epts_fifa",
                "files": {key: value.exists() for key, value in files.items()},
                "capabilities": self.get_capabilities(root).to_dict(),
                "identity": "anonymous",
            }
        files = _resolve_files(root)
        return {
            "exists": root.is_dir(),
            "path": str(root),
            "format": "csv_wide",
            "files": {key: value.exists() for key, value in files.items()},
            "capabilities": self.get_capabilities(root).to_dict(),
            "identity": "anonymous",
        }

    def load_events(self, source: str | Path) -> pd.DataFrame:
        """Load the synchronized native events without inventing fields."""
        root = Path(source)
        if _is_epts_root(root):
            path = epts_paths(root)["events"]
            if not path.exists():
                raise FileNotFoundError(f"Metrica EPTS events not found: {path}")
            metadata = parse_epts_metadata(epts_paths(root)["metadata"])
            return load_epts_events_dataframe(path, metadata)
        path = _resolve_files(root)["events"]
        if not path.exists():
            raise FileNotFoundError(f"Metrica event CSV not found: {path}")
        return pd.read_csv(path)

    def load_roster(self, source: str | Path) -> dict[str, dict[str, Any]]:
        """Return provider-documented roster positions when published.

        Only the EPTS sample (Game 3) declares per-player position metadata;
        the CSV samples publish anonymous shirt numbers without positions.
        """
        root = Path(source)
        if not _is_epts_root(root):
            return {}
        metadata = parse_epts_metadata(epts_paths(root)["metadata"])
        return epts_roster(metadata)

    def load_tracking(
        self,
        source: str | Path,
        max_frames: int | None = None,
        config: TrackingConfig | None = None,
    ):
        """Load a bounded continuous sequence from both anonymous teams."""
        root = Path(source)
        if _is_epts_root(root):
            return self._load_epts_tracking(root, max_frames, config)
        files = _resolve_files(root)
        if not files["home"].exists() or not files["away"].exists():
            raise FileNotFoundError(
                "Metrica Sample Game requires both home and away tracking CSVs."
            )
        home = _read_tracking_team(files["home"], "Home", max_frames, include_ball=True)
        away = _read_tracking_team(files["away"], "Away", max_frames, include_ball=False)
        rows = pd.concat([home, away], ignore_index=True)
        sequence = load_tracking_dataframe(
            rows,
            config=config,
            source_label=root.name,
            metadata={
                "provider": self.display_name,
                "native_coordinates": "0-1, origin at top left",
                "native_pitch_metres": "105 x 68",
                "identity": "anonymous player numbers only",
                "direction_standard": "x=0 left, x=120 right",
                "limitations": self.get_limitations(),
            },
        )
        _attach_metrica_events(sequence, self.load_events(root))
        for frame in sequence.frames:
            frame.frame_source = "metrica_tracking_csv"
            for player in frame.players:
                player.identity_source = "metrica_anonymous_player_number"
        return sequence

    def _load_epts_tracking(
        self,
        root: Path,
        max_frames: int | None,
        config: TrackingConfig | None,
    ):
        """Load the EPTS FIFA sample through the declared channel mapping."""
        files = epts_paths(root)
        if not files["metadata"].exists() or not files["tracking"].exists():
            raise FileNotFoundError(
                "Metrica Sample Game 3 requires the EPTS metadata XML and tracking TXT."
            )
        metadata = parse_epts_metadata(files["metadata"])
        rows = load_epts_tracking_rows(files["tracking"], metadata, max_frames)
        sequence = load_tracking_dataframe(
            rows,
            config=config,
            source_label=root.name,
            metadata={
                "provider": self.display_name,
                "native_coordinates": "0-1, origin at top left",
                "native_pitch_metres": "105 x 68",
                "identity": "anonymous player numbers only",
                "direction_standard": "x=0 left, x=120 right",
                "format": "epts_fifa",
                "frame_rate": metadata["frame_rate"],
                "limitations": self.get_limitations(),
            },
        )
        _attach_metrica_events(sequence, self.load_events(root))
        for frame in sequence.frames:
            frame.frame_source = "metrica_epts_tracking_txt"
            for player in frame.players:
                player.identity_source = "metrica_anonymous_player_number"
        return sequence

    def get_attribution(self) -> str:
        """Return the requested repository acknowledgement."""
        return "Source: Metrica Sports Sample Data."

    def get_limitations(self) -> list[str]:
        """Return sample-specific identity and licensing boundaries."""
        return [
            "The matches, teams, players, competition, and season are anonymized.",
            "Do not infer or guess real identities from the sample.",
            "The repository asks public users to acknowledge Metrica Sports.",
        ]


def _resolve_files(root: Path) -> dict[str, Path]:
    """Resolve expected files after the downloader's stable renaming."""
    game_number = "2" if root.name == "sample-game-2" else "1"
    prefix = f"Sample_Game_{game_number}"
    return {
        "home": root / f"{prefix}_RawTrackingData_Home_Team.csv",
        "away": root / f"{prefix}_RawTrackingData_Away_Team.csv",
        "events": root / f"{prefix}_RawEventsData.csv",
    }


def _read_tracking_team(
    path: Path,
    team_name: str,
    max_frames: int | None,
    include_ball: bool,
) -> pd.DataFrame:
    """Convert one wide Metrica team file into long normalized rows."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        team_row = next(reader)
        id_row = next(reader)
        label_row = next(reader)
    data = pd.read_csv(
        path,
        skiprows=3,
        header=None,
        nrows=max_frames,
        low_memory=False,
    )
    if data.shape[1] < 5:
        raise ValueError(f"Metrica tracking CSV has too few columns: {path}")
    rows: list[dict[str, Any]] = []
    for column in range(3, data.shape[1] - 1, 2):
        label = str(label_row[column] or "").strip()
        player_id = str(id_row[column] or "").strip()
        is_ball = label.lower() == "ball"
        if is_ball and not include_ball:
            continue
        if not is_ball and not player_id:
            continue
        for index, x_value in data[column].items():
            y_value = data.iat[index, column + 1]
            if pd.isna(x_value) or pd.isna(y_value):
                continue
            x, y = normalized_unit_to_pitch(float(x_value), float(y_value))
            period = data.iat[index, 0]
            frame_id = data.iat[index, 1]
            timestamp = data.iat[index, 2]
            rows.append(
                {
                    "frame_id": str(int(frame_id)),
                    "timestamp": timestamp,
                    "period": period,
                    "entity_type": "ball" if is_ball else "player",
                    "player_id": None if is_ball else f"{team_name}-{player_id}",
                    "player_name": None,
                    "team_id": None if is_ball else team_name.lower(),
                    "team_name": None if is_ball else team_name,
                    "x": x,
                    "y": y,
                }
            )
    return pd.DataFrame(rows)


def _attach_metrica_events(sequence, events: pd.DataFrame) -> None:
    """Attach native events at their documented synchronized start frame."""
    required = {"Start Frame", "Type", "Team"}
    if not required.issubset(events.columns):
        sequence.metadata["native_event_context"] = "columns unavailable"
        return
    event_map: dict[tuple[int, str], dict[str, Any]] = {}
    for event_id, row in events.iterrows():
        frame_number = pd.to_numeric(row.get("Start Frame"), errors="coerce")
        period = pd.to_numeric(row.get("Period"), errors="coerce")
        if pd.isna(frame_number) or pd.isna(period):
            continue
        event_map.setdefault(
            (int(period), str(int(frame_number))),
            {
                "event_id": f"metrica-{event_id}",
                "event_type": str(row.get("Type") or ""),
                "subtype": (
                    None
                    if pd.isna(row.get("Subtype"))
                    else str(row.get("Subtype"))
                ),
                "team": str(row.get("Team") or ""),
                "player": (
                    None
                    if pd.isna(row.get("From"))
                    else str(row.get("From"))
                ),
            },
        )
    attached = 0
    for frame in sequence.frames:
        event = event_map.get((frame.period, frame.frame_id))
        if event:
            frame.event = event
            attached += 1
    sequence.metadata["native_event_context"] = {
        "event_rows": int(len(events)),
        "events_attached_to_loaded_clip": attached,
        "synchronization_key": "Period + Start Frame",
    }
