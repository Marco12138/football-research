"""Verify every published case and artifact without posting private feedback."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import requests


def verify(base: str, output: Path) -> dict:
    """Reuse only immutable public machine receipts; never write opinions."""
    session=requests.Session()
    def get(path: str):
        """Fail on HTTP errors, rather than treating an unavailable case as exclusion."""
        r=session.get(base+path,timeout=60); r.raise_for_status(); return r
    api="/api/football/research/passing-network"
    summary=get(api+"/artifacts/summary.json").json()
    manifest=get(api+"/artifacts/manifest.json").json()
    for name,digest in manifest["files"].items():
        raw=get(api+"/artifacts/"+name).content
        assert hashlib.sha256(raw).hexdigest()==digest,name
    matches=[]
    for c in summary["cases"]:
        origin=f"/api/football/research/pressing-lab/{summary['source_run']}/cases/{c['case_id']}"
        packet=get(origin+"/origin").json()
        r=session.post(base+origin+"/lock",json={"packet_sha256":packet["packet_sha256"]},timeout=60);r.raise_for_status()
        receipt=r.json();assert receipt["storage"]=="immutable_published_batch_not_visitor_submission"
        query="?judgment_id="+receipt["judgment_id"]
        get(origin+"/outcome"+query)
        comparison=get(api+f"/{summary['source_run']}/cases/{c['case_id']}/comparison"+query).json()
        assert comparison["comparison_sha256"]==c["comparison_sha256"]
        assert comparison["comparisons"]==c["comparisons"]
        response=session.get(base+api+f"/{summary['source_run']}/cases/{c['case_id']}/reviews"+query+"&reviewer_id=verification_no_write",timeout=60)
        assert response.status_code==403
        matches.append(c["case_id"])
    result={"base":base,"cases_verified":len(matches),"artifact_hashes_verified":len(manifest["files"]),
            "private_opinion_requests":0,"public_review_reads_rejected":len(matches),"matches_frozen_batch":True}
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2)+"\n");return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("base");p.add_argument("output",type=Path)
    args=p.parse_args();print(json.dumps(verify(args.base.rstrip('/'),args.output)))
