"""Generate Metrica event-to-tracking alignment quality evidence."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.config import EventTrackingAlignmentConfig  # noqa: E402
from football_analytics.defensive_forces import load_game_arrays  # noqa: E402
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    load_metrica_events,
)
from football_analytics.event_tracking_alignment import (  # noqa: E402
    audit_metrica_event_alignment,
)


DATA = ROOT / "data" / "downloads" / "metrica"
OUTPUT = ROOT / "outputs" / "event_tracking_alignment"
GAME_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")


def run_audit() -> dict[str, Any]:
    """Audit all three Metrica games without pooling provider sources."""
    config = EventTrackingAlignmentConfig()
    config.validate()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    summaries: list[dict[str, Any]] = []
    event_rows: list[dict[str, Any]] = []
    for game_id in GAME_IDS:
        root = DATA / game_id
        audit = audit_metrica_event_alignment(
            load_game_arrays(root),
            load_metrica_events(root),
            config,
        )
        payload = audit.to_dict()
        (OUTPUT / f"{game_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        summaries.append({"game_id": game_id, **audit.summary})
        for row in audit.rows:
            event_rows.append({
                "game_id": game_id,
                **row,
                "reason_codes": json.dumps(
                    row.get("reason_codes") or [], ensure_ascii=False
                ),
            })
        print(
            f"{game_id}: {audit.summary['matched_event_count']}/"
            f"{audit.summary['applicable_event_count']} matched",
            flush=True,
        )
    _write_csv(OUTPUT / "events.csv", event_rows)
    flattened = [
        {
            key: value
            for key, value in row.items()
            if key != "by_event_type"
        }
        for row in summaries
    ]
    _write_csv(OUTPUT / "summary.csv", flattened)
    aggregate = {
        "schema_version": 1,
        "source": "Metrica Sports Sample Games 1-3",
        "source_pooled": False,
        "parameters": config.to_dict(),
        "games": summaries,
        "all_games_passed": all(
            bool(row["quality_gate_passed"]) for row in summaries
        ),
        "limitations": [
            "The audit does not overwrite provider event frames.",
            "Distance consistency is not proof that an event label is correct.",
            "Metrica identities are anonymous and cannot support named-player conclusions.",
        ],
    }
    (OUTPUT / "latest.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return aggregate


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write deterministic UTF-8 CSV evidence."""
    if not rows:
        raise ValueError("Cannot write an empty alignment table")
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    print(json.dumps(run_audit(), ensure_ascii=False, indent=2))
