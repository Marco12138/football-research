"""Append-only finite-pool review design; no generated human judgments."""

from __future__ import annotations

import math
from typing import Any, Sequence

from .offball_review import REVIEWERS, digest, finite_population_interval

SEED = 20260921
DESIGN = "finite_pool_srs_v2"


def assigned_reviewers(case: dict) -> tuple[str, ...]:
    """Return preassigned primary and optional duplicate reviewers from CSV or JSON."""
    primary = case["primary_reviewer"]
    if primary not in REVIEWERS:
        raise ValueError("Unknown preassigned reviewer")
    duplicate = str(case.get("double_review", "false")).lower() in ("true", "1")
    return (primary, next(w for w in REVIEWERS if w != primary)) if duplicate else (primary,)


def sample_reviews(pool: Sequence[dict], n: int = 90, duplicates: int = 30,
                   seed: int = SEED) -> list[dict]:
    """Use independent hash domains for uniform selection, assignment and duplicates."""
    if not 0 < n <= len(pool) or not 0 <= duplicates <= n:
        raise ValueError("Insufficient finite pool or invalid budget")
    if len({r["case_id"] for r in pool}) != len(pool):
        raise ValueError("Duplicate pool identity")
    selected = sorted(pool, key=lambda r: (digest(["srs", seed, r["case_id"]]), r["case_id"]))[:n]
    doubled = {r["case_id"] for r in sorted(selected, key=lambda r: (digest(["duplicate", seed, r["case_id"]]), r["case_id"]))[:duplicates]}
    return [dict(r, primary_reviewer=REVIEWERS[int(digest(["primary", seed, r["case_id"]]), 16) % 2],
                 double_review=r["case_id"] in doubled) for r in selected]


def bounds(population: int, sample: int, positives: int) -> tuple[float, float]:
    """Invert two one-sided 95% tails, not a two-sided 95% confidence interval."""
    if population <= 0:
        raise ValueError("Positive population required")
    lo, hi = finite_population_interval(population, sample, positives, .10)
    return lo/population, hi/population


def precision_budget(population: int, n: int) -> dict[str, Any]:
    """Calculate finite-pool power before receiving any human ratings."""
    threshold = next((k for k in range(n+1) if bounds(population, n, k)[0] >= .7), None)
    power = {}
    for p in (.8, .85):
        supportive = round(population*p)
        value = 0. if threshold is None else sum(
            math.comb(supportive, k)*math.comb(population-supportive, n-k)
            for k in range(max(threshold, n-population+supportive), min(n, supportive)+1)
        )/math.comb(population, n)
        power[str(p)] = {"supportive_population": supportive, "true_fraction": supportive/population, "power": value}
    return {"population": population, "sample_size": n, "critical_support_count": threshold,
            "best_possible_lower": bounds(population, n, n)[0], "engineering_gate_reachable": threshold is not None,
            "power": power, "interval": "finite_population_one_sided_95_bounds"}


def summarize_reviews(cases: Sequence[dict], records: Sequence[dict], population: int) -> dict[str, Any]:
    """Use only designated primary judgments; withhold incomplete and duplicate evidence."""
    members = {c["case_id"]: c for c in cases}
    if len(members) != len(cases) or not 0 < len(cases) <= population:
        raise ValueError("Invalid frozen review membership")
    index = {}
    for r in records:
        cid, who = r["case_id"], r["reviewer_id"]
        if cid not in members or who not in assigned_reviewers(members[cid]):
            continue
        if (cid, who) in index:
            raise ValueError("Duplicate immutable judgment")
        index[cid, who] = r
    required = sum(len(assigned_reviewers(c)) for c in cases)
    primary_count = sum((c["case_id"], c["primary_reviewer"]) in index for c in cases)
    result = {"design": DESIGN, "status": "pending", "gate": "pending", "case_count": len(cases),
              "required_reviews": required, "submitted_reviews": len(index), "primary_submitted": primary_count,
              "reviewer_counts": {w: sum(w == who for _, who in index) for w in REVIEWERS},
              "statistics": None, "agreement": None, "cohen_kappa": None, "scientific_gate_changed": False}

    def support(cid: str, who: str) -> int:
        """Keep unclear and insufficient judgments in the primary denominator."""
        r = index[cid, who]
        return int(r["relation"] == "clear" and r["chosen_opponent_id"] == members[cid]["opponent_id"] and r["possession"] == "supported")

    if primary_count == len(cases):
        k = sum(support(c["case_id"], c["primary_reviewer"]) for c in cases)
        lo, hi = bounds(population, len(cases), k)
        result.update(status="primary_complete", gate="supported_for_next_engineering_step" if lo >= .7 else
                      "revise_proxy_definition" if hi < .7 else "insufficient",
                      statistics={"support": k/len(cases), "support_count": k, "lower": lo, "upper": hi,
                                  "interval": "finite_population_one_sided_95_bounds"})
    doubled = [c for c in cases if len(assigned_reviewers(c)) == 2]
    if doubled and all((c["case_id"], w) in index for c in doubled for w in REVIEWERS):
        a = [support(c["case_id"], REVIEWERS[0]) for c in doubled]
        b = [support(c["case_id"], REVIEWERS[1]) for c in doubled]
        po = sum(x == y for x, y in zip(a, b))/len(a)
        pa, pb = sum(a)/len(a), sum(b)/len(b)
        pe = pa*pb+(1-pa)*(1-pb)
        result.update(agreement=po, cohen_kappa=(po-pe)/(1-pe) if pe < 1 else None,
                      agreement_case_count=len(a), kappa_status="ok" if pe < 1 else "undefined_constant_labels")
    if len(index) == required:
        result["status"] = "complete"
    return result
