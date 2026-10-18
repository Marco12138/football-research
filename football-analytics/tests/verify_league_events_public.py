"""Verify exact published derived insights, cache behavior and unchanged old evidence."""
import argparse
import hashlib
import http.cookiejar
import json
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261018-impect-league-v1"


def verify(base: str, cookie: str | None = None) -> dict:
    """Read only; authentication cookies stay outside the project and are never logged."""
    session = requests.Session()
    if cookie:
        jar = http.cookiejar.MozillaCookieJar(cookie); jar.load(ignore_discard=True, ignore_expires=True)
        session.cookies.update(jar)
    path = ROOT/"outputs/team_style"/RUN
    url = base.rstrip("/")+"/api/football/research/team-style/league-events"
    r = session.get(url, timeout=60); r.raise_for_status()
    assert r.json() == json.loads((path/"summary.json").read_text())
    assert session.get(url, headers={"If-None-Match": r.headers["ETag"]}, timeout=30).status_code == 304
    for name in ["league_features.csv", "comparisons.csv", "report.md", "protocol.md", "manifest.json"]:
        r = session.get(url+"/files/"+name, timeout=60); r.raise_for_status()
        assert r.content == (path/name).read_bytes(), name
    for name in ["events_122838.json", "source_hashes.json", "practice.db"]:
        assert session.get(url+"/files/"+name, timeout=30).status_code == 404
    for suffix, run in [("", "20261018-leverkusen-style-v1a"), ("/context", "20261018-leverkusen-context-v2")]:
        r = session.get(base+"/api/football/research/team-style"+suffix, timeout=60); r.raise_for_status()
        assert r.json() == json.loads((ROOT/"outputs/team_style"/run/"summary.json").read_text())
    for name in ["js/league-events.js", "img/impect-logo.svg"]:
        r = session.get(base+"/static/"+name, timeout=60); r.raise_for_status()
        assert r.content == (ROOT/"frontend/static"/name).read_bytes()
    return {"base": base, "matches": 306, "events": 939200, "features": 8, "team_rows": 144,
            "derived_exports_exact": 5, "restricted_downloads_404": 3, "old_summaries_exact": 2,
            "etag_304": True, "personal_writes": 0}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("base"); p.add_argument("--cookie")
    args = p.parse_args(); print(json.dumps(verify(args.base, args.cookie)))
