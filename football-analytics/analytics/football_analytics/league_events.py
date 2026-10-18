"""Source-isolated, descriptive Bundesliga event comparisons; no model training."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
from typing import Any

import numpy as np

from . import team_context as tc

RUN = "20261018-impect-league-v1"
COMMIT = "d412b35943340d50867a48deddf64fb7b65c6191"
TARGET = "Bayer 04 Leverkusen"
METRICS = {
    "forward_pass": ("向前传球比例", "forward", "located_pass", 100., "%", "打法"),
    "pass_length": ("传球平均长度", "length_sum", "located_pass", 1., "米", "打法"),
    "wide_entry": ("边路入三区传球比例", "wide_entry", "entries", 100., "%", "打法"),
    "high_regain": ("高位夺回比例", "high_regain", "regains", 100., "%", "打法"),
    "regain_height": ("夺回平均位置", "regain_x", "regains", 1., "米", "打法"),
    "cross_share": ("传中占传球比例", "crosses", "passes", 100., "%", "打法"),
    "provider_success": ("供应商成功传球比例", "success", "passes", 100., "%", "结果"),
    "shot_distance": ("射门平均距离", "shot_distance", "located_shots", 1., "米", "结果"),
}
REGAINS = {"INTERCEPTION", "LOOSE_BALL_REGAIN", "GROUND_DUEL"}


@dataclass(frozen=True)
class LeagueConfig:
    """Fixed spatial boundaries in meters, not selected using season results."""
    final_third_x: float = 17.5
    wide_abs_y: float = 20.4
    seed: int = 20261020
    draws: int = 1000
    split_date: str = "2024-02-23"
    minimum_coverage: float = .70
    minimum_valid_draws: int = 800


def coordinates(event: dict, key: str) -> tuple[float, float] | None:
    """Read only supplier-normalized coordinates; never infer missing endpoints."""
    point = (event.get(key) or {}).get("adjCoordinates") or {}
    x, y = point.get("x"), point.get("y")
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        if math.isfinite(x) and math.isfinite(y) and abs(x) <= 52.5 and abs(y) <= 34:
            return float(x), float(y)
    return None


def validate_schedule(matches: list[dict], squads: list[dict]) -> dict[int, str]:
    """Require the complete double round robin and exact supplier match IDs."""
    names = {s["id"]: s["name"] for s in squads}
    counts = Counter(t for m in matches for t in (m["homeSquadId"], m["awaySquadId"]))
    pairs = Counter((m["homeSquadId"], m["awaySquadId"]) for m in matches)
    if (len(matches) != 306 or len({m["id"] for m in matches}) != 306 or len(counts) != 18
            or set(counts.values()) != {34} or len(pairs) != 306 or any(a == b for a, b in pairs)
            or set(counts) - names.keys() or not all(m["available"] and m["iterationId"] == 743 for m in matches)):
        raise ValueError("Incomplete or inconsistent Bundesliga schedule")
    return names


def event_features(event: dict, config: LeagueConfig) -> dict[str, float]:
    """Compute explicit event-derived counts, including unsuccessful passes."""
    kind, action = event.get("actionType"), event.get("action")
    start, end = coordinates(event, "start"), coordinates(event, "end")
    r: dict[str, float] = {}
    if kind == "PASS":
        r = {"passes": 1., "success": float(event.get("result") == "SUCCESS"),
             "crosses": float(action in {"LOW_CROSS", "HIGH_CROSS"})}
        if start is not None and end is not None:
            entry = start[0] < config.final_third_x <= end[0]
            r.update(located_pass=1., forward=float(end[0] > start[0]),
                     length_sum=math.dist(start, end), entries=float(entry),
                     wide_entry=float(entry and abs(end[1]) >= config.wide_abs_y))
    elif kind in REGAINS and start is not None:
        r = {"regains": 1., "high_regain": float(start[0] >= config.final_third_x), "regain_x": start[0]+52.5}
    elif kind == "SHOT" and start is not None:
        r = {"located_shots": 1., "shot_distance": math.dist(start, (52.5, 0.))}
    return r


def match_cells(events: list[dict], match: dict, names: dict[int, str], config: LeagueConfig) -> tuple[list[dict], dict, dict]:
    """Aggregate pre-event score strata; goal outcomes never alter their own state."""
    home, away = match["homeSquadId"], match["awaySquadId"]
    if len({e["id"] for e in events}) != len(events) or len({e["index"] for e in events}) != len(events):
        raise ValueError("Duplicate event identifiers")
    rows: dict[tuple, Counter] = defaultdict(Counter)
    score, quality = {home: 0, away: 0}, Counter()
    previous: dict[int, float] = {}
    for e in sorted(events, key=lambda x: x["index"]):
        period = e.get("periodId")
        quality["events"] += 1
        quality["no_video"] += int(e.get("actionType") == "NO_VIDEO")
        if period not in {1, 2}:
            quality["excluded_period"] += 1
            continue
        clock = (e.get("gameTime") or {}).get("gameTimeInSec")
        if not isinstance(clock, (int, float)) or not math.isfinite(clock):
            raise ValueError("Missing event clock")
        native = clock - (period-1)*10000
        if native < 0 or native < previous.get(period, 0):
            raise ValueError("Non-monotonic or invalid native period clock")
        previous[period] = native
        team = e.get("squadId")
        if team not in score:
            quality["unassigned_team"] += 1
            continue
        opp = away if team == home else home
        state = "leading" if score[team] > score[opp] else "trailing" if score[team] < score[opp] else "drawing"
        rows[team, state].update(event_features(e, config))
        if e.get("actionType") == "PASS":
            quality["pass_" + str(e.get("result") or "missing").lower()] += 1
            quality["passes"] += 1
            quality["pass_coordinates_missing"] += int(coordinates(e, "start") is None or coordinates(e, "end") is None)
        if e.get("actionType") in {"GOAL", "OWN_GOAL"}:
            score[opp if e["actionType"] == "OWN_GOAL" else team] += 1
    result = []
    for (team, state), values in rows.items():
        result.append({"match_unit": match["id"], "date": match["scheduledDate"][:10], "team": names[team],
                       "opponent": names[away if team == home else home], "venue": "home" if team == home else "away",
                       "state": state, **values})
    game = {"match_id": match["id"], "date": match["scheduledDate"][:10], "home": names[home],
            "away": names[away], "score": [score[home], score[away]]}
    return result, game, {"match_id": match["id"], **quality}


def compare_season(rows: list[dict], matches: list[dict], config: LeagueConfig) -> tuple[list[dict], list[dict], list[dict]]:
    """Keep all eight tests and common-support diagnostics; never assign uniqueness."""
    settings = tc.ContextConfig(seed=config.seed, bootstrap_draws=config.draws, reference_before=config.split_date)
    strength = tc.prior_strength(matches, settings)
    tiers = {(s["date"], s["team"]): s["tier"] for s in strength}
    enriched = [{**r, "cell": ":".join([r["venue"], r["state"], tiers[r["date"], r["opponent"]]])} for r in rows]
    cells = sorted({r["cell"] for r in enriched})
    units = [m["match_id"] for m in matches]
    results, raw = [], []
    for metric, (label, num, den, scale, unit, kind) in METRICS.items():
        for team in sorted({r["team"] for r in enriched}):
            rr = [r for r in enriched if r["team"] == team]
            n, d = sum(r.get(num, 0) for r in rr), sum(r.get(den, 0) for r in rr)
            raw.append({"metric": metric, "team": team, "value": scale*n/d if d else None,
                        "denominator": d, "matches": len({r["match_unit"] for r in rr}), "unit": unit})
        arows = [r for r in enriched if r["team"] == TARGET]
        brows = [r for r in enriched if r["team"] != TARGET]
        a, b = (tc.tensor(r, units, cells, num, den) for r in (arows, brows))
        ref = tc.tensor([r for r in brows if r["date"] < config.split_date], units, cells, num, den)[:, :, 1].sum(axis=0)
        result = tc.compare(a, b, ref, scale, settings, paired=True)
        periods = {}
        for phase in ("early", "late"):
            selection = lambda r: (r["date"] < config.split_date) == (phase == "early")
            aa, bb = (tc.tensor([r for r in rr if selection(r)], units, cells, num, den) for rr in (arows, brows))
            periods[phase] = tc.compare(aa, bb, ref, scale, settings, paired=True, bootstrap=False)
        diffs = [result["difference"], *(p["difference"] for p in periods.values())]
        same = all(d is not None for d in diffs) and (all(d > 0 for d in diffs) or all(d < 0 for d in diffs))
        enough = result["reference_coverage"] >= config.minimum_coverage and result["valid_bootstrap"] >= config.minimum_valid_draws
        stable = same and enough and all(p["reference_coverage"] >= config.minimum_coverage for p in periods.values())
        results.append({"metric": metric, "label": label, "unit": unit, "kind": kind, "periods": periods,
            "direction_status": "descriptive_consistent" if stable else "uncertain_or_low_support",
            "same_direction": same, "cells": cells, **result})
    return results, raw, strength
