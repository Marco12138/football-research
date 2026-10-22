"""Supplementary data-integrity audit: distinguish duplicate rows from conflicting positions."""
from __future__ import annotations
import argparse
import bz2
from collections import Counter
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
from football_analytics.pff_audit import MATCH_IDS, sha256

SPATIAL_KEYS = ("homePlayers", "awayPlayers", "homePlayersSmoothed", "awayPlayersSmoothed", "balls", "ballsSmoothed")


def classify(previous: dict, current: dict) -> str:
    """Compare same-time native positions without resolving conflicts by averaging."""
    if previous.get("frameNum") != current.get("frameNum"):
        return "same_time_different_frame_number"
    if all(previous.get(k) == current.get(k) for k in SPATIAL_KEYS):
        return "identical_spatial_payload"
    return "conflicting_spatial_payload"


def main() -> None:
    """Append duplicate diagnostics without rewriting the original whole-file run."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--tracking-dir",type=Path,default=Path("/Volumes/SANDISK ELE/Tracking Data"))
    args=parser.parse_args()
    output=args.output/"duplicate_supplement"
    output.mkdir(exist_ok=False)
    summaries,examples=[],[]
    for mid in MATCH_IDS:
        path=args.tracking_dir/f"{mid}.jsonl.bz2"
        counts=Counter();previous=None
        with bz2.open(path,"rt") as stream:
            for line_number,line in enumerate(stream,1):
                if not line.strip():continue
                try:row=json.loads(line)
                except ValueError:
                    counts["invalid_json"]+=1;previous=None;continue
                counts["rows"]+=1
                if previous and previous.get("period")==row.get("period") and previous.get("videoTimeMs")==row.get("videoTimeMs"):
                    category=classify(previous,row);counts[category]+=1
                    if counts[category]<=3:
                        examples.append({"match_id":mid,"line_number":line_number,"period":row.get("period"),"videoTimeMs":row.get("videoTimeMs"),"frame":row.get("frameNum"),"category":category,"previous_game_event_id":previous.get("game_event_id"),"current_game_event_id":row.get("game_event_id")})
                previous=row
        record={"match_id":mid,**dict(counts),"source_sha256":sha256(path)}
        summaries.append(record);print(json.dumps(record),flush=True)
    fields=list(dict.fromkeys(k for r in summaries for k in r))
    with (output/"summary.csv").open("w",newline="",encoding="utf-8-sig") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(summaries)
    (output/"examples.json").write_text(json.dumps(examples,indent=2))
    (output/"manifest.json").write_text(json.dumps({"analysis_type":"post_audit_descriptive_integrity_check_not_model_selection","script_sha256":sha256(Path(__file__)),"definition":"adjacent same-period, same-video-time rows; strict equality of native spatial payload including supplier flags/speed; no deduplication applied","summaries":summaries},indent=2))


if __name__=="__main__":main()
