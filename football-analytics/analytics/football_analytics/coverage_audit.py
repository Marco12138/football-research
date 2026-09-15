"""Descriptive coverage checks; finite coordinates do not establish detection."""

from __future__ import annotations

from typing import Any

import numpy as np

SCHEMA_VERSION = "coverage-audit-v2"
MIN_CORRELATION_PAIRS = 32


def average_ranks(values: np.ndarray) -> np.ndarray:
    """Return one-based average ranks without imposing an order on ties."""
    values = np.asarray(values, dtype=float)
    if values.ndim != 1 or not np.isfinite(values).all():
        raise ValueError("Ranking requires a finite one-dimensional array")
    if not values.size:
        return np.empty(0, dtype=float)
    order = np.argsort(values, kind="stable")
    sorted_values = values[order]
    starts = np.r_[0, np.flatnonzero(sorted_values[1:] != sorted_values[:-1]) + 1]
    ends = np.r_[starts[1:], len(values)]
    ranks = np.empty(len(values), dtype=float)
    ranks[order] = np.repeat((starts + ends + 1) / 2.0, ends - starts)
    return ranks


def spearman_diagnostic(
    left: np.ndarray, right: np.ndarray, *, min_pairs: int = MIN_CORRELATION_PAIRS
) -> dict[str, Any]:
    """Return tie-aware rho and undefined states, without p-values or gates."""
    left, right = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if left.ndim != 1 or left.shape != right.shape:
        raise ValueError("Correlation inputs must be equally sized vectors")
    if min_pairs < 2:
        raise ValueError("min_pairs must be at least two")
    valid = np.isfinite(left) & np.isfinite(right)
    result: dict[str, Any] = {
        "rho": None, "pairs": int(valid.sum()), "status": "insufficient_pairs"
    }
    if valid.sum() < min_pairs:
        return result
    a, b = average_ranks(left[valid]), average_ranks(right[valid])
    a -= a.mean()
    b -= b.mean()
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator == 0:
        return {**result, "status": "constant_input"}
    return {**result, "rho": float(np.clip(a @ b / denominator, -1.0, 1.0)), "status": "ok"}


def _counts_summary(counts: np.ndarray) -> dict[str, Any]:
    """Summarize counts with a stated denominator, including empty cohorts."""
    if not counts.size:
        return {"frames": 0, "mean": None, "median": None, "p05": None, "histogram": {}}
    unique, frequency = np.unique(counts, return_counts=True)
    return {
        "frames": int(len(counts)), "mean": float(counts.mean()),
        "median": float(np.median(counts)), "p05": float(np.quantile(counts, 0.05)),
        "histogram": {str(int(k)): int(v) for k, v in zip(unique, frequency)},
    }


def _team_summary(mask: np.ndarray, teams: np.ndarray, selected: np.ndarray) -> dict[str, Any]:
    """Report signed and absolute team gaps without cancellation across frames."""
    names = sorted(set(teams.tolist()))
    if len(names) != 2 or any(name in ("Unknown", "", "None") for name in names):
        return {"status": "unknown_team_mapping", "frames": int(selected.sum())}
    if not selected.any():
        return {"status": "no_available_frames", "frames": 0}
    counts = {name: mask[selected][:, teams == name].sum(axis=1) for name in names}
    gap = counts[names[0]].astype(float) - counts[names[1]]
    return {
        "status": "ok", "frames": int(selected.sum()), "team_order": names,
        "per_team_mean": {name: float(value.mean()) for name, value in counts.items()},
        "signed_mean_gap": float(gap.mean()), "absolute_mean_gap": float(abs(gap.mean())),
        "mean_absolute_frame_gap": float(np.abs(gap).mean()),
        "p95_absolute_frame_gap": float(np.quantile(np.abs(gap), 0.95)),
    }


