"""Robustness utilities for strictly causal trajectory comparisons."""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from .defensive_forces_phase2 import Phase2Samples, PossessionResult


def paired_block_bootstrap_rmse(
    baseline_errors: Sequence[float],
    candidate_errors: Sequence[float],
    block_ids: Sequence[int],
    *,
    replicates: int = 2000,
    seed: int = 20260821,
) -> dict[str, float | int]:
    """Estimate paired RMSE-improvement intervals by resampling time blocks."""
    baseline = np.asarray(baseline_errors, dtype=float)
    candidate = np.asarray(candidate_errors, dtype=float)
    blocks = np.asarray(block_ids)
    if baseline.shape != candidate.shape or baseline.shape != blocks.shape:
        raise ValueError("errors and block_ids must share one-dimensional shape")
    valid = np.isfinite(baseline) & np.isfinite(candidate)
    baseline = baseline[valid]
    candidate = candidate[valid]
    blocks = blocks[valid]
    if baseline.size == 0:
        raise ValueError("No finite paired errors are available")
    unique, inverse = np.unique(blocks, return_inverse=True)
    baseline_sse = np.bincount(inverse, weights=baseline**2)
    candidate_sse = np.bincount(inverse, weights=candidate**2)
    counts = np.bincount(inverse).astype(float)
    point_baseline = float(np.sqrt(np.mean(baseline**2)))
    point_candidate = float(np.sqrt(np.mean(candidate**2)))
    point_delta = point_baseline - point_candidate
    rng = np.random.default_rng(seed)
    deltas = np.empty(replicates, dtype=float)
    relatives = np.empty(replicates, dtype=float)
    block_count = len(unique)
    for index in range(replicates):
        selected = rng.integers(0, block_count, size=block_count)
        denominator = float(np.sum(counts[selected]))
        baseline_rmse = float(np.sqrt(np.sum(baseline_sse[selected]) / denominator))
        candidate_rmse = float(np.sqrt(np.sum(candidate_sse[selected]) / denominator))
        deltas[index] = baseline_rmse - candidate_rmse
        relatives[index] = (
            (baseline_rmse - candidate_rmse) / baseline_rmse
            if baseline_rmse > 0 else np.nan
        )
    delta_low, delta_high = np.quantile(deltas, [0.025, 0.975])
    relative_low, relative_high = np.nanquantile(relatives, [0.025, 0.975])
    return {
        "sample_count": int(baseline.size),
        "block_count": int(block_count),
        "baseline_rmse": point_baseline,
        "candidate_rmse": point_candidate,
        "rmse_difference": point_delta,
        "relative_improvement": (
            point_delta / point_baseline if point_baseline > 0 else np.nan
        ),
        "rmse_difference_ci_low": float(delta_low),
        "rmse_difference_ci_high": float(delta_high),
        "relative_improvement_ci_low": float(relative_low),
        "relative_improvement_ci_high": float(relative_high),
        "bootstrap_probability_improvement": float(np.mean(deltas > 0)),
        "bootstrap_replicates": int(replicates),
    }


def time_block_ids(
    timestamps: Sequence[float],
    frame_indices: Sequence[int],
    block_seconds: float,
    periods: Sequence[int] | None = None,
) -> np.ndarray:
    """Map samples to period-safe non-overlapping native-time blocks."""
    times = np.asarray(timestamps, dtype=float)
    frames = np.asarray(frame_indices, dtype=int)
    if block_seconds <= 0:
        raise ValueError("block_seconds must be positive")
    if np.any(frames < 0) or np.any(frames >= len(times)):
        raise ValueError("frame_indices are outside the timestamp array")
    finite = np.nan_to_num(times[frames], nan=0.0)
    within_period = np.floor(finite / block_seconds).astype(np.int64)
    if periods is None:
        return within_period
    period_values = np.asarray(periods, dtype=int)
    if period_values.shape != times.shape:
        raise ValueError("periods must align with timestamps")
    return period_values[frames].astype(np.int64) * 1_000_000 + within_period


