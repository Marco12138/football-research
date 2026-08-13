#!/usr/bin/env python3
"""Package every Metrica shot as a compact selectable web replay."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.defensive_forces import infer_position_groups, load_game_arrays  # noqa: E402
from football_analytics.defensive_forces_phase2 import infer_possession_event_first, load_metrica_events  # noqa: E402
from football_analytics.defensive_sequence import build_key_sequence, list_shot_anchors  # noqa: E402


GAME_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")


def build_all() -> list[dict[str, object]]:
    """Build five-fps, four-metre-grid shot clips for all three samples."""
    report = json.loads(
        (ROOT / "outputs" / "defensive_forces" / "phase2.json").read_text(
            encoding="utf-8"
        )
    )
    scales = report.get("selected_distance_scales_metres")
    rows: list[dict[str, object]] = []
    for game_id in GAME_IDS:
        dataset_id = f"metrica-{game_id}"
        data_root = ROOT / "data" / "downloads" / "metrica" / game_id
        output = ROOT / "outputs" / "defensive_forces" / "sequences" / game_id
        model = json.loads((output / "held_out_model.json").read_text(encoding="utf-8"))
        game = load_game_arrays(data_root)
        events = load_metrica_events(data_root)
        groups = infer_position_groups(game)
        possession = infer_possession_event_first(game, events)
        horizon = SimpleNamespace(horizon_frames=10, duration_seconds=0.4)
        for anchor in list_shot_anchors(events):
            frame = int(anchor["anchor_frame"])
            path = output / f"shot-{frame}.json"
            payload = build_key_sequence(
                game,
                events,
                groups,
                possession,
                model,
                horizon,
                before_seconds=8.0,
                display_fps=5.0,
                anchor_frame=frame,
                dataset_id=dataset_id,
                force_scales=scales,
                control_cell_metres=4.0,
            )
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            rows.append(
                {
                    "dataset_id": dataset_id,
                    "anchor_frame": frame,
                    "timestamp": anchor["timestamp"],
                    "is_goal": anchor["is_goal"],
                    "frame_count": payload["frame_count"],
                    "path": str(path.relative_to(ROOT)),
                }
            )
            print(f"built {dataset_id} shot {frame}", flush=True)
    manifest = ROOT / "outputs" / "defensive_forces" / "sequences" / "manifest.json"
    manifest.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return rows


if __name__ == "__main__":
    print(f"packaged {len(build_all())} shot sequences")
