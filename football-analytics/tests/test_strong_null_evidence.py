"""Tests for the compact strong-null research payload."""

from __future__ import annotations

import json
from pathlib import Path

from football_analytics.strong_null_evidence import build_public_evidence


def test_public_evidence_is_compact_strict_json() -> None:
    """Generated evidence must be browser-safe and omit row-level predictions."""
    output = Path(__file__).resolve().parents[1] / "outputs" / "strong_kinematic_null"
    payload = build_public_evidence(output)
    encoded = json.dumps(payload, allow_nan=False)
    assert len(encoded) < 500_000
    assert payload["sources"]["Metrica"]["positive_folds"] == 3
    assert payload["sources"]["SkillCorner"]["positive_folds"] == 10
    assert payload["strict_primary_gate_passed"] is False
    assert payload["single_factor_comparison"]
