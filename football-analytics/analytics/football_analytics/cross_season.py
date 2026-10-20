"""Historical team-only comparison; never a league-relative style replication."""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

import numpy as np

from . import team_context as tc
from . import team_style as ts

RUN = "20261019-cross-season-v1"
SEASONS = ("2015/16", "2023/24")
SEED = 2026101903
CELLS = [f"{venue}:{score}:{tier}" for venue in ("home", "away")
         for score in ("leading", "drawing", "trailing")
         for tier in ("unknown", "lower", "middle", "higher")]
NAMES = {"Bayer 04 Leverkusen": ts.TEAM, "Bayern München": "Bayern Munich",
    "FC Bayern München": "Bayern Munich", "1. FC Köln": "FC Köln", "1. FSV Mainz 05": "FSV Mainz 05",
    "1899 Hoffenheim": "Hoffenheim", "TSG 1899 Hoffenheim": "Hoffenheim",
    "Bor. Mönchengladbach": "Borussia Mönchengladbach", "FC Augsburg": "Augsburg",
    "FC Ingolstadt 04": "Ingolstadt", "FC Schalke 04": "Schalke 04", "Hertha BSC": "Hertha Berlin",
    "SV Darmstadt 98": "Darmstadt 98", "VfL Wolfsburg": "Wolfsburg", "SV Werder Bremen": "Werder Bremen",
    "1. FC Heidenheim 1846": "FC Heidenheim", "1. FC Union Berlin": "Union Berlin",
    "SC Freiburg": "Freiburg", "VfL Bochum 1848": "Bochum"}


def read_results(payload: dict) -> list[dict]:
    """Require a complete dated double round robin; never fuzzy-match team names."""
    rows, pairs = [], set()
    for raw in payload["matches"]:
        day = date.fromisoformat(raw["date"]).isoformat()
        home, away = (NAMES.get(raw[k], raw[k]) for k in ("team1", "team2"))
        score = raw.get("score", {}).get("ft")
        if home == away or (home, away) in pairs or not isinstance(score, list) or len(score) != 2:
            raise ValueError("Duplicate fixture or missing result")
        if any(type(v) is not int or v < 0 for v in score):
            raise ValueError("Invalid final score")
        pairs.add((home, away))
        rows.append({"date": day, "home": home, "away": away, "score": score})
    counts = Counter(t for m in rows for t in (m["home"], m["away"]))
    if len(rows) != 306 or len(counts) != 18 or set(counts.values()) != {34}:
        raise ValueError("Incomplete 18-team, 306-match result season")
    return sorted(rows, key=lambda m: (m["date"], m["home"], m["away"]))


def join_priors(matches: list[dict], results: list[dict]) -> tuple[dict[int, dict], list[dict]]:
    """Exact date/teams/score reconciliation before using strictly earlier results."""
    lookup = {(m["date"], m["home"], m["away"]): m for m in results}
    strengths = {(r["date"], r["team"]): r for r in tc.prior_strength(results, tc.ContextConfig())}
    priors, audit = {}, []
    for m in matches:
        home, away = m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]
        key = (m["match_date"], home, away)
        matched = lookup.get(key)
        ok = matched is not None and matched["score"] == [m["home_score"], m["away_score"]]
        audit.append({"match_id": m["match_id"], "date": key[0], "home": home, "away": away,
                      "status": "matched" if ok else "mismatch", "score": [m["home_score"], m["away_score"]]})
        if ok:
            opponent = away if home == ts.TEAM else home
            priors[m["match_id"]] = {"opponent": strengths[key[0], opponent], "own": strengths[key[0], ts.TEAM]}
    return priors, audit


