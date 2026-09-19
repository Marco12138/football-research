"""Outcome-free precision audit of the frozen finite-pool human-review design."""

from __future__ import annotations

from typing import Any, Sequence

from .offball_review import finite_population_interval, CATEGORIES, REVIEWERS


def audit_review_design(strata: Sequence[dict]) -> dict[str, Any]:
    """Report the largest attainable lower bound without inventing human judgments."""
    layers = [s for s in strata if int(s["population_size"]) > 0]
    N = sum(int(s["population_size"]) for s in layers)
    if not N:
        return {"status": "insufficient", "engineering_gate_reachable": False, "best_possible_lower": None}
    lower = sum(finite_population_interval(int(s["population_size"]), int(s["sample_size"]), int(s["sample_size"]), .05/len(layers))[0]
                for s in layers)/N
    shortage = any(int(s["game_type_shortage"]) or not int(s["sample_size"]) for s in layers)
    return {"status": "outcome_free_design_audit", "nonempty_strata": len(layers), "population_size": N,
            "sample_size": sum(int(s["sample_size"]) for s in layers), "best_possible_lower": lower,
            "engineering_threshold": .7, "engineering_gate_reachable": lower >= .7 and not shortage,
            "is_human_evaluation": False, "threshold_changed": False,
            "interpretation": "This frozen pilot can diagnose proxy errors, but cannot clear its engineering gate at the present precision." if lower < .7 else
                              "The engineering threshold is attainable in principle; actual reviews are still required."}


def completed_disagreements(summary: dict, records: Sequence[dict]) -> dict[str, Any]:
    """Only expose categories and disagreement identities after both first-review sets close."""
    if summary.get("status") not in ("complete", "complete_with_sampling_shortage"):
        return {"category_distribution": None, "disagreements": None}
    counts = {who: {category: sum(r["reviewer_id"] == who and r["category"] == category for r in records)
                    for category in CATEGORIES} for who in REVIEWERS}
    index = {(r["case_id"], r["reviewer_id"]): r for r in records}
    keys = ("relation", "chosen_opponent_id", "possession", "category", "overinterpretation")
    differences = []
    for cid in sorted({r["case_id"] for r in records}):
        first, second = (index.get((cid, who)) for who in REVIEWERS)
        if first is not None and second is not None:
            fields = [key for key in keys if first.get(key) != second.get(key)]
            if fields:
                differences.append({"case_id": cid, "differing_fields": fields})
    return {"category_distribution": counts, "disagreements": differences}
