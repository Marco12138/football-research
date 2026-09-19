"""Frozen finite-pool sampling and independent human review; no inferred judgments."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Sequence

from .defensive_forces_phase2 import DEFENSIVE_STATES

SEED = 20260919
REVIEWERS = ("reviewer_1", "reviewer_2")
CATEGORIES = ("unclear_pair", "possession_uncertain", "set_piece", "substitution",
              "boundary", "aerial_ball", "missing_identity", "other", "none")
QUOTAS = {"sample-game-1": (14, 6), "sample-game-2": (13, 7), "sample-game-3": (13, 7)}


def digest(parts: Sequence[Any]) -> str:
    """Hash typed, domain-separated keys independently of CSV ordering."""
    return hashlib.sha256(json.dumps(list(parts), ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


def allocate(capacities: Sequence[int], quota: int) -> list[int]:
    """Allocate one per nonempty layer, then largest remainders within capacity."""
    if quota < 0 or any(c < 0 for c in capacities):
        raise ValueError("Negative sampling capacity or quota")
    result = [0]*len(capacities)
    left = min(quota, sum(capacities))
    for i, count in enumerate(capacities):
        if count and left:
            result[i], left = 1, left-1
    remaining = [c-n for c, n in zip(capacities, result)]
    if left:
        total = sum(remaining)
        floors = [left*c//total for c in remaining]
        extras = left-sum(floors)
        order = sorted(range(len(capacities)), key=lambda i: (-(left*remaining[i] % total), i))
        for i in order[:extras]:
            floors[i] += 1
        result = [a+b for a, b in zip(result, floors)]
    return result


def sample_pool(origins: Sequence[dict], seed: int = SEED) -> tuple[list[dict], list[dict], list[dict]]:
    """Deduplicate six-second blocks before stratified, result-blind case selection."""
    blocks: dict[tuple, dict] = {}
    keys = set()
    for raw in origins:
        row = dict(raw)
        mid, period, frame = str(row["match_id"]), int(row["period"]), int(row["frame_index"])
        t = float(row["timestamp"])
        if not math.isfinite(t) or int(row["candidate_count"]) < 1 or row["state"] not in DEFENSIVE_STATES:
            raise ValueError("Invalid frozen eligible origin")
        key = (mid, period, frame, str(row["player_id"]))
        if key in keys:
            raise ValueError("Duplicate frozen origin")
        keys.add(key)
        block = math.floor(t/6)
        row.update(period=period, frame_index=frame, timestamp=t, start_time=block*6., end_time=(block+1)*6.,
                   candidate_count=int(row["candidate_count"]), candidate_type="single" if int(row["candidate_count"]) == 1 else "multiple",
                   pool_priority=digest(["pool", seed, *key]), case_id=digest(["case", seed, *key])[:20])
        row["stratum"] = "|".join((mid, row["state"], row["candidate_type"]))
        block_key = (mid, period, block)
        if block_key not in blocks or row["pool_priority"] < blocks[block_key]["pool_priority"]:
            blocks[block_key] = row
    pool = sorted(blocks.values(), key=lambda r: (r["match_id"], r["period"], r["start_time"]))
    selected, strata = [], []
    for mid, quotas in QUOTAS.items():
        for kind, quota in zip(("single", "multiple"), quotas):
            layers = [[r for r in pool if r["match_id"] == mid and r["candidate_type"] == kind and r["state"] == s]
                      for s in DEFENSIVE_STATES]
            sizes = allocate([len(v) for v in layers], quota)
            for state, layer, n in zip(DEFENSIVE_STATES, layers, sizes):
                chosen = sorted(layer, key=lambda r: digest(["selection", seed, r["case_id"]]))[:n]
                selected.extend(chosen)
                strata.append({"stratum": "|".join((mid, state, kind)), "match_id": mid, "state": state,
                               "candidate_type": kind, "population_size": len(layer), "sample_size": n,
                               "game_type_quota": quota, "game_type_shortage": max(0, quota-sum(sizes))})
    return pool, sorted(selected, key=lambda r: digest(["display", seed, r["case_id"]])), strata


def finite_population_interval(population: int, sample: int, positives: int, alpha: float) -> tuple[int, int]:
    """Invert exact hypergeometric tails for the finite number of supportive cases."""
    if not 0 <= positives <= sample <= population or not 0 < alpha < 1:
        raise ValueError("Invalid finite population interval input")
    if not sample:
        return 0, population
    denominator = math.comb(population, sample)

    def tail(k: int, upper: bool) -> float:
        """Evaluate exact integer mass before floating conversion, without scipy."""
        low, high = max(0, sample-population+k), min(sample, k)
        start, end = (max(low, positives), high) if upper else (low, min(high, positives))
        return sum(math.comb(k, x)*math.comb(population-k, sample-x) for x in range(start, end+1))/denominator

    low, high = positives, population-sample+positives
    a, b = low, high
    while a < b:
        m = (a+b)//2
        if tail(m, True) >= alpha/2:
            b = m
        else:
            a = m+1
    lower = a
    a, b = low, high
    while a < b:
        m = (a+b+1)//2
        if tail(m, False) >= alpha/2:
            a = m
        else:
            b = m-1
    return lower, a


def review_summary(cases: Sequence[dict], strata: Sequence[dict], records: Sequence[dict]) -> dict:
    """Withhold aggregate judgments until both independent review sets are complete."""
    case_map = {c["case_id"]: c for c in cases}
    index = {(r["case_id"], r["reviewer_id"]): r for r in records
             if r["case_id"] in case_map and r["reviewer_id"] in REVIEWERS}
    counts = {who: sum((c, who) in index for c in case_map) for who in REVIEWERS}
    output = {"status": "pending", "case_count": len(cases), "required_reviews": len(cases)*2,
              "submitted_reviews": len(index), "reviewer_counts": counts, "gate": "pending",
              "population": "deduplicated_six_second_review_pool", "statistics": None}
    if not cases or any(n != len(cases) for n in counts.values()):
        return output
    nonempty = [s for s in strata if int(s["population_size"]) > 0]
    if any(int(s["sample_size"]) == 0 or int(s["game_type_shortage"]) for s in nonempty):
        return output | {"status": "complete_with_sampling_shortage", "gate": "insufficient"}
    total = sum(int(s["population_size"]) for s in nonempty)
    stats, labels = {}, {}
    for who in REVIEWERS:
        lower = upper = estimate = 0.
        flags, insufficient = {}, 0
        for cid, case in case_map.items():
            r = index[cid, who]
            flags[cid] = int(r["relation"] == "clear" and r["chosen_opponent_id"] == case["opponent_id"] and r["possession"] == "supported")
            insufficient += r["relation"] == "insufficient" or r["possession"] == "insufficient"
        labels[who] = flags
        for s in nonempty:
            ids = [c["case_id"] for c in cases if c["stratum"] == s["stratum"]]
            n, N = len(ids), int(s["population_size"])
            if n != int(s["sample_size"]):
                raise ValueError("Review sample and frozen strata disagree")
            k = sum(flags[c] for c in ids)
            lo, hi = finite_population_interval(N, n, k, .05/len(nonempty))
            estimate += N*k/n
            lower += lo
            upper += hi
        stats[who] = {"weighted_support": estimate/total, "lower": lower/total, "upper": upper/total,
                      "insufficient_cases": insufficient, "interval": "stratified_finite_population_bonferroni_95"}
    agreement = sum(labels[REVIEWERS[0]][c] == labels[REVIEWERS[1]][c] for c in case_map)/len(cases)
    means = [sum(labels[w].values())/len(cases) for w in REVIEWERS]
    chance = means[0]*means[1]+(1-means[0])*(1-means[1])
    kappa = (agreement-chance)/(1-chance) if chance < 1 else None
    gate = "supported_for_next_engineering_step" if all(s["lower"] >= .7 for s in stats.values()) else (
        "revise_proxy_definition" if any(s["upper"] < .7 for s in stats.values()) else "insufficient")
    return output | {"status": "complete", "gate": gate, "statistics": stats, "agreement": agreement,
                     "cohen_kappa": kappa, "kappa_status": "ok" if kappa is not None else "undefined_constant_labels",
                     "scientific_gate_changed": False}
