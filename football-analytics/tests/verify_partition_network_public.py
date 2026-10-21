"""Verify public fixed-partition geometry and privacy without submitting human opinions."""
from __future__ import annotations
import argparse
from http.cookiejar import MozillaCookieJar
import json
import os
from pathlib import Path
import requests
from football_analytics import partition_network as network


def verify(base: str, output: Path) -> dict:
    """Check every native frame plus all declared grouping and edge-length configurations."""
    session = requests.Session()
    if os.environ.get("FIA_VERIFY_COOKIE_FILE"):
        jar = MozillaCookieJar(os.environ["FIA_VERIFY_COOKIE_FILE"])
        jar.load(ignore_discard=True, ignore_expires=True)
        session.cookies.update(jar)
    api = "/api/football/research/pressing-lab"

    def get(path: str) -> requests.Response:
        """Require successful public responses, never suppressing source or receipt failures."""
        response = session.get(base+path, timeout=90)
        response.raise_for_status()
        return response

    catalog = get(api).json()
    assert catalog["publication"]["read_only"]
    root = Path(__file__).resolve().parents[1]
    results = []
    for item in catalog["cases"]:
        case_id, run = item["case_id"], catalog["run_id"]
        route = f"{api}/{run}/cases/{case_id}"
        packet = get(route+"/origin").json()
        response = session.post(base+route+"/lock", json={"packet_sha256":packet["packet_sha256"]}, timeout=90)
        response.raise_for_status()
        receipt = response.json()
        assert receipt["storage"] == "immutable_published_batch_not_visitor_submission"
        query = "?judgment_id="+receipt["judgment_id"]
        observed = get(route+"/outcome"+query).json()["replay"]["frames"]
        case = json.loads((root/"outputs/wide_pressure"/run/"cases"/f"{case_id}.json").read_text())
        rows, start, revision = [], 0, None
        while start is not None:
            endpoint = route+"/partition-network"+query+f"&start={start}&limit=25"
            response = get(endpoint)
            chunk = response.json()
            expected = network.partition_chunk(case, start, 25)
            assert chunk["start"] == len(rows) and chunk["total_frames"] == len(observed)
            assert chunk["frames"] == json.loads(json.dumps(expected["frames"])), (case_id, start)
            assert revision in (None, chunk["data_revision"])
            revision = chunk["data_revision"]
            if start == 0:
                cached = session.get(base+endpoint, headers={"If-None-Match":response.headers["etag"]}, timeout=90)
                assert cached.status_code == 304
            rows.extend(chunk["frames"])
            start = chunk["next_start"]
        assert [r["timestamp"] for r in rows] == [f["timestamp"] for f in observed]
        assert all(not r["is_interpolated"] for r in rows)
        origin_index = next(i for i,r in enumerate(rows) if r["timestamp"] == item["timestamp"])
        configurations = []
        for grouping, radii in (("local", (15,20)), ("goal", (30,40,50))):
            for radius in radii:
                for length in (15,20):
                    config = network.PartitionConfig(grouping=grouping, group_radius_m=float(radius), edge_length_m=float(length))
                    suffix = f"&start={origin_index}&limit=1&grouping={grouping}&group_radius_m={radius}&edge_length_m={length}"
                    frame = get(route+"/partition-network"+query+suffix).json()["frames"][0]
                    assert frame == json.loads(json.dumps(network.partition_frame(case, origin_index, config))), (case_id, grouping, radius, length)
                    graph = frame.get("graph")
                    configurations.append({"grouping":grouping, "radius_m":radius, "length_m":length,
                        "cuts": {k:v["cut_size"] for k,v in graph["variants"].items()} if graph else None})
        assert session.get(base+route+"/reviews"+query+"&reviewer_id=verification_no_write", timeout=90).status_code == 403
        assert session.get(base+route+"/partition-network?judgment_id="+"f"*64, timeout=90).status_code == 409
        results.append({"case_id":case_id, "frames":len(rows), "data_revision":revision, "configurations":configurations})
    denied = {}
    for path in ("/var/analysis.sqlite3", "/.env", "/outputs/pressing_lab/reviews.json", "/decision-practice-private.json"):
        denied[path] = session.get(base+path, timeout=90).status_code
        assert denied[path] == 404
    result = {"base":base, "cases_verified":len(results), "frames_verified":sum(r["frames"] for r in results),
        "configurations_verified":sum(len(r["configurations"]) for r in results),
        "all_frames_match_source_calculation":True, "private_opinion_requests":0,
        "private_paths":denied, "cases":results}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2)+"\n")
    return {k:v for k,v in result.items() if k != "cases"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.base.rstrip('/'), args.output)))