def compare(rows: list[dict], units: dict[str, list[int]], metric: str, draws: int = 2000) -> dict:
    """Keep unsupported cells and conditional ranges, with no stability pass label."""
    kind, label, _, _, scale, unit = ts.METRICS[metric]
    num, den = tc.COHORT_FIELDS[metric]
    arrays = [tc.tensor(rows, units[s], CELLS, num, den) for s in SEASONS]
    totals = [a.sum(axis=0) for a in arrays]
    counts = [(a[:, :, 1] > 0).sum(axis=0) for a in arrays]
    mask = (counts[0] >= 3) & (counts[1] >= 3)
    reference = totals[1][:, 1]
    support = [{"cell": c, "included": bool(mask[i]), "old_matches": int(counts[0][i]),
                "new_matches": int(counts[1][i]), "reference_denominator": float(reference[i])}
               for i, c in enumerate(CELLS)]
    raw = [float(scale*t[:, 0].sum()/t[:, 1].sum()) if t[:, 1].sum() else None for t in totals]
    coverage = [float(t[mask, 1].sum()/t[:, 1].sum()) if t[:, 1].sum() else 0 for t in totals]
    result = {"metric": metric, "label": label, "kind": kind, "unit": unit, "raw": raw,
        "raw_difference": raw[1]-raw[0] if all(v is not None for v in raw) else None,
        "coverage": coverage, "support": support, "adjusted": None, "difference": None,
        "weighted_range": None, "ordinary_range": None, "weights": [], "status": "insufficient",
        "stability_claim": "not_identified", "xg_model_version": "unknown" if "xg" in metric else "not_applicable"}
    if not mask.any():
        return result
    w = reference[mask]/reference[mask].sum()
    result["weights"] = w.tolist()
    values = [float(scale*(t[mask, 0]/t[mask, 1])@w) for t in totals]
    result.update(adjusted=values, difference=values[1]-values[0],
                  status="restricted_support" if min(coverage) < .7 else "descriptive_support_only")
    rng = np.random.default_rng(SEED)
    for name in ("weighted_range", "ordinary_range"):
        simulated = []
        for a in arrays:
            n = len(a)
            mw = rng.exponential(size=(draws, n)) if name == "weighted_range" else rng.multinomial(n, np.full(n, 1/n), size=draws)
            sums = np.einsum("bm,mck->bck", mw, a[:, mask])
            ratios = np.divide(sums[:, :, 0], sums[:, :, 1], out=np.full_like(sums[:, :, 0], np.nan), where=sums[:, :, 1] > 0)
            simulated.append(scale*ratios@w)
        diff = simulated[1]-simulated[0]
        valid = diff[np.isfinite(diff)]
        result[name] = {"range": np.quantile(valid, [.025, .975]).tolist() if len(valid) else None,
                        "valid": len(valid), "draws": draws, "failed": draws-len(valid)}
    return result


def package_quality(raw: list[dict], package: dict) -> dict:
    """Audit channel presence; absence never silently establishes a real zero."""
    types = Counter(e.get("type", {}).get("name", "unknown") for e in raw)
    own = [e for e in package["events"] if e["team"] == ts.TEAM]
    passes = [e for e in own if e["type"] == "Pass"]
    return {"match_id": package["match"]["match_id"], "season": package["match"]["split"],
            "events": len(raw), "event_types": dict(types),
            "located_passes": sum(bool(e["start"] and e["end"]) for e in passes), "passes": len(passes),
            "quality": package["quality"], "tracking": False,
            "capture_intensity_equivalence": "unverified", "xg_training_version": "unknown"}


def choose_cases(packages: list[dict]) -> tuple[dict[str, dict], list[dict]]:
    """Select both fixed feature roles chronologically, never on aggregate effects."""
    candidates = [c for p in packages for c in tc.feature_candidates(p, tc.ContextConfig())]
    lookup = {p["match"]["match_id"]: p for p in packages}
    selected, audit = {}, []
    for season in SEASONS:
        for metric in ts.METRICS:
            for role in ("a", "b"):
                pool = sorted([c for c in candidates if c["match"]["split"] == season and c["metric"] == metric and c["role"] == role],
                              key=lambda c: (c["match"]["date"], c["match"]["match_id"], c["period"], c["index"]))
                audit.append({"season": season, "metric": metric, "role": role, "candidates": len(pool),
                              "status": "selected" if pool else "no_candidate", "case_id": pool[0]["case_id"] if pool else None})
                if not pool:
                    continue
                c = pool[0]
                package = lookup[c["match"]["match_id"]]
                events = [e for e in package["events"] if e["period"] == c["period"] and c["index"] <= e["index"] <= c["end_index"]]
                selected[c["case_id"]] = {"run_id": RUN, "source_commit": ts.SOURCE_COMMIT,
                    "match": c["match"], "case": c, "events": events, "data_mode": "event_sequence", "is_interpolated": False}
    return selected, audit
