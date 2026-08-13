"""Package a compact Metrica analysis snapshot without raw tracking files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil


ANALYSIS_ID = "261d970b-f5f5-4c1d-9f59-e0bcc9365c58"


def build_phase2_product_seed(
    result_path: Path,
    report_path: Path,
    sequence_path: Path,
    output_dir: Path,
    analysis_id: str = ANALYSIS_ID,
) -> Path:
    """Write a public product snapshot that points to verified Phase-2 evidence."""
    result = json.loads(result_path.read_text(encoding="utf-8"))
    sequence = json.loads(sequence_path.read_text(encoding="utf-8"))
    metrics = result.setdefault("metrics", {})
    key_moments = metrics.get("key_moments", [])
    research_cards = metrics.get("key_moment_research_cards", [])
    brief = metrics.get("brief_key_moments", [])
    metrics.update(
        {
            "key_moment_count": len(key_moments),
            "key_moment_research_card_count": len(research_cards),
            "brief_key_moment_count": len(brief),
            "goal_key_moment_count": sum(
                "goal" in row.get("categories", []) for row in research_cards
            ),
        }
    )
    result.setdefault("data_quality", {})["defensive_interaction"] = {
        "available": True,
        "dataset_id": sequence["dataset_id"],
        "frame_count": sequence["frame_count"],
        "observed_player_count_per_frame": 22,
        "is_interpolated": False,
        "sequence_start_seconds": sequence["frames"][0]["timestamp"],
        "sequence_end_seconds": sequence["frames"][-1]["timestamp"],
    }
    result["summary"] = [
        f"Phase 2 防守交互作用已产品化：{sequence['frame_count']} 个真实 tracking 帧、匿名球员和六类可解释作用项可逐帧复核。",
        "该比赛使用整场留出折系数；改善幅度与消融结果仅作三场 Metrica 样例内证据。",
        *(result.get("summary") or []),
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / "result.json"
    destination.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    shutil.copy2(report_path, output_dir / "report.md")
    _write_compact_animation(sequence, output_dir, analysis_id)
    return destination


def _write_compact_animation(
    sequence: dict,
    output_dir: Path,
    analysis_id: str,
) -> None:
    """Expose the observed 81-frame research sequence as standard playback."""
    animation_dir = output_dir / "animation" / "continuous_tracking"
    chunks_dir = animation_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    previous_timestamp = None
    for source in sequence["frames"]:
        timestamp = float(source["timestamp"])
        players = [
            {
                "player_id": player["id"],
                "player_name": player.get("name"),
                "team_id": str(player["team"]).lower(),
                "team_name": player["team"],
                "x": player["x"],
                "y": player["y"],
                "vx": None,
                "vy": None,
                "speed": None,
                "orientation": None,
                "identity_source": "metrica_anonymous_player_number",
                "kinematics_source": "not_exported_in_compact_sequence",
                "is_provider_extrapolated": False,
                "is_interpolated": False,
                "abnormal_speed": False,
                "position_valid": True,
            }
            for player in source["players"]
        ]
        event = source.get("event")
        frames.append(
            {
                "frame_id": str(source["frame_id"]),
                "event_id": None,
                "timestamp": timestamp,
                "period": int(source["period"]),
                "frame_source": "metrica_phase2_observed_sequence",
                "is_observed": True,
                "is_interpolated": False,
                "gap_from_previous_seconds": (
                    None
                    if previous_timestamp is None
                    else round(timestamp - previous_timestamp, 4)
                ),
                "ball": (
                    {
                        "x": source["ball"]["location"][0],
                        "y": source["ball"]["location"][1],
                    }
                    if source.get("ball", {}).get("observed")
                    and source["ball"].get("location")
                    else None
                ),
                "players": players,
                "event": (
                    {
                        "event_type": event.get("type"),
                        "team": event.get("team"),
                        "player": event.get("player"),
                        "subtype": event.get("subtype"),
                    }
                    if event
                    else None
                ),
                "scalar_fields": {
                    "difference": source.get("pitch_control", {}).get(
                        "advantage"
                    )
                },
                "vector_field": None,
                "quality_notes": [],
            }
        )
        previous_timestamp = timestamp
    chunk_id = "phase2-key-sequence"
    chunk_payload = {
        "data_mode": "continuous_tracking",
        "frames": frames,
        "schema_version": 2,
        "analysis_id": analysis_id,
        "revision": 1,
        "chunk_id": chunk_id,
    }
    chunk_path = chunks_dir / f"{chunk_id}.json"
    chunk_path.write_text(
        json.dumps(chunk_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    manifest = {
        "schema_version": 2,
        "analysis_id": analysis_id,
        "revision": 1,
        "data_mode": "continuous_tracking",
        "total_frames": len(frames),
        "observed_frames": len(frames),
        "interpolated_frames": 0,
        "start_time": frames[0]["timestamp"],
        "end_time": frames[-1]["timestamp"],
        "estimated_fps": sequence.get("display_fps", 10.0),
        "teams": {"home": "Home", "away": "Away"},
        "capabilities": {
            "positions": True,
            "ball": True,
            "scalar_field": True,
            "vector_field": False,
            "labels": True,
            "trails": False,
        },
        "unsupported": [
            "The compact product sequence omits velocity vectors and trails."
        ],
        "model_parameters": {
            "source": "defensive_forces_phase2_key_sequence",
            "kinematics": None,
        },
        "chunks": [
            {
                "chunk_id": chunk_id,
                "period": frames[0]["period"],
                "start_time": frames[0]["timestamp"],
                "end_time": frames[-1]["timestamp"],
                "frame_count": len(frames),
                "uncompressed_bytes": chunk_path.stat().st_size,
                "url": (
                    f"/api/football/analyses/{analysis_id}/animation/chunks/"
                    f"{chunk_id}?revision=1"
                ),
            }
        ],
        "limitations": sequence.get("limitations", []),
    }
    (animation_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    """Build the compact snapshot from explicit local artifact paths."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--sequence", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--analysis-id", default=ANALYSIS_ID)
    args = parser.parse_args()
    destination = build_phase2_product_seed(
        args.result,
        args.report,
        args.sequence,
        args.output_dir,
        args.analysis_id,
    )
    print(destination)


if __name__ == "__main__":
    main()
