"""Same-source seasonal result records, not event-level tactical inference."""
from __future__ import annotations

from collections import Counter
from datetime import date
import hashlib
import json
from statistics import mean
from typing import Any

RUN = "20261020-season-continuity-v1"
COMMIT = "e6744429ee395bc86f247348c6184bb08d4eb361"
TEAM = "Bayer 04 Leverkusen"
SEASONS = ("2023/24", "2024/25", "2025/26")
PROCESS_ORDER = ("2024/25", "2025/26", "2023/24")
WINDOW = 5
METRICS = ("goals_for", "goals_against", "goal_difference", "points", "win_pct", "clean_sheet_pct")
UNAVAILABLE = ("shots", "shots_against", "shots_on_target", "possession_pct",
               "pass_completion_pct", "crosses", "xg", "xg_against", "pressures", "recoveries")


def normalize(payload: dict[str, Any], season: str) -> tuple[list[dict], list[dict]]:
    """Retain all fixtures and audit ambiguous scores instead of inventing values."""
    if not isinstance(payload, dict) or season not in SEASONS or not isinstance(payload.get("matches"), list):
        raise ValueError("Unsupported season or missing match list")
    if any(not isinstance(r, dict) or not all(isinstance(r.get(k), (str, type(None))) for k in ("team1", "team2", "date")) for r in payload["matches"]):
        raise ValueError("Malformed fixture record")
    source = f"https://github.com/openfootball/football.json/blob/{COMMIT}/{season.replace('/', '-')}/de.1.json"
    records, failures = [], []
    pairs = Counter((r.get("team1"), r.get("team2")) for r in payload["matches"])
    for index, row in enumerate(payload["matches"]):
        reasons = []
        home, away = row.get("team1"), row.get("team2")
        if not isinstance(home, str) or not isinstance(away, str) or home == away:
            reasons.append("invalid_teams")
        if pairs[(home, away)] != 1:
            reasons.append("duplicate_directed_fixture")
        day = row.get("date")
        try:
            if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
                raise ValueError("Invalid date")
        except (TypeError, ValueError):
            reasons.append("invalid_date")
        score = row.get("score")
        ft = score.get("ft") if isinstance(score, dict) else None
        valid_score = (isinstance(ft, list) and len(ft) == 2
                       and all(type(v) is int and v >= 0 for v in ft))
        if not valid_score:
            reasons.append("unverified_score_shorthand" if isinstance(score, list) else "missing_or_invalid_full_time_score")
        key = json.dumps([season, day, home, away, row.get("round")], ensure_ascii=True)
        match_id = "of-" + hashlib.sha256(key.encode()).hexdigest()[:20]
        record = {"match_id": match_id, "season": season, "source_index": index,
                  "date": day, "time_text": row.get("time"), "timezone": None,
                  "round": row.get("round"), "home": home, "away": away,
                  "home_goals": ft[0] if valid_score else None,
                  "away_goals": ft[1] if valid_score else None,
                  "score_valid": valid_score, "eligible": not reasons,
                  "quality_reasons": reasons, "source": "OpenFootball", "source_commit": COMMIT,
                  "source_url": source, "score_field": "score.ft" if valid_score else None}
        records.append(record)
        for reason in reasons:
            failures.append({"season": season, "match_id": match_id, "source_index": index,
                             "home": home, "away": away, "reason": reason})
    return records, failures


def team_records(matches: list[dict], team: str) -> list[dict]:
    """Express explicit scores from one team's perspective, retaining missing rows."""
    rows = []
    for m in matches:
        if team not in (m["home"], m["away"]):
            continue
        home = m["home"] == team
        gf, ga = (m["home_goals"], m["away_goals"]) if home else (m["away_goals"], m["home_goals"])
        valid = m["eligible"]
        result = ("W" if gf > ga else "D" if gf == ga else "L") if valid else None
        values = {"goals_for": gf if valid else None, "goals_against": ga if valid else None,
                  "goal_difference": gf-ga if valid else None,
                  "points": {"W": 3, "D": 1, "L": 0}.get(result),
                  "win_pct": 100*int(result == "W") if valid else None,
                  "clean_sheet_pct": 100*int(ga == 0) if valid else None}
        rows.append({**m, "team": team, "opponent": m["away"] if home else m["home"],
                     "venue": "home" if home else "away", "result": result, **values,
                     **{key: None for key in UNAVAILABLE}, "detail_match_id": None})
    return sorted(rows, key=lambda r: (r["season"], r["date"] or "", r["match_id"], r["source_index"]))


def with_rolling(rows: list[dict], window: int = WINDOW) -> list[dict]:
    """Compute separate past-only and postmatch windows; never bridge missing slots."""
    if window < 1:
        raise ValueError("Window must be positive")
    rows = sorted(rows, key=lambda r: (r["season"], r["date"] or "", r["match_id"], r["source_index"]))
    output = []
    for i, row in enumerate(rows):
        prior = [r for r in rows[:i] if r["season"] == row["season"]
                 and r["date"] and row["date"] and r["date"] < row["date"]][-window:]
        including = [r for r in rows[:i+1] if r["season"] == row["season"]][-window:]
        new = {**row, "rolling": {}, "prior": {}, "rolling_coverage": {}, "prior_coverage": {},
               "prior_match_ids": [r["match_id"] for r in prior],
               "prior_latest_date": max((r["date"] for r in prior), default=None)}
        for key in METRICS:
            for label, selected in (("rolling", including), ("prior", prior)):
                valid = [r[key] for r in selected if r[key] is not None]
                new[label][key] = mean(valid) if len(selected) == window == len(valid) else None
                new[label+"_coverage"][key] = len(valid)
        output.append(new)
    return output


def aggregate(rows: list[dict]) -> dict[str, Any]:
    """Report result denominators explicitly; this is not tactical efficiency."""
    valid = [r for r in rows if r["eligible"]]
    counts = Counter(r["result"] for r in valid)
    return {"fixtures": len(rows), "scored": len(valid), "wins": counts["W"],
            "draws": counts["D"], "losses": counts["L"],
            "goals_for_total": sum(r["goals_for"] for r in valid) if valid else None,
            "goals_against_total": sum(r["goals_against"] for r in valid) if valid else None,
            "result_points_total": sum(r["points"] for r in valid) if valid else None,
            "complete": len(rows) == len(valid) == 34,
            "metrics": {key: mean(r[key] for r in valid) if valid else None for key in METRICS}}


def coverage(matches: list[dict]) -> dict[str, Any]:
    """Separate complete fixtures from usable full-time results and missing fields."""
    teams = Counter(t for r in matches for t in (r["home"], r["away"]))
    unique = {(r["home"], r["away"]) for r in matches}
    schedule_ok = (len(matches) == len(unique) == 306 and len(teams) == 18
                   and set(teams.values()) == {34} and all(a != b for a, b in unique))
    return {"fixtures": len(matches), "teams": len(teams), "schedule_complete": schedule_ok,
            "valid_results": sum(r["eligible"] for r in matches),
            "result_complete": schedule_ok and all(r["eligible"] for r in matches),
            "team_fixture_counts": dict(sorted(teams.items()))}
