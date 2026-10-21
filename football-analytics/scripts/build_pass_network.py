"""Freeze three existing candidate identities, then append topology diagnostics."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from football_analytics import pass_network

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "docs/preregistration/2026-10-21-pass-network-comparison-v1.md"


def digest(path: Path) -> str:
    """Hash exact file bytes without publishing private runtime contents."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, value: object) -> None:
    """Create strict UTF-8 diagnostic JSON."""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)+"\n")


def build(run_id: str) -> Path:
    """Refuse overwrite; the input list and hashes precede all new calculations."""
    if not run_id.replace("-", "").isalnum():
        raise ValueError("Use an alphanumeric run ID")
    out = ROOT/"outputs/structure_diagnostics"/run_id
    out.mkdir(exist_ok=False, parents=True)
    sources = [ROOT/"outputs/wide_pressure/20260928-wide-pressure-v1a/cases"/f"{c}.json" for c in pass_network.CASE_IDS]
    code = [ROOT/PROTOCOL, Path(__file__), Path(pass_network.__file__)]
    for name in ("partition_network", "reception_network", "passing_structure", "lane_evidence"):
        code.append(ROOT/f"analytics/football_analytics/{name}.py")
    save(out/"freeze.json", {"run_id": run_id, "analysis": "exploratory_retrospective_no_training",
        "case_order": pass_network.CASE_IDS, "seed": None,
        "inputs": {str(p.relative_to(ROOT)): digest(p) for p in sources},
        "code_protocol": {str(p.relative_to(ROOT)): digest(p) for p in code}})
    (out/"protocol.md").write_bytes((ROOT/PROTOCOL).read_bytes())
    rows, packets = [], []
    for path in sources:
        packet = pass_network.compare_case(json.loads(path.read_text()))
        packets.append(packet);save(out/f"{packet['case_id']}.json",packet)
        for comparison in packet["comparisons"]:
            event = comparison["evidence"]
            for network in comparison["networks"]:
                for rule in ("original", "0.5", "2"):
                    value = network["variants"].get(rule, {})
                    row = {"case_id":packet["case_id"],"match_id":packet["match_id"],"event_id":event["event_id"],
                        "event_time":event["event_time"],"pre_time":network["timestamp"],"carrier":packet["carrier_id"],
                        "receiver":event["receiver_id"],"grouping":network["parameters"]["grouping"],
                        "radius_m":network["parameters"]["group_radius_m"],"edge_length_m":network["parameters"]["edge_length_m"],
                        "rule":rule,"status":value.get("status",network["status"]),"distance_m":(value.get("pair") or {}).get("distance_m")}
                    for key in ("edge_present","edge_retained","is_bridge","crosses_partition","sole_crossing_edge",
                                "crossing_count","edge_connectivity","alternative_exists","shortest_alternative_hops","bounded_path_count"):
                        row[key]=value.get(key)
                    row["review_status"]="pending";rows.append(row)
    with (out/"comparison.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    save(out/"summary.json",{"run_id":run_id,"case_count":len(packets),"comparison_rows":len(rows),"review_status":"pending",
        "cases":[{"case_id":p["case_id"],"match_id":p["match_id"],"pass_count":len(p["comparisons"])} for p in packets]})
    save(out/"manifest.json",{"run_id":run_id,"status":"completed","private_reviews_published":False,
                             "files":{p.name:digest(p) for p in sorted(out.iterdir()) if p.is_file()}})
    return out


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--run-id",default="20261021-pass-network-v1")
    print(build(parser.parse_args().run_id))
