"""Tests for causal robustness and controlled degradation utilities."""

from __future__ import annotations

import numpy as np

from football_analytics.causal_validation import (
    paired_block_bootstrap_rmse,
    shift_possession_labels,
    summarize_alignment_strata,
)
from football_analytics.defensive_forces_phase2 import PossessionResult


def test_paired_block_bootstrap_is_deterministic_and_paired() -> None:
    """Identical inputs should produce a zero-width zero-effect interval."""
    errors = np.asarray([0.2, 0.4, 0.6, 0.8])
    result = paired_block_bootstrap_rmse(
        errors, errors, [0, 0, 1, 1], replicates=300, seed=7
    )
    assert result["rmse_difference"] == 0
    assert result["rmse_difference_ci_low"] == 0
    assert result["rmse_difference_ci_high"] == 0


def test_shift_possession_labels_never_uses_future_labels() -> None:
    """A positive degradation shift must leave the leading edge unknown."""
    source = PossessionResult(
        team=np.asarray(["Home", "Away", "Home"], dtype=object),
        source=np.asarray(["event", "event", "event"], dtype=object),
        audit={},
    )
    shifted = shift_possession_labels(source, 1)
    assert shifted.team.tolist() == [None, "Home", "Away"]
    assert shifted.source[0] == "alignment_shift_unavailable"


def test_alignment_strata_keep_event_types_separate() -> None:
    """Alignment summaries must not pool different provider event semantics."""
    rows = summarize_alignment_strata(
        [100, 200],
        [1.0, 2.0],
        [0.8, 1.9],
        [
            {"documented_frame": 100, "is_matched_applicable": True, "alignment_status": "verified", "event_type": "PASS"},
            {"documented_frame": 200, "is_matched_applicable": True, "alignment_status": "uncertain", "event_type": "CARRY"},
        ],
        maximum_gap_frames=2,
    )
    assert {(row["alignment_status"], row["event_type"]) for row in rows} == {
        ("verified", "PASS"), ("uncertain", "CARRY")
    }
