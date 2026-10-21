"""Verify the published three-case comparisons without submitting human opinions."""
from __future__ import annotations

import argparse
from http.cookiejar import MozillaCookieJar
import json
import os
from pathlib import Path

import requests

from football_analytics import pass_network


def verify(base: str, output: Path) -> dict:
    """Compare every frozen row, cache/reveal guards, public privacy and old replay frames."""
    session = requests.Session()
    if os.environ.get("FIA_VERIFY_COOKIE_FILE"):
        jar = MozillaCookieJar(os.environ["FIA_VERIFY_COOKIE_FILE"])
        jar.load(ignore_discard=True, ignore_expires=True)
        session.cookies.update(jar)
    root = Path(__file__).resolve().parents[1]
    run = "20260928-wide-pressure-v1a"
    results = []
    for case_id in pass_network.CASE_IDS:
        route = f"/api/football/research/pressing-lab/{run}/cases/{case_id}"
        response = session.get(base + route + "/origin", timeout=90)
        response.raise_for_status()
        response = session.post(base + route + "/lock", json={"packet_sha256": response.json()["packet_sha256"]}, timeout=90)
        response.raise_for_status()
        receipt = response.json()
        assert receipt["storage"] == "immutable_published_batch_not_visitor_submission"
        query = "?judgment_id=" + receipt["judgment_id"]
        endpoint = f"/api/football/research/passing-network/{run}/cases/{case_id}"
        response = session.get(base + endpoint + "/pass-network" + query, timeout=90)
        response.raise_for_status()
        value = response.json()
        case = json.loads((root / "outputs/wide_pressure" / run / "cases" / f"{case_id}.json").read_text())
        expected = json.loads(json.dumps(pass_network.compare_case(case)))
        assert value == expected, case_id
        frozen = json.loads((root / "outputs/structure_diagnostics/20261021-pass-network-v1" / f"{case_id}.json").read_text())
        assert value == frozen, case_id
        cached = session.get(base + endpoint + "/pass-network" + query, headers={"If-None-Match": response.headers["etag"]}, timeout=90)
        assert cached.status_code == 304
        assert session.get(base + endpoint + "/pass-network?judgment_id=" + "f" * 64, timeout=90).status_code == 409
        assert session.get(base + endpoint + "/reviews" + query + "&reviewer_id=verification_no_write", timeout=90).status_code == 403
        replay = session.get(base + route + "/outcome" + query, timeout=90)
        replay.raise_for_status()
        frames = replay.json()["replay"]["frames"]
        assert [f["timestamp"] for f in frames] == [f["timestamp"] for f in case["frames"]]
        rows = sum(len(n["variants"]) for c in value["comparisons"] for n in c["networks"])
        results.append({"case_id": case_id, "rule_rows": rows, "frames": len(frames),
                        "source_sha256": value["source_sha256"], "review_status": value["review_status"]})
    for asset in ("/static/js/pass-network.js?v=20261021-pass3", "/static/css/pass-network.css?v=20261021-v2"):
        response = session.get(base + asset, timeout=90)
        assert response.status_code == 200 and len(response.content) > 100
    private_paths = {}
    for path in ("/var/reviews.sqlite3", "/.env", "/decision-practice-private.json", "/outputs/pressing_lab/reviews.json"):
        private_paths[path] = session.get(base + path, timeout=90).status_code
        assert private_paths[path] == 404
    result = {"base": base, "cases_verified": len(results), "rule_rows_verified": sum(r["rule_rows"] for r in results),
              "all_rows_match_frozen_batch": True, "etag_304": True, "private_opinion_posts": 0,
              "private_review_reads_denied": True, "private_paths": private_paths, "cases": results}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.base.rstrip("/"), args.output)))
