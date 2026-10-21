"""Append-only local audit of the second Metrica case; no model fitting or reviews."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import reception_network, passing_structure, pressing_dynamics


def main() -> None:
    """Write reproducible current-frame diagnostics to a new, explicit batch directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    path = ROOT/"outputs/wide_pressure/20260928-wide-pressure-v1a/cases/5ad41431ee0760790fb6.json"
    case = json.loads(path.read_text())
    rows = [reception_network.reception_frame(case, i) for i in range(len(case["frames"]))]
    origin = next(r for r in rows if r["timestamp"] == case["timestamp"])
    output = {"case_id": case["case_id"], "match_id": case["match_id"], "source": "Metrica",
              "status": "local_exploratory", "frame_count": len(rows), "sampling": "all_native_frames",
              "origin": origin, "failures": [{"frame_index": r["frame_index"], "status": r["status"],
              "local_reason": r["local_reason"]} for r in rows if r["status"] != "ok" or r["local_status"] != "ok"],
              "human_reviews_submitted": 0, "prediction_accuracy": None}
    for name, data in (("frames.json", rows), ("summary.json", output)):
        (args.output/name).write_text(json.dumps(data, indent=2, allow_nan=False)+"\n")
    files = [Path(m.__file__) for m in (reception_network, passing_structure, pressing_dynamics)]
    files += [ROOT/"docs/reports/2026-10-21-local-reception-network.md", path]
    manifest = {"case_id": case["case_id"], "version": reception_network.CONFIG.version,
                "source_and_code_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                "outputs_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(args.output.iterdir())}}
    (args.output/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(json.dumps({"frames": len(rows), "origin": {k: {f: v[f] for f in ("direct_ids", "second_ids", "bridge_count")}
                     for k, v in origin["networks"].items()}, "unavailable_ball_lane_frames": len(output["failures"])}))


if __name__ == "__main__":
    main()
