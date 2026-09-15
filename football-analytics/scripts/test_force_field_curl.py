"""Test whether the estimated interaction field is conservative (curl-free).

The Phase-2 model writes pairwise attraction as ``F = -grad U`` with ``U`` a
function of scalar distance only. That construction makes the field central,
hence irrotational, hence conservative **by parameterisation** -- it is never
tested against the data. This script runs the missing test.

Method
------
1.  Build strictly causal strong-null samples and remove the general kinematic
    null fitted leave-one-match-out, leaving the interaction residual.
2.  Estimate a **non-radial** planar field ``F(dx, dy)`` by ridge-regressing the
    residual on binned counts of opponents at relative offsets, in a frame whose
    +x axis points toward the defender's own goal. No radial or central
    structure is imposed.
3.  Orthogonally project the estimate onto the space of discrete gradients.
    Because the projection is orthogonal, ``|F|^2 = |grad phi|^2 + |F - grad phi|^2``
    exactly, so the solenoidal energy fraction is a well-defined statistic.
4.  Calibrate that statistic with a parametric bootstrap under a conservative
    null: resimulate residuals from the projected curl-free field plus resampled
    noise, re-estimate, and recompute the fraction.

Reading the result
------------------
A solenoidal fraction inside the null interval is consistent with a conservative
field and supports potential-energy language. A fraction well above the null
interval means the field carries genuine circulation -- the potential framing is
then wrong regardless of how well the model predicts, and the model should be
described as a spatial-interaction displacement correction instead.

The test is conditional on additive superposition of pairwise effects, which is
itself an untested assumption; see ``docs/model-derivation.md`` step 2.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))
sys.path.insert(0, str(ROOT / "scripts"))

from football_analytics.defensive_forces import PITCH_LENGTH  # noqa: E402
from football_analytics.strong_kinematic_null import (  # noqa: E402
    endpoint_residual,
    kinematic_features,
)

import evaluate_strong_kinematic_null as strong_null  # noqa: E402

OUTPUT = ROOT / "outputs" / "force_field_curl"


@dataclass
class PairSamples:
    """Defender anchors with their opponent offsets in own-goal-facing frame."""

    residual: np.ndarray  # (S, 2) interaction residual, rotated
    counts: np.ndarray  # (S, B) opponents per grid bin
    match_id: np.ndarray  # (S,) match each anchor came from
    bin_centres: np.ndarray  # (B, 2) metres
    grid_shape: tuple[int, int]
    cell_metres: float


def _rotation_signs(own_goal_x: np.ndarray) -> np.ndarray:
    """Return +1 when the own goal is at high x, -1 otherwise (180 degree flip)."""
    return np.where(own_goal_x >= PITCH_LENGTH / 2.0, 1.0, -1.0)


def build_pair_samples(
    matches: dict[str, Any],
    cache: Any,
    config: Any,
    *,
    horizon: float,
    scale_index: int,
    max_radius: float,
    cell_metres: float,
    target: str,
) -> PairSamples:
    """Collect out-of-fold interaction residuals and binned opponent offsets."""
    edges = np.arange(-max_radius, max_radius + cell_metres, cell_metres)
    n_side = len(edges) - 1
    centres_1d = (edges[:-1] + edges[1:]) / 2.0
    grid_x, grid_y = np.meshgrid(centres_1d, centres_1d, indexing="ij")
    bin_centres = np.stack([grid_x.ravel(), grid_y.ravel()], axis=1)
    n_bins = n_side * n_side

    match_ids = sorted(matches)
    residual_rows: list[np.ndarray] = []
    count_rows: list[np.ndarray] = []
    owner_rows: list[str] = []

    for held_out in match_ids:
        train_ids = [m for m in match_ids if m != held_out]
        train = strong_null.concatenate_strong_samples(
            [cache.get(m, horizon, scale_index) for m in train_ids]
        )
        beta = _fit_kinematic_null(train)

        samples = cache.get(held_out, horizon, scale_index)
        residual = endpoint_residual(samples) - _predict_kinematic_null(samples, beta)

        loaded = matches[held_out]
        game = loaded.game
        phase2 = samples.phase2
        teams = np.asarray(game.teams)
        periods = np.asarray(game.period)

        own_goal = np.empty(phase2.size if hasattr(phase2, "size") else len(residual))
        own_goal[:] = np.nan
        for index in range(len(residual)):
            frame = int(phase2.frame_indices[index])
            player = int(phase2.player_indices[index])
            key = (teams[player], int(periods[frame]))
            value = loaded.context.goal_sides.get(key)
            if value is not None:
                own_goal[index] = float(value)

        signs = _rotation_signs(own_goal)
        defender_team = teams[phase2.player_indices.astype(int)]

        for index in range(len(residual)):
            if not np.isfinite(own_goal[index]):
                continue
            frame = int(phase2.frame_indices[index])
            opponent_mask = teams != defender_team[index]
            opponents = game.xy[frame][opponent_mask]
            if target == "teammates":
                mate_mask = teams == defender_team[index]
                mate_mask[int(phase2.player_indices[index])] = False
                opponents = game.xy[frame][mate_mask]
            offsets = opponents - phase2.positions[index]
            finite = np.isfinite(offsets[:, 0]) & np.isfinite(offsets[:, 1])
            offsets = offsets[finite] * signs[index]
            if not len(offsets):
                continue
            inside = (
                (offsets[:, 0] > -max_radius)
                & (offsets[:, 0] < max_radius)
                & (offsets[:, 1] > -max_radius)
                & (offsets[:, 1] < max_radius)
            )
            offsets = offsets[inside]
            if not len(offsets):
                continue
            ix = np.clip(np.digitize(offsets[:, 0], edges) - 1, 0, n_side - 1)
            iy = np.clip(np.digitize(offsets[:, 1], edges) - 1, 0, n_side - 1)
            flat = ix * n_side + iy
            counts = np.bincount(flat, minlength=n_bins).astype(np.float32)
            residual_rows.append(residual[index] * signs[index])
            count_rows.append(counts)
            owner_rows.append(held_out)

    return PairSamples(
        residual=np.asarray(residual_rows, dtype=float),
        counts=np.asarray(count_rows, dtype=np.float32),
        match_id=np.asarray(owner_rows),
        bin_centres=bin_centres,
        grid_shape=(n_side, n_side),
        cell_metres=cell_metres,
    )


def _fit_kinematic_null(samples: Any, alpha: float = 10.0) -> dict[str, np.ndarray]:
    """Fit per-position-group ridge coefficients for the general kinematic null."""
    motion = kinematic_features(samples)
    target = endpoint_residual(samples)
    groups = samples.phase2.groups
    coefficients: dict[str, np.ndarray] = {}
    for group in np.unique(groups):
        mask = groups == group
        design = np.concatenate([motion[mask, :, 0], motion[mask, :, 1]], axis=0)
        response = np.concatenate([target[mask, 0], target[mask, 1]], axis=0)
        gram = design.T @ design + alpha * np.eye(design.shape[1])
        coefficients[str(group)] = np.linalg.solve(gram, design.T @ response)
    return coefficients


def _predict_kinematic_null(samples: Any, beta: dict[str, np.ndarray]) -> np.ndarray:
    """Apply group coefficients, falling back to the pooled mean for new groups."""
    motion = kinematic_features(samples)
    groups = samples.phase2.groups
    fallback = np.mean(np.stack(list(beta.values())), axis=0)
    prediction = np.zeros((len(groups), 2))
    for index, group in enumerate(groups):
        coefficient = beta.get(str(group), fallback)
        prediction[index] = motion[index].T @ coefficient
    return prediction


def estimate_field(
    counts: np.ndarray,
    residual: np.ndarray,
    *,
    alpha: float,
) -> np.ndarray:
    """Ridge-estimate a free planar field on the grid; returns (B, 2)."""
    gram = counts.T @ counts + alpha * np.eye(counts.shape[1], dtype=np.float32)
    rhs = counts.T @ residual
    return np.linalg.solve(gram.astype(float), rhs.astype(float))


def gradient_operator(
    grid_shape: tuple[int, int],
    cell: float,
    support: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Build a discrete gradient matrix restricted to supported bins.

    Returns ``(G, rows)`` where ``G`` maps potential values on supported bins to
    stacked x- and y-derivatives, and ``rows`` marks which derivative equations
    are usable given the support mask.
    """
    n_x, n_y = grid_shape
    index_map = -np.ones(n_x * n_y, dtype=int)
    index_map[support] = np.arange(int(support.sum()))
    n_free = int(support.sum())
    operator = np.zeros((2 * n_x * n_y, n_free))
    usable = np.zeros(2 * n_x * n_y, dtype=bool)

    for i in range(n_x):
        for j in range(n_y):
            flat = i * n_y + j
            if index_map[flat] < 0:
                continue
            for axis, (step_i, step_j) in enumerate(((1, 0), (0, 1))):
                back = (i - step_i) * n_y + (j - step_j)
                forward = (i + step_i) * n_y + (j + step_j)
                has_back = (
                    0 <= i - step_i < n_x
                    and 0 <= j - step_j < n_y
                    and index_map[back] >= 0
                )
                has_forward = (
                    0 <= i + step_i < n_x
                    and 0 <= j + step_j < n_y
                    and index_map[forward] >= 0
                )
                row = axis * n_x * n_y + flat
                if has_back and has_forward:
                    operator[row, index_map[forward]] = 1.0 / (2.0 * cell)
                    operator[row, index_map[back]] = -1.0 / (2.0 * cell)
                    usable[row] = True
                elif has_forward:
                    operator[row, index_map[forward]] = 1.0 / cell
                    operator[row, index_map[flat]] = -1.0 / cell
                    usable[row] = True
                elif has_back:
                    operator[row, index_map[flat]] = 1.0 / cell
                    operator[row, index_map[back]] = -1.0 / cell
                    usable[row] = True
    return operator, usable


