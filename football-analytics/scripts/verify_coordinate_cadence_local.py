"""Append local excerpt diagnostics without publishing any provider positions."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'analytics'))
from football_analytics import pff_network as pn
from football_analytics.pff_audit import sha256
from audit_pff_local_data import table, save_json


def main() -> None:
    """Check unchanged inputs, native coordinates and paired display configurations."""
    out=ROOT/'outputs/pff_local_audit/20261022-coordinate-cadence-v1/replay-validation'
    out.mkdir(parents=True,exist_ok=False)
    rows=[];details=[];hashes={}
    for key in pn.CASE_IDS:
        path=ROOT/'outputs/pff_local_audit'/pn.SOURCE_RUN/'clips'/f'{key}.json'
        hashes[key]=sha256(path);c=json.loads(path.read_text())
        for layer in ('raw','smooth'):
            for radius in (15,20):
                config=pn.NetworkConfig(layer=layer,radius_m=radius)
                r=pn.build_replay(c,config)
                for original,new in zip(c['frames'],r['frames']):
                    assert original['time']==new['time'] and original['frame']==new['native_frame']
                    for p in new['players']:assert [p['x'],p['y']]==original['players'][p['id']][layer]
                roles=c['assessment']['roles'];old=[];fixed_new=[]
                for i,f in enumerate(r['frames']):
                    if i and any(pn.trail_break(c['frames'][i-1],c['frames'][i],roles[k],config)=='coordinate_jump' for k in ('carrier','offball','defender')):old.append(i)
                    if any(f['coordinate_diagnostics'][roles[k]]['excluded_for_quality'] for k in ('carrier','offball','defender')):fixed_new.append(i)
                    details.append(dict(case_id=key,layer=layer,radius=radius,index=i,time=f['time'],status=f['status'],
                        quality_excluded_ids=f['quality_excluded_ids'],edge_changes=f['edge_changes'],change_categories=f['change_categories']))
                rows.append(dict(case_id=key,layer=layer,radius=radius,frames=len(r['frames']),
                    statuses=dict(Counter(f['status'] for f in r['frames'])),legacy_fixed_role_warning_indices=old,
                    corrected_fixed_role_hold_indices=fixed_new,any_entity_warning_frames=sum(bool(f['warnings']) for f in r['frames']),
                    quality_hold_frames=sum(bool(f['quality_excluded_ids']) for f in r['frames'])))
        assert hashes[key]==sha256(path)
    table(out/'variant_summary.csv',rows);save_json(out/'edge_changes.json',details)
    save_json(out/'acceptance.json',dict(source_clip_sha256=hashes,native_coordinates_unchanged=True,
        variants=len(rows),review_status='pending_no_writes',training=False,public=False,
        code_sha256={p:sha256(ROOT/p) for p in ['analytics/football_analytics/coordinate_cadence.py','analytics/football_analytics/pff_network.py', 'scripts/verify_coordinate_cadence_local.py']}))
    print(json.dumps(rows,ensure_ascii=False))


if __name__=='__main__':main()
