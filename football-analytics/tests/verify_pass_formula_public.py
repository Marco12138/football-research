"""Read-only release checks for archived pass explanations; no human submissions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import requests

from football_analytics import pass_network

ROOT = Path(__file__).resolve().parents[1]
FROZEN_IMPLEMENTATION = "2136293edcb54ed6373df830e2b2144e7b86fcb8f5b2ddbff0c28d6f8503b459"


def verify(base: str, output: Path, baseline: str | None = None) -> dict:
    """Check runtime parity and explicitly separate historical implementation provenance."""
    session = requests.Session()
    run = "20260928-wide-pressure-v1a"
    records = []
    for case_id in pass_network.CASE_IDS:
        route = f"/api/football/research/pressing-lab/{run}/cases/{case_id}"
        origin = session.get(base + route + "/origin", timeout=120)
        origin.raise_for_status()
        lock = session.post(base + route + "/lock", json={"packet_sha256": origin.json()["packet_sha256"]}, timeout=120)
        lock.raise_for_status()
        assert lock.json()["storage"] == "immutable_published_batch_not_visitor_submission"
        query = "?judgment_id=" + lock.json()["judgment_id"]
        endpoint = f"/api/football/research/passing-network/{run}/cases/{case_id}"
        response = session.get(base + endpoint + "/pass-network" + query, timeout=120)
        response.raise_for_status()
        value = response.json()
        case = json.loads((ROOT / "outputs/wide_pressure" / run / "cases" / f"{case_id}.json").read_text())
        assert value == json.loads(json.dumps(pass_network.compare_case(case))), case_id
        frozen = json.loads((ROOT / "outputs/structure_diagnostics/20261021-pass-network-v1" / f"{case_id}.json").read_text())
        assert frozen["implementation_sha256"] == FROZEN_IMPLEMENTATION
        # The earlier bridge-scope release changed the implementation fingerprint only.
        assert {k: v for k, v in value.items() if k != "implementation_sha256"} == {
            k: v for k, v in frozen.items() if k != "implementation_sha256"
        }, case_id
        if baseline:
            old = session.get(baseline + endpoint + "/pass-network" + query, timeout=120)
            old.raise_for_status()
            assert old.json() == value, "Published runtime changed"
        assert session.get(base + endpoint + "/pass-network" + query,
                           headers={"If-None-Match": response.headers["etag"]}, timeout=120).status_code == 304
        assert session.get(base + endpoint + "/pass-network?judgment_id=" + "f" * 64, timeout=120).status_code == 409
        assert session.get(base + endpoint + "/reviews" + query + "&reviewer_id=verification_no_write", timeout=120).status_code == 403
        replay = session.get(base + route + "/outcome" + query, timeout=120)
        replay.raise_for_status()
        assert [f["timestamp"] for f in replay.json()["replay"]["frames"]] == [f["timestamp"] for f in case["frames"]]
        records.append({"case_id": case_id, "rule_rows": sum(len(n["variants"]) for c in value["comparisons"] for n in c["networks"]),
                        "source_sha256": value["source_sha256"], "frozen_implementation_sha256": FROZEN_IMPLEMENTATION,
                        "runtime_implementation_sha256": value["implementation_sha256"]})
    for lang in ("zh-CN", "en"):
        page = session.get(base + "/research/pressing-lab?lang=" + lang, timeout=120)
        page.raise_for_status()
        assert 'id="pf-panel"' in page.text and 'pass-formula-reading.js' in page.text
    asset = session.get(base + "/static/js/pass-formula-reading.js", timeout=120)
    assert asset.status_code == 200 and asset.content == (ROOT / "frontend/static/js/pass-formula-reading.js").read_bytes()
    private_paths = {}
    for path in ("/research/pff-local", "/var/reviews.sqlite3", "/.env", "/decision-practice-private.json", "/outputs/pressing_lab/reviews.json"):
        private_paths[path] = session.get(base + path, timeout=120).status_code
        assert private_paths[path] == 404
    result = {"base": base, "cases": records, "rule_rows": sum(r["rule_rows"] for r in records),
              "runtime_parity": True, "frozen_values_except_implementation_fingerprint": True,
              "baseline_runtime_parity": bool(baseline), "etag_304": True, "unknown_receipt_409": True,
              "private_review_reads_403": True, "human_opinion_posts": 0, "private_paths": private_paths}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline")
    args = parser.parse_args()
    print(json.dumps(verify(args.base.rstrip("/"), args.output, args.baseline)))
