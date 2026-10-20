"""Fetch official catalogs and permissions only, without computing style outcomes."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261020-recent-source-readiness-v1"
REPOS = {"impect": "ImpectAPI/open-data", "impect_sdk": "ImpectAPI/impectPy",
         "statsbomb": "statsbomb/open-data", "spi": "fivethirtyeight/data",
         "openfootball": "openfootball/football.json"}


def collect(destination: Path) -> dict:
    """Save a new immutable HTTP audit; errors are not evidence of nonexistence."""
    destination.mkdir(parents=True, exist_ok=False)
    receipts: dict = {}
    session = requests.Session()
    session.headers["User-Agent"] = "FootballAnalytics-SourceReadiness/1.0"

    def get(name: str, url: str, limit: int = 25_000_000) -> bytes | None:
        """Bound network access and retain status, redirect, hash and parse evidence."""
        entry = {"url": url, "checked_at": datetime.now(timezone.utc).isoformat()}
        receipts[name] = entry
        try:
            with session.get(url, timeout=(8, 25), stream=True) as response:
                entry.update(http_status=response.status_code, final_url=response.url,
                             content_type=response.headers.get("Content-Type", ""))
                body = bytearray()
                for chunk in response.iter_content(65536):
                    body.extend(chunk)
                    if len(body) > limit:
                        raise ValueError("Response exceeds metadata audit limit")
                raw = bytes(body)
                entry.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
                path = destination/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                response.raise_for_status()
                entry["status"] = "fetched"
                return raw
        except (requests.RequestException, ValueError) as exc:
            entry.update(status="failed", error=type(exc).__name__)
            return None
        finally:
            print(name, entry.get("http_status"), entry.get("status"), flush=True)

    def parsed(name: str, raw: bytes | None) -> object:
        """Do not confuse an HTML success page with a valid JSON catalog."""
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            receipts[name]["parse_error"] = "invalid_json"
            return None

    commits = {}
    for key, repo in REPOS.items():
        name = key+"_head.json"
        head = parsed(name, get(name, f"https://api.github.com/repos/{repo}/commits/HEAD"))
        if not isinstance(head, dict) or not isinstance(head.get("sha"), str):
            continue
        commits[key] = head["sha"]
        files = {"impect": ["data/iterations.json", "README.md", "LICENSE.pdf", "Documentation.pdf"],
                 "impect_sdk": ["README.md", "LICENSE.md"],
                 "statsbomb": ["data/competitions.json", "README.md", "LICENSE.pdf"],
                 "spi": ["README.md", "LICENSE", "soccer-spi/README.md"],
                 "openfootball": ["LICENSE.md"]}[key]
        for file in files:
            get(key+"/"+file, f"https://raw.githubusercontent.com/{repo}/{head['sha']}/{file}")
    if "statsbomb" in commits:
        path = destination/"statsbomb/data/competitions.json"
        competitions = json.loads(path.read_text()) if path.exists() else []
        for row in competitions:
            if row.get("competition_id") == 9:
                sid = row["season_id"]
                get(f"statsbomb/matches/{sid}.json", f"https://raw.githubusercontent.com/statsbomb/open-data/{commits['statsbomb']}/data/matches/9/{sid}.json")
    if "impect" in commits:
        get("impect/data/matches/743.json", f"https://raw.githubusercontent.com/ImpectAPI/open-data/{commits['impect']}/data/matches/743.json")
    if "openfootball" in commits:
        for season in ("2022-23", "2023-24", "2024-25", "2025-26"):
            get(f"openfootball/{season}.json", f"https://raw.githubusercontent.com/openfootball/football.json/{commits['openfootball']}/{season}/de.1.json")
    for name, url in {
        "dfl/figshare.json": "https://api.figshare.com/v2/articles/28196177",
        "dfl/paper.html": "https://www.nature.com/articles/s41597-025-04505-y",
        "spi/matches.csv": "https://projects.fivethirtyeight.com/soccer-api/club/spi_matches.csv",
        "clubelo/api.html": "https://clubelo.com/API",
        "clubelo/date_https.csv": "https://api.clubelo.com/2024-08-22",
        "clubelo/date_http.csv": "http://api.clubelo.com/2024-08-22",
        "football_data/terms.html": "https://www.football-data.co.uk/data",
    }.items():
        get(name, url)
    result = {"run_id": RUN, "checked_at": datetime.now(timezone.utc).isoformat(),
              "commits": commits, "receipts": receipts, "style_outcomes_computed": False,
              "access_method": "unauthenticated official public endpoints; no access bypass"}
    (destination/"receipts.json").write_text(json.dumps(result, indent=2)+"\n")
    return result


def supplement(destination: Path) -> None:
    """Append the corrected catalog path, retaining the original 404 receipt."""
    target = destination/"supplement.json"
    if target.exists():
        raise FileExistsError(target)
    old = json.loads((destination/"receipts.json").read_text())
    name = "impect/data/matches/matches_743.json"
    url = f"https://raw.githubusercontent.com/ImpectAPI/open-data/{old['commits']['impect']}/data/matches/matches_743.json"
    response = requests.get(url, timeout=(8, 25))
    entry = {"url": url, "http_status": response.status_code, "final_url": response.url,
             "checked_at": datetime.now(timezone.utc).isoformat(),
             "sha256": hashlib.sha256(response.content).hexdigest(), "bytes": len(response.content)}
    response.raise_for_status()
    if not isinstance(response.json(), list):
        raise ValueError("Expected match catalog list")
    entry["status"] = "fetched"
    (destination/name).write_bytes(response.content)
    target.write_text(json.dumps({"reason": "Correct filename from official README and existing loader; retain failed path probe",
                                 "receipts": {name: entry}}, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=ROOT/"data/downloads/source_readiness"/RUN)
    parser.add_argument("--complete-catalog", action="store_true")
    args = parser.parse_args()
    supplement(args.destination) if args.complete_catalog else collect(args.destination)
