"""Read-only verification of a specific staged/public graph diagnostic build."""
import csv
import hashlib
import http.cookiejar
import json
import os
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import requests

base = os.environ["TEST_BASE_URL"].rstrip("/")
session = requests.Session()
if os.environ.get("AUTH_COOKIE_FILE"):
    jar = http.cookiejar.MozillaCookieJar(os.environ["AUTH_COOKIE_FILE"])
    jar.load(ignore_discard=True, ignore_expires=False)
    assert all(c.domain == urlparse(base).hostname for c in jar)
    session.cookies.update(jar)


def get(path):
    """Retrieve exact-origin content, without following an authentication redirect."""
    response = session.get(base + path, timeout=90, allow_redirects=False)
    response.raise_for_status()
    assert response.status_code == 200, (path, response.status_code)
    return response


root = Path.cwd()/"outputs/structure_diagnostics/20261021-passing-structure-v1"
expected = {(r["case_id"], int(r["frame_index"])): r for r in csv.DictReader((root/"frame_metrics.csv").open())}
prefix = "/api/football/research/pressing-lab"
catalog = get(prefix).json()
assert catalog["publication"]["read_only"] is True
assert len(catalog["cases"]) == 24
statuses, count, chunks = Counter(), 0, 0
for case in catalog["cases"]:
    path = f"{prefix}/{catalog['run_id']}/cases/{case['case_id']}"
    origin = get(path+"/structure-origin").json()["frame"]
    assert origin["timestamp"] <= case["timestamp"]
    packet = get(path+"/origin").json()
    lock_response = session.post(base+path+"/lock", json={"packet_sha256": packet["packet_sha256"]}, timeout=90)
    lock_response.raise_for_status()
    lock = lock_response.json()
    assert lock["storage"] == "immutable_published_batch_not_visitor_submission"
    get(path+"/outcome?judgment_id="+lock["judgment_id"])
    start = 0
    while start is not None:
        url = path+f"/structure?judgment_id={lock['judgment_id']}&start={start}&limit=25"
        response = get(url)
        chunk = response.json()
        assert chunk["start"] == start and chunk["total_frames"] == 126
        if chunks == 0:
            cached = session.get(base+url, headers={"If-None-Match": response.headers["etag"]}, timeout=90)
            assert cached.status_code == 304
        for row in chunk["frames"]:
            reference = expected[(case["case_id"], row["frame_index"])]
            assert row["input_sha256"] == reference["input_sha256"]
            assert row["timestamp"] == float(reference["timestamp"])
            assert row["is_interpolated"] is False
            statuses[row["local_reason"] or row["local_status"]] += 1
            count += 1
        start = chunk["next_start"]
        chunks += 1
assert count == len(expected) == 3024
manifest = json.loads((root/"manifest.json").read_text())
downloads = []
for name in ["frame_metrics.csv", "case_summary.csv", "report.md", "report.en.md", "summary.json"]:
    response = get(prefix+"/structure-audit/"+name)
    if not name.endswith(".json"):
        assert hashlib.sha256(response.content).hexdigest() == manifest["files"][name]
    downloads.append(name)
version = get("/api/football/version").json()
assert version["git_commit"] == "5346f75644c99799082cfa5d4618140dee21c36d"[:12], version
result = {"base": base, "cases": 24, "frames": count, "chunks": chunks,
          "row_hashes_match": True, "local_status_counts": dict(statuses), "etag_304": True,
          "downloads_verified": downloads, "version": version, "private_reviews_written": 0}
Path(os.environ["QA_RESULT"]).write_text(json.dumps(result, indent=2)+"\n")
print(json.dumps(result))
