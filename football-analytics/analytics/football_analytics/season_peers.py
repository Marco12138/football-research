"""Append-only descriptive peer comparison with fixed support and match weights."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from . import league_events as le
from . import team_context as tc

RUN = "20261019-season-peer-support-v1"
CELLS = [f"{venue}:{state}" for venue in ("home", "away")
         for state in ("leading", "drawing", "trailing")]


@dataclass(frozen=True)
class PeerConfig:
    """Prespecified support, period and resampling settings; not fitted to effects."""
    minimum_matches: int = 3
    minimum_coverage: float = .70
    split_date: str = "2024-02-23"
    seed: int = 2026101901
    draws: int = 2000
    simulation_seed: int = 2026101902
    simulations: int = 200
    simulation_draws: int = 200


def qualify(rows: list[dict], games: list[dict]) -> tuple[list[dict], list[dict]]:
    """Select both arms using only earlier-date team results, never final rank."""
    strengths = tc.prior_strength(games, tc.ContextConfig())
    lookup = {(s["date"], s["team"]): s for s in strengths}
    audit = []
    for game in games:
        for team in (game["home"], game["away"]):
            s = lookup[game["date"], team]
            audit.append({**s, "match_id": game["match_id"], "eligible": s["tier"] == "higher",
                          "reason": "eligible" if s["tier"] == "higher" else
                          "insufficient_history" if s["tier"] == "unknown" else "below_prior_tier"})
    eligible = {(r["match_id"], r["team"]) for r in audit if r["eligible"]}
    selected = [{**r, "cell": r["venue"]+":"+r["state"],
                 "own_prior": lookup[r["date"], r["team"]]["shrunk_ppg"],
                 "opponent_prior": lookup[r["date"], r["opponent"]]["shrunk_ppg"]}
                for r in rows if (r["match_unit"], r["team"]) in eligible]
    return selected, audit


def estimate(a: np.ndarray, b: np.ndarray, weights: np.ndarray, scale: float,
             match_weights: np.ndarray) -> np.ndarray:
    """Compute paired differences; reject any empty selected cell explicitly."""
    totals_a = np.einsum("bm,mck->bck", match_weights, a)
    totals_b = np.einsum("bm,mck->bck", match_weights, b)
    valid = (totals_a[:, :, 1] > 0).all(axis=1) & (totals_b[:, :, 1] > 0).all(axis=1)
    out = np.full(len(match_weights), np.nan)
    out[valid] = scale * ((totals_a[valid, :, 0]/totals_a[valid, :, 1]
                          - totals_b[valid, :, 0]/totals_b[valid, :, 1]) @ weights)
    return out


def intervals(a: np.ndarray, b: np.ndarray, weights: np.ndarray, scale: float,
              config: PeerConfig, seed: int) -> dict:
    """Keep positive-weight ranges separate from failed classical resamples."""
    rng = np.random.default_rng(seed)
    n = len(a)
    positive = rng.exponential(size=(config.draws, n))
    ordinary = rng.multinomial(n, np.full(n, 1/n), size=config.draws)
    bayes = estimate(a, b, weights, scale, positive)
    classic = estimate(a, b, weights, scale, ordinary)
    def audit(values: np.ndarray) -> dict:
        """Report failures instead of silently treating survivors as nominal CIs."""
        good = values[np.isfinite(values)]
        return {"range": np.quantile(good, [.025, .975]).tolist() if len(good) else None,
                "valid": len(good), "draws": config.draws,
                "failure_rate": 1-len(good)/config.draws}
    return {"conditional_match_weight_range": audit(bayes), "ordinary_bootstrap_audit": audit(classic)}


def compare_metric(rows: list[dict], games: list[dict], metric: str,
                   config: PeerConfig) -> dict:
    """Use one denominator-only support intersection for all three periods."""
    label, num, den, scale, unit, kind = le.METRICS[metric]
    units = sorted({r["match_unit"] for r in rows})
    arms = [[r for r in rows if (r["team"] == le.TARGET) == target] for target in (True, False)]
    tensors = {}
    for period in ("all", "early", "late"):
        tensors[period] = [tc.tensor([r for r in arm if period == "all" or
                          (r["date"] < config.split_date) == (period == "early")], units, CELLS, num, den)
                           for arm in arms]
    counts = np.stack([(t[:, :, 1] > 0).sum(axis=0)
                       for p in ("early", "late") for t in tensors[p]])
    reference = tensors["early"][1][:, :, 1].sum(axis=0)
    mask = (counts >= config.minimum_matches).all(axis=0) & (reference > 0)
    coverage = float(reference[mask].sum()/reference.sum()) if reference.sum() else 0.
    weights = reference[mask]/reference[mask].sum() if mask.any() else np.array([])
    support = [{"cell": cell, "included": bool(mask[i]), "reference_denominator": float(reference[i]),
                "target_early_matches": int(counts[0, i]), "peer_early_matches": int(counts[1, i]),
                "target_late_matches": int(counts[2, i]), "peer_late_matches": int(counts[3, i]),
                "reason": "supported" if mask[i] else "fewer_than_three_matches_in_at_least_one_arm_period"}
               for i, cell in enumerate(CELLS)]
    periods = {}
    for period, (a, b) in tensors.items():
        values, fractions, effective, maximum = [], [], [], []
        raw = []
        for t in (a, b):
            total = t.sum(axis=(0, 1))
            raw.append(float(scale*total[0]/total[1]) if total[1] else None)
            d = t[:, mask, 1].sum(axis=1)
            fractions.append(float(d.sum()/total[1]) if total[1] else 0.)
            effective.append(float(d.sum()**2/(d@d)) if d@d else 0.)
            maximum.append(float(d.max()/d.sum()) if d.sum() else None)
            sums = t[:, mask].sum(axis=0)
            values.append(float(scale*(sums[:, 0]/sums[:, 1])@weights) if mask.any() else None)
        periods[period] = {"target": values[0], "peer": values[1],
            "difference": values[0]-values[1] if mask.any() else None,
            "raw_target": raw[0], "raw_peer": raw[1], "exposure_coverage": fractions,
            "effective_exposure_matches": effective, "maximum_match_share": maximum}
    result = {"metric": metric, "label": label, "unit": unit, "kind": kind,
              "support": support, "cells": [c for c, ok in zip(CELLS, mask) if ok],
              "weights": weights.tolist(), "reference_coverage": coverage, "periods": periods,
              "status": "insufficient" if not mask.any() else "restricted_support" if
              min([coverage, *[x for p in periods.values() for x in p["exposure_coverage"]]]) < config.minimum_coverage
              else "descriptive_support_only"}
    if mask.any():
        a, b = tensors["all"]
        result.update(intervals(a[:, mask], b[:, mask], weights, scale, config, config.seed))
    else:
        result.update(conditional_match_weight_range=None, ordinary_bootstrap_audit=None)
    return result


def balance(rows: list[dict], audit: list[dict]) -> list[dict]:
    """Expose remaining own/opponent prior imbalance, rather than call it removed."""
    unique = {(r["match_unit"], r["team"]): r for r in rows}
    result = []
    for target in (True, False):
        rr = [r for r in unique.values() if (r["team"] == le.TARGET) == target]
        result.append({"arm": "target" if target else "peer", "team_matches": len(rr),
            "teams": sorted({r["team"] for r in rr}), "own_prior_mean": float(np.mean([r["own_prior"] for r in rr])) if rr else None,
            "opponent_prior_mean": float(np.mean([r["opponent_prior"] for r in rr])) if rr else None,
            "excluded_team_matches": sum(not r["eligible"] for r in audit if (r["team"] == le.TARGET) == target)})
    return result


def synthetic_audit(config: PeerConfig) -> list[dict]:
    """Known-DGP engineering check, never a calibration claim for football data."""
    rng = np.random.default_rng(config.simulation_seed)
    results = []
    for sparse in (False, True):
        covered = valid = 0
        for index in range(config.simulations):
            a, b = np.zeros((72, 6, 2)), np.zeros((72, 6, 2))
            for arr, ids, mean in ((a, np.arange(24), .55), (b, np.arange(24, 72), .50)):
                counts = rng.integers(20, 100, size=(len(ids), 6)).astype(float)
                if sparse:
                    counts[:, -1] *= rng.random(len(ids)) < .1
                values = mean + rng.normal(0, .08, (len(ids), 1)) + rng.normal(0, .03, (len(ids), 6))
                arr[ids, :, 1], arr[ids, :, 0] = counts, counts*values
            mask = ((a[:, :, 1] > 0).sum(axis=0) >= 3) & ((b[:, :, 1] > 0).sum(axis=0) >= 3)
            if not mask.any():
                continue
            w = np.ones(mask.sum())/mask.sum()
            samples = estimate(a[:, mask], b[:, mask], w, 1., rng.exponential(size=(config.simulation_draws, 72)))
            lo, hi = np.quantile(samples, [.025, .975])
            valid += int(np.isfinite(lo+hi))
            covered += int(lo <= .05 <= hi)
        results.append({"scenario": "sparse" if sparse else "complete", "datasets": config.simulations,
                        "valid": valid, "covered": covered, "empirical_coverage": covered/valid if valid else None,
                        "true_difference": .05, "nature": "synthetic_not_real_data_validation"})
    return results
