"""Write an additive display audit without outcomes, predictions or personal opinions."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import partition_network as pn


def main() -> None:
    """Audit all native frames of the selected real case and all frozen case origins."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    source = ROOT/"outputs/wide_pressure/20260928-wide-pressure-v1a/cases"
    files = sorted(source.glob("*.json"))
    records, hashes = [], {}
    for path in files:
        raw = path.read_bytes();hashes[path.name] = hashlib.sha256(raw).hexdigest();case = json.loads(raw)
        origin = next(i for i,f in enumerate(case["frames"]) if f["timestamp"] == case["timestamp"])
        indices = range(len(case["frames"])) if case["case_id"] == "5ad41431ee0760790fb6" else [origin]
        configs = [pn.PartitionConfig(grouping=mode,group_radius_m=radius,edge_length_m=length)
                   for mode,radii in (("local",(15.,20.)),("goal",(30.,40.,50.)))
                   for radius in radii for length in (15.,20.)]
        for config in configs:
            for index in indices:
                row = pn.partition_frame(case,index,config)
                g = row["graph"]
                for variant in ("original","0.5","2"):
                    v = g["variants"][variant] if g else None
                    records.append({"case_id":case["case_id"],"match_id":case["match_id"],"frame_index":index,
                        "timestamp":row["timestamp"],"is_origin":index==origin,
                        "grouping":config.grouping,"group_radius_m":config.group_radius_m,
                        "edge_length_m":config.edge_length_m,"variant":variant,"status":row["status"],
                        "partition_status":g["partition_status"] if g else "unavailable",
                        "group_a_count":len(g["group_a_ids"]) if g else None,
                        "group_b_count":len(g["group_b_ids"]) if g else None,
                        "cut_size":v["cut_size"] if v else None,
                        "excluded_crossing_count":len(v["excluded_crossing_ids"]) if v else None,
                        "reachable_teammates":len(v["root_reachable_ids"]) if v else None,
                        "lost_reachable_ids":"|".join(v["lost_reachable_ids"]) if v else "",
                        "input_sha256":row["input_sha256"]})
        assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.name]
    if not records:
        raise RuntimeError("No frozen cases available")
    target=args.output/"frame_comparisons.csv"
    with target.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    code_paths=[ROOT/"analytics/football_analytics"/name for name in ("partition_network.py","reception_network.py","passing_structure.py","pressing_dynamics.py")]
    manifest={"status":"completed","nature":"exploratory_display_not_prediction","case_count":len(files),
        "comparison_rows":len(records),"primary_case_native_frames":len({r["frame_index"] for r in records if r["case_id"]=="5ad41431ee0760790fb6"}),
        "parameters":asdict(pn.PartitionConfig()),"source_sha256":hashes,
        "code_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in code_paths},
        "protocol_sha256":hashlib.sha256((ROOT/"docs/preregistration/2026-10-21-partition-network-display-v1.md").read_bytes()).hexdigest(),
        "files":{"frame_comparisons.csv":hashlib.sha256(target.read_bytes()).hexdigest()},
        "human_reviews_submitted":0,"old_outputs_modified":False,"predictions_trained":False}
    (args.output/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(json.dumps({k:manifest[k] for k in ("status","case_count","comparison_rows","primary_case_native_frames")}))


if __name__=="__main__":
    main()
