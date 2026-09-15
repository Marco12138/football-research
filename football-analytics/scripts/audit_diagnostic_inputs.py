"""Append an input-level audit; do not infer raw quality from cleaned arrays."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics.reconstruction_diagnostics import time_audit
from football_analytics.defensive_forces_skillcorner import _timestamp_seconds
from football_analytics.providers.metrica_epts import parse_epts_metadata, _period_for


def audit(source: str, match_id: str) -> dict:
    """Measure raw ordering and identity flags before provider adapters run."""
    root = ROOT/"data/downloads"/source.lower()/match_id
    times, periods, keys = [], [], []
    total, excluded, empty, duplicate_player_ids = 0, 0, 0, 0
    detected = finite = unknown_flags = 0
    if source == "SkillCorner":
        for line in (root/f"{match_id}_tracking_extrapolated.jsonl").open():
            row = json.loads(line); total += 1
            t, period = _timestamp_seconds(row.get("timestamp")), row.get("period")
            if t is None or period not in (1, 2):
                excluded += 1; continue
            times.append(t); periods.append(period); keys.append((period, row["frame"]))
            players = row.get("player_data") or []
            ids = [r.get("player_id") for r in players]
            duplicate_player_ids += len(ids)-len(set(ids))
            available = [r for r in players if r.get("x") is not None and r.get("y") is not None]
            empty += int(not available)
            finite += len(available)
            detected += sum(r.get("is_detected") is True for r in available)
            unknown_flags += sum(r.get("is_detected") is None for r in available)
        time_source = "provider_period_timestamp"
    elif match_id != "sample-game-3":
        # Each team file must be ordered; repeated frame numbers across teams are not duplicates.
        for path in sorted(root.glob("*Tracking*.csv")):
            with path.open() as stream:
                reader = csv.reader(stream)
                next(reader); next(reader); next(reader)
                for row in reader:
                    total += 1
                    period, frame, t = int(row[0]), int(row[1]), float(row[2])
                    times.append(t); periods.append(period+(0 if "Home" in path.name else 10)); keys.append((path.name, frame))
                    values = np.array([float(v) if v else np.nan for v in row[3:]], dtype=float)
                    finite += int(np.all(np.isfinite(values.reshape(-1,2)[:-1]),axis=1).sum())
                    empty += int(not np.isfinite(values[:-2]).any())
        time_source = "provider_Time_seconds_per_team_file"
    else:
        metadata = parse_epts_metadata(root/"Sample_Game_3_metadata.xml")
        for line in (root/"Sample_Game_3_tracking.txt").open():
            total += 1
            frame_text, payload = line.split(":", 1); frame = int(frame_text)
            period = _period_for(metadata["halves"], frame)
            if period is None:
                excluded += 1; continue
            times.append(frame/metadata["frame_rate"]); periods.append(period); keys.append((period, frame))
            players = payload.split(":")[0].split(";")
            valid = sum(np.isfinite([float(x) for x in p.split(",")]).all() for p in players if p)
            finite += int(valid); empty += int(not valid)
        time_source = "provider_frame_number_divided_by_metadata_frame_rate_not_explicit_timestamp"
    return {"source": source,"match_id":match_id,"scope":"raw_before_adapter", "raw_records":total,
            "out_of_play_or_missing_time_records":excluded,"empty_player_records_in_valid_period":empty,
            "duplicate_frame_records":len(keys)-len(set(keys)),"duplicate_player_ids_within_frame":duplicate_player_ids if source=="SkillCorner" else None,
            "finite_player_coordinates":finite,"detected_coordinates":detected if source=="SkillCorner" else None,
            "unknown_detection_flags":unknown_flags if source=="SkillCorner" else None,
            "time_source":time_source,"supplier_smoothing_parameters":"unknown", "reference_truth":"supplier_positions_not_noise_free",
            **time_audit(np.array(times),np.array(periods))}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("run_dir",type=Path);args=parser.parse_args()
    manifest=json.loads((args.run_dir/"manifest.json").read_text())
    out=args.run_dir/"raw_input_audit.json"
    if out.exists():
        raise SystemExit("Refusing to overwrite an input audit")
    rows=[audit(r["source"],r["match_id"]) for r in manifest["data_quality"]]
    out.write_text(json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(rows,ensure_ascii=False))