def audit_game(
    game: Any, match_id: str, source: str, *,
    pitch_length: float = 105.0, pitch_width: float = 68.0,
    min_pairs: int = MIN_CORRELATION_PAIRS,
) -> dict[str, Any]:
    """Audit tracking without prediction fitting or match admission.

    Available-frame summaries exclude only frames with no finite player XY.
    Correlations additionally require finite ball XY. These descriptive cohorts
    are not model anchors and never depend on outcomes or prediction residuals.
    """
    xy, ball = np.asarray(game.xy, dtype=float), np.asarray(game.ball, dtype=float)
    teams = np.asarray(game.teams, dtype=str)
    if xy.ndim != 3 or xy.shape[2] != 2 or ball.shape != (len(xy), 2):
        raise ValueError("Expected player XY [frames, players, 2] and ball XY [frames, 2]")
    if len(game.frame) != len(xy) or teams.shape != (xy.shape[1],):
        raise ValueError("Frame or team dimensions do not match player coordinates")
    if len(game.player_ids) != xy.shape[1] or len(set(game.player_ids)) != xy.shape[1]:
        raise ValueError("Player identifiers must be unique and match the roster dimension")
    if not np.isfinite([pitch_length, pitch_width]).all() or min(pitch_length, pitch_width) <= 0:
        raise ValueError("Pitch dimensions must be finite and positive")
    if min_pairs < 2:
        raise ValueError("min_pairs must be at least two")
    finite = np.isfinite(xy).all(axis=2)
    finite_count = finite.sum(axis=1)
    player_cohort = finite_count > 0
    ball_finite = np.isfinite(ball).all(axis=1)
    joint_cohort = player_cohort & ball_finite
    mask = getattr(game, "observed_mask", None)
    if mask is not None:
        mask = np.asarray(mask)
        if mask.shape != finite.shape or mask.dtype != np.dtype(bool):
            raise ValueError("Provider detection mask must be boolean and match player XY")
    detected = finite & mask if mask is not None else None
    limitations = [
        "Coverage is descriptive; a small correlation does not establish random missingness.",
        "No admission decision or prediction error is computed by this audit.",
        "Roster includes substitutes; active-player and full-team coverage are unknown.",
        "Provider detection is not error-free ground truth; smoothing settings are not audited.",
        "Correlations condition on available player and ball coordinates, not all match time.",
        "Ball coordinate availability does not establish provider detection of the ball.",
    ]
    if mask is None:
        limitations.append("Provider detection flags are unavailable, not all-observed.")
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION, "source": source, "match_id": str(match_id),
        "frames": int(len(xy)), "fps": float(game.fps),
        "roster_players_including_substitutes": int(xy.shape[1]),
        "on_pitch_expected_count": None, "on_pitch_expected_status": "unavailable",
        "parameters": {"pitch_length": pitch_length, "pitch_width": pitch_width, "min_pairs": min_pairs},
        "observation_status": "provider_reported" if mask is not None else "unavailable",
        "cohorts": {
            "all_loaded_frames": int(len(xy)),
            "player_coordinates_available": int(player_cohort.sum()),
            "no_player_coordinates": int((~player_cohort).sum()),
            "player_and_ball_coordinates_available": int(joint_cohort.sum()),
            "ball_coordinates_available": int(ball_finite.sum()),
        },
        "coverage_available": {
            "all_frames": _counts_summary(finite_count),
            "available_frames": _counts_summary(finite_count[player_cohort]),
        },
        "coverage_detected": {"status": "unavailable", "detected_share_of_finite": None},
        "team_available_counts": _team_summary(finite, teams, player_cohort),
        "team_detected_counts": {"status": "unavailable"},
        "missingness_associations": {
            "status": "unavailable", "count_basis": "provider_detected_with_finite_xy",
            "cohort": "player_and_ball_coordinates_available",
        },
        "admission": {"status": "not_evaluated", "reason": "Requires a separately frozen valid protocol"},
        "limitations": limitations,
    }
    if detected is None:
        return report
    counts = detected.sum(axis=1)
    report["coverage_detected"] = {
        "status": "provider_reported", "all_frames": _counts_summary(counts),
        "available_frames": _counts_summary(counts[player_cohort]),
        "detected_share_of_finite": float(detected.sum() / finite.sum()) if finite.any() else None,
        "flagged_detected_without_finite_xy": int((mask & ~finite).sum()),
    }
    report["team_detected_counts"] = _team_summary(detected, teams, player_cohort)
    selected_ball = ball[joint_cohort]
    nearest_goal = np.minimum(
        np.hypot(selected_ball[:, 0], selected_ball[:, 1] - pitch_width / 2),
        np.hypot(selected_ball[:, 0] - pitch_length, selected_ball[:, 1] - pitch_width / 2),
    )
    report["missingness_associations"].update({
        "status": "computed",
        "count_vs_ball_to_nearest_goal": spearman_diagnostic(counts[joint_cohort], nearest_goal, min_pairs=min_pairs),
        "count_vs_ball_distance_from_centre_x": spearman_diagnostic(
            counts[joint_cohort], np.abs(selected_ball[:, 0] - pitch_length / 2), min_pairs=min_pairs
        ),
    })
    return report