def shift_possession_labels(
    possession: PossessionResult,
    shift_frames: int,
) -> PossessionResult:
    """Shift event-derived labels later for a controlled alignment degradation."""
    if shift_frames < 0:
        raise ValueError("shift_frames cannot be negative")
    if shift_frames == 0:
        return possession
    team = np.full(possession.team.shape, None, dtype=object)
    source = np.full(possession.source.shape, "alignment_shift_unavailable", dtype=object)
    if shift_frames < len(team):
        team[shift_frames:] = possession.team[:-shift_frames]
        source[shift_frames:] = possession.source[:-shift_frames]
    return PossessionResult(
        team=team,
        source=source,
        audit={
            **possession.audit,
            "controlled_alignment_shift_frames": int(shift_frames),
            "original_labels_preserved_elsewhere": True,
        },
    )


def match_sample_keys(
    reference: Phase2Samples,
    candidate: Phase2Samples,
) -> tuple[np.ndarray, np.ndarray]:
    """Return stable row indices for shared frame-player prediction samples."""
    candidate_lookup = {
        (int(frame), int(player)): index
        for index, (frame, player) in enumerate(
            zip(candidate.frame_indices, candidate.player_indices)
        )
    }
    reference_rows: list[int] = []
    candidate_rows: list[int] = []
    for index, key in enumerate(zip(reference.frame_indices, reference.player_indices)):
        matched = candidate_lookup.get((int(key[0]), int(key[1])))
        if matched is not None:
            reference_rows.append(index)
            candidate_rows.append(matched)
    return np.asarray(reference_rows, dtype=int), np.asarray(candidate_rows, dtype=int)


def summarize_alignment_strata(
    sample_frames: Sequence[int],
    baseline_errors: Sequence[float],
    candidate_errors: Sequence[float],
    event_rows: Iterable[Mapping[str, Any]],
    *,
    maximum_gap_frames: int,
) -> list[dict[str, Any]]:
    """Compare paired prediction errors near audited provider event frames."""
    rows = [
        row for row in event_rows
        if row.get("documented_frame") is not None
        and row.get("is_matched_applicable")
    ]
    if not rows:
        return []
    rows.sort(key=lambda row: (int(row["documented_frame"]), int(row.get("event_order", 0))))
    event_frames = np.asarray([int(row["documented_frame"]) for row in rows], dtype=int)
    sample_frames_array = np.asarray(sample_frames, dtype=int)
    baseline = np.asarray(baseline_errors, dtype=float)
    candidate = np.asarray(candidate_errors, dtype=float)
    if not (
        sample_frames_array.shape == baseline.shape == candidate.shape
        and sample_frames_array.ndim == 1
    ):
        raise ValueError("sample frames and errors must share one-dimensional shape")
    strata: dict[tuple[str, str], list[int]] = {}
    for sample_index, frame in enumerate(sample_frames_array):
        insertion = int(np.searchsorted(event_frames, frame, side="left"))
        choices = [value for value in (insertion - 1, insertion) if 0 <= value < len(rows)]
        if not choices:
            continue
        nearest = min(choices, key=lambda value: abs(int(event_frames[value]) - int(frame)))
        if abs(int(event_frames[nearest]) - int(frame)) > maximum_gap_frames:
            continue
        event = rows[nearest]
        key = (
            str(event.get("alignment_status") or "unavailable"),
            str(event.get("event_type") or "unknown"),
        )
        strata.setdefault(key, []).append(sample_index)
    output: list[dict[str, Any]] = []
    for (status, event_type), indices in sorted(strata.items()):
        selected = np.asarray(indices, dtype=int)
        base_rmse = float(np.sqrt(np.mean(baseline[selected] ** 2)))
        candidate_rmse = float(np.sqrt(np.mean(candidate[selected] ** 2)))
        output.append({
            "alignment_status": status,
            "event_type": event_type,
            "sample_count": int(selected.size),
            "constant_velocity_rmse": base_rmse,
            "phase2_causal_rmse": candidate_rmse,
            "relative_improvement": (
                (base_rmse - candidate_rmse) / base_rmse if base_rmse > 0 else None
            ),
        })
    return output
