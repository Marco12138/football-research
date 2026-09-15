"""Run versioned coverage audits without fitting models or overwriting results.

The v1 script is archived in docs/reports/archive. Missing detection metadata is
unknown, not all-observed. Every run writes a fresh directory with input hashes.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.coverage_audit import (  # noqa: E402
    MIN_CORRELATION_PAIRS, SCHEMA_VERSION, audit_game,
)

OUTPUT = ROOT / "outputs" / "coverage_audit_v2"


def sha256_file(path: Path) -> str:
    """Hash inputs without loading entire tracking files into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def summary_row(report: dict[str, Any]) -> dict[str, Any]:
    """Flatten diagnostics; unavailable data remains blank, never zero."""
    detected = report["coverage_detected"]
    teams = report["team_detected_counts"]
    association = report["missingness_associations"].get("count_vs_ball_to_nearest_goal", {})
    return {
        "source": report["source"], "match_id": report["match_id"],
        "frames": report["frames"],
        "available_frames": report["cohorts"]["player_coordinates_available"],
        "correlation_frames": report["cohorts"]["player_and_ball_coordinates_available"],
        "roster_including_substitutes": report["roster_players_including_substitutes"],
        "observation_status": report["observation_status"],
        "median_finite_available_frames": report["coverage_available"]["available_frames"]["median"],
        "median_detected_available_frames": detected.get("available_frames", {}).get("median"),
        "detected_share_of_finite": detected["detected_share_of_finite"],
        "absolute_mean_team_gap": teams.get("absolute_mean_gap"),
        "mean_absolute_frame_team_gap": teams.get("mean_absolute_frame_gap"),
        "rho_detected_count_vs_ball_to_goal": association.get("rho"),
        "rho_status": association.get("status", "unavailable"),
        "admission_status": report["admission"]["status"],
    }


def write_reports(reports: list[dict[str, Any]], output: Path, manifest: dict[str, Any]) -> None:
    """Create a fresh run directory and serialize strict JSON plus CSV."""
    if not reports:
        raise ValueError("At least one report is required")
    names = [f"coverage_{r['source'].lower()}_{r['match_id']}.json" for r in reports]
    if len(names) != len(set(names)) or any(Path(name).name != name for name in names):
        raise ValueError("Report identifiers must be unique and safe filenames")
    payloads = {name: json.dumps(r, indent=2, ensure_ascii=False, allow_nan=False) for name, r in zip(names, reports)}
    manifest_text = json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False)
    output.mkdir(parents=True, exist_ok=False)
    for name, content in payloads.items():
        (output / name).write_text(content + "\n", encoding="utf-8")
    with (output / "coverage_summary.csv").open("w", newline="", encoding="utf-8") as handle:
        rows = [summary_row(r) for r in reports]
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (output / "manifest.json").write_text(manifest_text + "\n", encoding="utf-8")


def main() -> None:
    """Read selected matches and save audit v2 without performance metrics."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, choices=("Metrica", "SkillCorner"))
    parser.add_argument("--match", action="append", required=True)
    parser.add_argument("--data-root", type=Path)
    parser.add_argument("--output-dir", type=Path, help="Must not already exist")
    parser.add_argument("--min-pairs", type=int, default=MIN_CORRELATION_PAIRS)
    args = parser.parse_args()
    match_ids = sorted(set(args.match))
    if args.min_pairs < 2 or any(Path(m).name != m or m in (".", "..") for m in match_ids):
        parser.error("Match ids must be directory names; min-pairs must be at least two")
    source_dir = "metrica" if args.source == "Metrica" else "skillcorner"
    data_root = args.data_root or ROOT / "data" / "downloads" / source_dir
    output = args.output_dir or OUTPUT / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if output.exists():
        parser.error(f"Refusing to overwrite existing output: {output}")
    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION, "source": args.source, "match_ids": match_ids,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "parameters": {"min_pairs": args.min_pairs},
        "code_sha256": {
            str(p.relative_to(ROOT)): sha256_file(p) for p in (
                Path(__file__).resolve(), ROOT / "analytics/football_analytics/coverage_audit.py",
                ROOT / "analytics/football_analytics/defensive_forces.py",
                ROOT / "analytics/football_analytics/defensive_forces_skillcorner.py",
            )
        },
        "input_sha256": {}, "model_fitting": False, "admission_evaluated": False,
    }
    reports: list[dict[str, Any]] = []
    for match_id in match_ids:
        path = data_root / match_id
        if not path.is_dir():
            parser.error(f"Missing match directory: {path}")
        inputs = sorted(p for p in path.rglob("*") if p.is_file() and p.suffix in (".csv", ".json", ".jsonl"))
        for p in inputs:
            manifest["input_sha256"][f"{match_id}/{p.relative_to(path)}"] = sha256_file(p)
        if args.source == "Metrica":
            from football_analytics.defensive_forces import load_game_arrays

            game = load_game_arrays(path)
        else:
            from football_analytics.defensive_forces_skillcorner import load_skillcorner_phase2_game

            game, *_ = load_skillcorner_phase2_game(path)
        report = audit_game(game, match_id, args.source, min_pairs=args.min_pairs)
        reports.append(report)
        print(json.dumps(summary_row(report), ensure_ascii=False, allow_nan=False), flush=True)
    manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_reports(reports, output, manifest)
    print(f"Saved descriptive audit to {output}")


if __name__ == "__main__":
    main()
