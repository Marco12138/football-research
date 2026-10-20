"""Inventory immutable official catalogs and public-domain result coverage."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261019-cross-season-v1"
SB = "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"
IMPECT = "d412b35943340d50867a48deddf64fb7b65c6191"
OPEN = "e6744429ee395bc86f247348c6184bb08d4eb361"


def inventory() -> None:
    """Download catalogs only; never calculate style differences during admission."""
    cache = ROOT / "data/downloads/cross_season" / RUN
    cache.mkdir(parents=True, exist_ok=True)
    receipt_path = cache / "inventory.json"
    if receipt_path.exists():
        raise FileExistsError("Preserve the recorded inventory; use a new audit batch")
    receipts, rows = {}, []
    session = requests.Session()

    def get(name: str, url: str, as_json: bool = True) -> object:
        """Record bounded HTTP failures as failures, not evidence of absence."""
        try:
            response = session.get(url, timeout=(10, 30))
            entry = {"url": url, "final_url": response.url, "http_status": response.status_code,
                     "sha256": hashlib.sha256(response.content).hexdigest(), "bytes": len(response.content)}
            receipts[name] = entry
            response.raise_for_status()
            value = response.json() if as_json else response.text
            target = cache / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(response.content)
            return value
        except (requests.RequestException, ValueError) as exc:
            receipts.setdefault(name, {"url": url}).update(error=type(exc).__name__)
            return None

    iterations = get("impect_iterations.json", f"https://raw.githubusercontent.com/ImpectAPI/open-data/{IMPECT}/data/iterations.json")
    rows.append({"source": "IMPECT", "kind": "league_events", "status": "one_season_only" if isinstance(iterations, list) and len(iterations) == 1 else "needs_review",
                 "catalog": iterations, "commit": IMPECT, "source_url": "https://github.com/ImpectAPI/open-data"})
    get("statsbomb_competitions.json", f"https://raw.githubusercontent.com/statsbomb/open-data/{SB}/data/competitions.json")
    for season, sid in (("2015/16", 27), ("2023/24", 281)):
        matches = get(f"matches_{sid}.json", f"https://raw.githubusercontent.com/statsbomb/open-data/{SB}/data/matches/9/{sid}.json")
        selected = [m for m in matches or [] if "Bayer Leverkusen" in {m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]}]
        rows.append({"source": "StatsBomb", "kind": "team_events_catalog", "season": season,
                     "catalog_matches": len(matches or []), "team_matches": len(selected),
                     "event_files_verified": False, "status": "catalog_complete_pending_events" if len(selected) == 34 else "insufficient",
                     "metadata_versions": sorted({json.dumps(m.get("metadata", {}), sort_keys=True) for m in selected}),
                     "managers": sorted({p["name"] for m in selected for side in ("home_team", "away_team") if m[side][side+"_name"] == "Bayer Leverkusen" for p in m[side].get("managers", [])}),
                     "commit": SB, "source_url": receipts[f"matches_{sid}.json"]["url"]})
    get("openfootball_license.md", f"https://raw.githubusercontent.com/openfootball/football.json/{OPEN}/LICENSE.md", False)
    for season in ("2015-16", "2023-24", "2024-25"):
        payload = get(f"openfootball_{season}.json", f"https://raw.githubusercontent.com/openfootball/football.json/{OPEN}/{season}/de.1.json")
        games = payload.get("matches", []) if isinstance(payload, dict) else []
        counts = Counter(t for m in games for t in (m.get("team1"), m.get("team2")))
        scored = sum(isinstance(m.get("score", {}).get("ft"), list) and len(m["score"]["ft"]) == 2 for m in games)
        rows.append({"source": "OpenFootball", "kind": "results_not_events", "season": season,
                     "matches": len(games), "teams": len(counts), "team_match_counts": sorted(set(counts.values())), "scored": scored,
                     "status": "complete_results" if len(games) == 306 and len(counts) == 18 and scored == 306 and set(counts.values()) == {34} else "incomplete",
                     "license": "CC0-1.0", "commit": OPEN, "source_url": receipts[f"openfootball_{season}.json"]["url"]})
    get("football_data_terms.html", "https://www.football-data.co.uk/data", False)
    get("clubelo_api_probe.csv", "https://api.clubelo.com/2024-08-22", False)
    rows.extend([
        {"source": "football-data", "kind": "market_expectation_candidate", "status": "permission_review_required",
         "reason": "Current provider page restricts automated/product use. No new odds analysis or publication; existing frozen outputs preserved, authorization review required.",
         "source_url": "https://www.football-data.co.uk/data"},
        {"source": "ClubElo", "kind": "external_rating_candidate", "status": "not_admitted",
         "probe": receipts["clubelo_api_probe.csv"], "reason": "No verified accessible historical feed with as-of semantics and reuse rights. Connectivity failure is not proof that data do not exist.",
         "source_url": "https://clubelo.com/"}])
    receipt_path.write_text(json.dumps({"run_id": RUN, "checked_at": datetime.now(timezone.utc).isoformat(),
        "rows": rows, "receipts": receipts, "style_outcomes_computed": False}, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(rows, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    inventory()
