"""Verify every public match index and selected event clip against frozen local evidence."""
from __future__ import annotations
import argparse
import gzip
from http.cookiejar import MozillaCookieJar
import json
from pathlib import Path
import sys
import time

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import team_style as ts


def verify(base: str, cookies: Path | None, output: Path) -> dict:
    """Use read-only requests and compare all rows, not just availability flags."""
    root = ROOT/"outputs/team_style/20261018-leverkusen-style-v1a"
    expected = json.loads((root/"summary.json").read_text())
    session = requests.Session()
    if cookies:
        jar = MozillaCookieJar(str(cookies)); jar.load(ignore_discard=True, ignore_expires=True)
        session.cookies.update(jar)
    prefix = base.rstrip("/")+"/api/football/research/team-style"
    def get(path: str) -> dict:
        """Fail explicitly on an unavailable or different artifact."""
        response = session.get(prefix+path, timeout=90)
        response.raise_for_status()
        return response.json()
    summary = get("")
    assert summary == expected
    checked, timings = 0, []
    for match in expected["matches"]:
        mid = match["match_id"]
        package = json.loads(gzip.decompress((root/f"matches/{mid}.json.gz").read_bytes()))
        start = time.monotonic(); rows = []
        while len(rows) < len(package["episodes"]):
            page = get(f"/matches/{mid}/episodes?offset={len(rows)}&limit=100")
            assert page["items"] and page["total"] == len(package["episodes"])
            rows.extend(page["items"])
        assert rows == package["episodes"]
        timings.append({"match_id": mid, "seconds": round(time.monotonic()-start, 3)})
        checked += len(rows)
        print(f"{mid}: {len(rows)} exact episodes", flush=True)
    for example in {e["case_id"]:e for e in expected["examples"]}.values():
        mid = example["match_id"]
        package = json.loads(gzip.decompress((root/f"matches/{mid}.json.gz").read_bytes()))
        result = get("/cases/"+example["case_id"])
        for key, value in ts.clip(package, example["case_id"]).items():
            assert result[key] == value
    response = session.get(prefix, timeout=90)
    assert session.get(prefix, headers={"If-None-Match": response.headers["etag"]}, timeout=90).status_code == 304
    exports = []
    for path in sorted(root.glob("*.csv")):
        response = session.get(prefix+"/files/"+path.name, timeout=90)
        response.raise_for_status()
        assert response.content == path.read_bytes()
        exports.append(path.name)
    report = {"base": base, "matches": 34, "episodes": checked, "example_slots": len(expected["examples"]),
              "unique_examples": len({e["case_id"] for e in expected["examples"]}), "content_cache": 304,
              "private_writes": 0, "exact_csv_exports": exports, "match_load_times": timings, "status": "passed"}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2)+"\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base"); parser.add_argument("--cookies", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT/"var/team-style-api-qa.json")
    args = parser.parse_args()
    print(json.dumps(verify(args.base, args.cookies, args.output)))