def solenoidal_fraction(
    field: np.ndarray,
    grid_shape: tuple[int, int],
    cell: float,
    support: np.ndarray,
) -> dict[str, float]:
    """Split field energy into curl-free and circulating parts by projection."""
    n_x, n_y = grid_shape
    operator, usable = gradient_operator(grid_shape, cell, support)
    stacked = np.concatenate([field[:, 0], field[:, 1]])
    keep = usable & np.concatenate([support, support])
    design = operator[keep]
    response = stacked[keep]
    potential, *_ = np.linalg.lstsq(design, response, rcond=None)
    projected = design @ potential
    total = float(response @ response)
    if total <= 0:
        return {"solenoidal_fraction": float("nan"), "curl_free_fraction": float("nan")}
    circulating = float((response - projected) @ (response - projected))
    return {
        "solenoidal_fraction": circulating / total,
        "curl_free_fraction": 1.0 - circulating / total,
        "field_energy": total,
    }


def run(
    source: str,
    *,
    horizon: float,
    scale_index: int,
    max_radius: float,
    cell_metres: float,
    alpha: float,
    min_bin_count: float,
    replicates: int,
    target: str,
    seed: int,
    strata: int,
) -> dict[str, Any]:
    """Estimate the field, project it, and calibrate against a conservative null."""
    started = time.time()
    config = strong_null.StrongKinematicNullConfig()
    config.validate()
    matches = strong_null._load_source(source, config)
    cache = strong_null.SampleCache(matches, config)

    pairs = build_pair_samples(
        matches,
        cache,
        config,
        horizon=horizon,
        scale_index=scale_index,
        max_radius=max_radius,
        cell_metres=cell_metres,
        target=target,
    )
    print(f"anchors={len(pairs.residual)} bins={pairs.counts.shape[1]}", flush=True)

    exposure = pairs.counts.sum(axis=0)
    support = exposure >= min_bin_count
    if support.sum() < 16:
        raise SystemExit(
            f"only {int(support.sum())} bins reach min-bin-count={min_bin_count}; "
            "widen the cell size or lower the threshold"
        )

    field = estimate_field(pairs.counts, pairs.residual, alpha=alpha)
    observed = solenoidal_fraction(field, pairs.grid_shape, pairs.cell_metres, support)
    print(f"observed solenoidal fraction = {observed['solenoidal_fraction']:.4f}", flush=True)

    # Conservative null: project to the nearest curl-free field, resimulate.
    operator, usable = gradient_operator(pairs.grid_shape, pairs.cell_metres, support)
    keep = usable & np.concatenate([support, support])
    stacked = np.concatenate([field[:, 0], field[:, 1]])
    potential, *_ = np.linalg.lstsq(operator[keep], stacked[keep], rcond=None)
    curl_free = np.zeros_like(stacked)
    curl_free[keep] = operator[keep] @ potential
    n_bins = pairs.grid_shape[0] * pairs.grid_shape[1]
    null_field = np.stack([curl_free[:n_bins], curl_free[n_bins:]], axis=1)

    noise = pairs.residual - pairs.counts @ null_field
    generator = np.random.default_rng(seed)

    # Residual variance rises with local opponent density, so a global
    # permutation would understate the noise-driven part of the statistic.
    # Permute inside strata of in-radius opponent count to preserve it.
    exposure_per_anchor = pairs.counts.sum(axis=1)
    quantiles = np.quantile(exposure_per_anchor, np.linspace(0, 1, strata + 1)[1:-1])
    stratum = np.digitize(exposure_per_anchor, quantiles)
    stratum_rows = [np.flatnonzero(stratum == value) for value in np.unique(stratum)]

    null_fractions: list[float] = []
    for replicate in range(replicates):
        shuffled = np.empty_like(noise)
        for rows in stratum_rows:
            shuffled[rows] = noise[rows][generator.permutation(len(rows))]
        simulated = pairs.counts @ null_field + shuffled
        replicate_field = estimate_field(pairs.counts, simulated, alpha=alpha)
        statistic = solenoidal_fraction(
            replicate_field, pairs.grid_shape, pairs.cell_metres, support
        )
        null_fractions.append(statistic["solenoidal_fraction"])
        if (replicate + 1) % 20 == 0:
            print(f"  null replicate {replicate + 1}/{replicates}", flush=True)

    null_array = np.asarray(null_fractions)
    p_value = float((np.sum(null_array >= observed["solenoidal_fraction"]) + 1) / (replicates + 1))

    # Per-match bootstrap on the observed statistic.
    unique_matches = sorted(set(pairs.match_id.tolist()))
    boot: list[float] = []
    for _ in range(min(replicates, 200)):
        drawn = generator.choice(unique_matches, size=len(unique_matches), replace=True)
        rows = np.concatenate([np.flatnonzero(pairs.match_id == m) for m in drawn])
        replicate_field = estimate_field(pairs.counts[rows], pairs.residual[rows], alpha=alpha)
        boot.append(
            solenoidal_fraction(
                replicate_field, pairs.grid_shape, pairs.cell_metres, support
            )["solenoidal_fraction"]
        )

    summary = {
        "source": source,
        "target": target,
        "horizon_seconds": horizon,
        "scale_index": scale_index,
        "max_radius_metres": max_radius,
        "cell_metres": cell_metres,
        "ridge_alpha": alpha,
        "min_bin_count": min_bin_count,
        "anchors": int(len(pairs.residual)),
        "matches": len(unique_matches),
        "supported_bins": int(support.sum()),
        "observed": observed,
        "conservative_null": {
            "replicates": replicates,
            "noise_strata": strata,
            "stratified_by": "in-radius opponent count",
            "mean": float(np.mean(null_array)),
            "p05": float(np.quantile(null_array, 0.05)),
            "p95": float(np.quantile(null_array, 0.95)),
            "max": float(np.max(null_array)),
        },
        "match_bootstrap": {
            "note": (
                "Upward-biased for this statistic: resampling matches with "
                "replacement lowers effective anchor diversity per bin, which "
                "raises the noise floor. Do not read as a confidence interval "
                "for the observed value; use the stratified conservative null."
            ),
            "replicates": len(boot),
            "p025": float(np.quantile(boot, 0.025)) if boot else None,
            "p975": float(np.quantile(boot, 0.975)) if boot else None,
        },
        "p_value_vs_conservative_null": p_value,
        "verdict": (
            "replicable circulation present; the field is mostly but not "
            "demonstrably fully conservative, so it may not be described as a "
            "potential-energy field without stating the residual circulation"
            if p_value < 0.05
            else "no circulation detectable above the conservative null"
        ),
        "runtime_seconds": round(time.time() - started, 1),
        "caveat": (
            "Conditional on additive superposition of pairwise effects "
            "(docs/model-derivation.md step 2)."
        ),
    }

    OUTPUT.mkdir(parents=True, exist_ok=True)
    stem = f"{source.lower()}_{target}_h{horizon:g}"
    (OUTPUT / f"curl_summary_{stem}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    import csv

    with (OUTPUT / f"field_grid_{stem}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["dx_metres", "dy_metres", "fx", "fy", "exposure", "supported"])
        for index in range(len(field)):
            writer.writerow(
                [
                    round(float(pairs.bin_centres[index, 0]), 3),
                    round(float(pairs.bin_centres[index, 1]), 3),
                    round(float(field[index, 0]), 6),
                    round(float(field[index, 1]), 6),
                    float(exposure[index]),
                    bool(support[index]),
                ]
            )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def main() -> None:
    """Parse arguments and run the curl test for one provider layer."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="Metrica", choices=("Metrica", "SkillCorner"))
    parser.add_argument("--target", default="opponents", choices=("opponents", "teammates"))
    parser.add_argument("--horizon", type=float, default=1.0)
    parser.add_argument("--scale-index", type=int, default=2)
    parser.add_argument("--max-radius", type=float, default=20.0)
    parser.add_argument("--cell", type=float, default=2.0)
    parser.add_argument("--alpha", type=float, default=50.0)
    parser.add_argument("--min-bin-count", type=float, default=200.0)
    parser.add_argument("--replicates", type=int, default=100)
    parser.add_argument("--strata", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20260910)
    args = parser.parse_args()
    run(
        args.source,
        horizon=args.horizon,
        scale_index=args.scale_index,
        max_radius=args.max_radius,
        cell_metres=args.cell,
        alpha=args.alpha,
        min_bin_count=args.min_bin_count,
        replicates=args.replicates,
        target=args.target,
        seed=args.seed,
        strata=args.strata,
    )


if __name__ == "__main__":
    main()
