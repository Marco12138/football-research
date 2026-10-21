"""Verify every public network frame against source geometry without submitting opinions."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import requests
from football_analytics import reception_network


def verify(base: str, output: Path) -> dict:
    """Use immutable published receipts; verify caching, failures and private-route denial."""
    session = requests.Session()
    api = "/api/football/research/pressing-lab"
    def get(path: str):
        """Fail closed on unavailable published data."""
        r = session.get(base+path, timeout=90); r.raise_for_status(); return r
    catalog = get(api).json()
    assert catalog["publication"]["read_only"]
    results = []
    root = Path(__file__).resolve().parents[1]
    for c in catalog["cases"]:
        case_id = c["case_id"]; run = catalog["run_id"]
        route = f"{api}/{run}/cases/{case_id}"
        packet = get(route+"/origin").json()
        r = session.post(base+route+"/lock", json={"packet_sha256": packet["packet_sha256"]}, timeout=90)
        r.raise_for_status(); receipt = r.json()
        assert receipt["storage"] == "immutable_published_batch_not_visitor_submission"
        query = "?judgment_id="+receipt["judgment_id"]
        observed = get(route+"/outcome"+query).json()["replay"]["frames"]
        case = json.loads((root/"outputs/wide_pressure"/run/"cases"/f"{case_id}.json").read_text())
        rows = []; start = 0; revision = None
        while start is not None:
            endpoint = route+"/reception-network"+query+f"&start={start}&limit=25"
            response = get(endpoint); chunk = response.json()
            assert chunk["start"] == len(rows) and chunk["total_frames"] == len(observed)
            expected = reception_network.reception_chunk(case, start, 25)
            assert chunk["frames"] == json.loads(json.dumps(expected["frames"])), (case_id, start)
            assert revision in (None, chunk["data_revision"])
            revision = chunk["data_revision"]
            if start == 0:
                assert session.get(base+endpoint, headers={"If-None-Match":response.headers["etag"]}, timeout=90).status_code == 304
            rows.extend(chunk["frames"]); start = chunk["next_start"]
        assert [r["timestamp"] for r in rows] == [f["timestamp"] for f in observed]
        assert all(not r["is_interpolated"] for r in rows)
        assert session.get(base+route+"/reviews"+query+"&reviewer_id=verification_no_write", timeout=90).status_code == 403
        assert session.get(base+route+"/reception-network?judgment_id="+"f"*64, timeout=90).status_code == 409
        origin = next(r for r in rows if r["timestamp"] == c["timestamp"])
        results.append({"case_id":case_id, "frame_count":len(rows), "data_revision":revision,
                        "origin":{k:{f:v[f] for f in ("direct_ids", "second_ids", "bridge_count")} for k,v in origin["networks"].items()}})
    denied = {}
    for path in ("/var/analysis.sqlite3", "/.env", "/outputs/pressing_lab/reviews.json", "/decision-practice-private.json"):
        denied[path] = session.get(base+path, timeout=90).status_code
        assert denied[path] == 404
    result = {"base":base, "cases_verified":len(results), "frames_verified":sum(r["frame_count"] for r in results),
              "all_frames_match_source_calculation":True, "private_opinion_requests":0,
              "public_review_reads_rejected":len(results), "private_paths":denied, "cases":results}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2)+"\n")
    return {k:v for k,v in result.items() if k != "cases"}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("base"); p.add_argument("output",type=Path)
    args=p.parse_args(); print(json.dumps(verify(args.base.rstrip('/'), args.output)))
