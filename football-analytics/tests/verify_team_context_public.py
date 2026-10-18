"""Compare an actual deployment with all frozen context fields and evidence slices."""
from __future__ import annotations
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time
import requests

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261018-leverkusen-context-v2"


def verify(base: str, cookie_jar: str | None = None) -> dict:
    """Exercise read-only API bytes, content caches, and all selected feature cases."""
    session = requests.Session()
    if cookie_jar:
        from http.cookiejar import MozillaCookieJar
        cookies = MozillaCookieJar(cookie_jar); cookies.load(ignore_discard=True, ignore_expires=True)
        session.cookies.update(cookies)
    api = base.rstrip("/")+"/api/football/research/team-style/context"
    def get(path: str) -> requests.Response:
        """Allow one explicit retry for cold official-source retrieval failures."""
        result = session.get(api+path, timeout=90)
        if result.status_code == 503:
            time.sleep(2); result = session.get(api+path, timeout=90)
        result.raise_for_status()
        return result
    root = ROOT/"outputs/team_style"/RUN
    summary = json.loads((root/"summary.json").read_text())
    response = get(""); assert response.json() == summary
    assert session.get(api, headers={"If-None-Match": response.headers["etag"]}, timeout=30).status_code == 304
    packages = {}
    for case in summary["examples"]:
        mid = case["match"]["match_id"]
        if mid not in packages:
            packages[mid] = json.loads(gzip.decompress((ROOT/f"outputs/team_style/20261018-leverkusen-style-v1a/matches/{mid}.json.gz").read_bytes()))
        observed = get("/cases/"+case["case_id"]).json()
        expected = [e for e in packages[mid]["events"] if e["period"] == case["period"] and case["index"] <= e["index"] <= case["end_index"]]
        assert observed["case"] == case and observed["events"] == expected
        assert observed["is_interpolated"] is False
    exports = []
    for path in sorted(root.glob("*.csv")):
        raw = get("/files/"+path.name).content
        assert raw == path.read_bytes()
        exports.append({"file": path.name, "sha256": hashlib.sha256(raw).hexdigest()})
    return {"base": base, "run_id": RUN, "summary_exact": True, "examples_exact": len(summary["examples"]),
            "league_rows": len(summary["league"]), "context_rows": len(summary["context"]), "etag_304": True,
            "exports_exact": exports, "writes": 0}


if __name__ == "__main__":
    print(json.dumps(verify(sys.argv[1], sys.argv[2] if len(sys.argv)>2 else None), ensure_ascii=False, indent=2))
