"""Append-only full-file cadence audit; source coordinates never leave local outputs."""
from __future__ import annotations

import argparse
from array import array
import bz2
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
from football_analytics.coordinate_cadence import CoordinateCadence, CadenceConfig, configuration
from football_analytics.pff_audit import MATCH_IDS, sha256, summary, xy
from audit_pff_local_data import save_json, table


def scan(path: Path) -> dict:
    """Stream all native rows, retaining anomalous time/status counts without merging."""
    try:
        import orjson
        loads = orjson.loads
    except ImportError:
        loads = json.loads
    counts = Counter(); stats = defaultdict(Counter); samples = defaultdict(lambda: defaultdict(lambda: array('d')))
    states = {}; previous = None
    with bz2.open(path, "rb") as stream:
        for line in stream:
            counts["input_rows"] += 1
            try:
                r = loads(line)
                t = float(r["videoTimeMs"])/1000; frame=r.get("frameNum"); period=r.get("period")
            except (ValueError, KeyError, TypeError):
                counts["invalid_rows"] += 1; states.clear(); previous=None
                continue
            if previous and period == previous[1]:
                dt=t-previous[0]
                if dt > 0: samples["clock"]["dt"].append(dt)
                else: counts["duplicate_time" if dt == 0 else "backward_time"] += 1
            previous=(t,period)
            for layer, suffix in (("raw", ""), ("smooth", "Smoothed")):
                for side in ("home", "away", "ball"):
                    rows = r.get("balls"+suffix) if side == "ball" else r.get(side+"Players"+suffix)
                    if isinstance(rows, dict): rows=[rows]
                    rows=rows or []
                    ids=Counter(str(p.get("jerseyNum")) if side != "ball" else "ball" for p in rows)
                    for p in rows:
                        pid=str(p.get("jerseyNum")) if side != "ball" else "ball"
                        group=f"{layer}:{'ball' if side=='ball' else 'player'}:{p.get('visibility', 'UNKNOWN')}"
                        key=(layer,side,pid)
                        if pid == "None" or ids[pid] != 1:
                            counts["ambiguous_identity_rows"]+=1; states.pop(key,None);continue
                        d=states.setdefault(key,CoordinateCadence(CadenceConfig(jump_mps=40 if side=='ball' else 12)))
                        v=d.push(time=t,frame=frame,period=period,identity=pid,xy=xy(p),visibility=p.get("visibility","UNKNOWN"))
                        stats[group]["records"]+=1;stats[group][v["status"]]+=1
                        stats[group]["cadence_supported_updates"]+=v["cadence_supported"]
                        stats[group]["legacy_increment_warnings"]+=v["record_rate_mps"] is not None and v["record_rate_mps"]>d.config.jump_mps
                        stats[group]["suspected_jump"]+=0  # Already counted by status.
                        if v["update_dt_seconds"] is not None:
                            samples[group]["update_dt"].append(v["update_dt_seconds"])
                            stats[group]["update_step_rounded_ms_"+str(round(v["update_dt_seconds"]*1000))]+=1
    return {"counts":dict(counts), "groups":{k:dict(v) for k,v in stats.items()},
            "intervals":{k:{n:summary(a) for n,a in values.items()} for k,values in samples.items()}}


def main() -> None:
    """Freeze manifest before scan, hash sources before and after, retain all matches."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--tracking-dir', type=Path, default=Path('/Volumes/SANDISK ELE/Tracking Data'))
    args=parser.parse_args()
    if Path(args.run_id).name != args.run_id: raise ValueError('Invalid run ID')
    out=ROOT/'outputs/pff_local_audit'/args.run_id;out.mkdir(parents=True,exist_ok=False)
    protocol=ROOT/'docs/preregistration/2026-10-22-coordinate-cadence-v1.md'
    manifest={"run_id":args.run_id,"started":datetime.now(timezone.utc).isoformat(),"status":"running",
              "protocol_sha256":sha256(protocol),"configuration":configuration(),"sources":[],
              "code_sha256":{str(p.relative_to(ROOT)):sha256(p) for p in
                  (Path(__file__),ROOT/'analytics/football_analytics/coordinate_cadence.py')},
              "training":False,"public_data":False}
    snapshot=out/'source_snapshot';snapshot.mkdir()
    for name, expected in manifest['code_sha256'].items():
        source=ROOT/name
        if sha256(source)!=expected:raise RuntimeError('Code changed before snapshot')
        (snapshot/source.name).write_bytes(source.read_bytes())
    save_json(out/'manifest.json',manifest); (out/'protocol.md').write_bytes(protocol.read_bytes())
    rows=[]
    for match in MATCH_IDS:
        path=args.tracking_dir/f'{match}.jsonl.bz2'
        print(f'scanning {match}',flush=True)
        before=sha256(path);result=scan(path);after=sha256(path)
        manifest['sources'].append(dict(match_id=match,sha256_before=before,sha256_after=after,unchanged=before==after))
        save_json(out/f'{match}.json',result)
        for group,values in result['groups'].items():
            rows.append(dict(match_id=match,group=group,**{k:v for k,v in values.items() if not k.startswith('update_step_')},
                update_dt=result['intervals'].get(group,{}).get('update_dt'),record_dt=result['intervals'].get('clock',{}).get('dt')))
        table(out/'cadence_summary.csv',rows);save_json(out/'manifest.json',manifest)
        print(f'completed {match}: {result["counts"]}',flush=True)
        if before != after: raise RuntimeError('Source changed; quarantine run')
    manifest.update(status='completed',finished=datetime.now(timezone.utc).isoformat())
    save_json(out/'manifest.json',manifest)


if __name__=='__main__': main()
