"""Synthetic safeguards for the additive, non-repairing clock audit."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from football_analytics import clock_audit as ca
from football_analytics.defensive_forces_skillcorner import load_skillcorner_phase2_game


def frame(n: int, t: float | None, period: int = 1) -> dict:
    """Construct a compact native-clock observation."""
    return {"frame": n, "seconds": t, "period": period}


@pytest.mark.parametrize("value,expected", [("00:00:02.40", 2.4), ("45:02.125", 2702.125),
                                            ("00:45:00.00", 2700.), (None, None), ("bad", None),
                                            ("00:00:60", None), ("-01:00", None), ("nan:00", None)])
def test_clock_parser_preserves_fraction_and_never_resets_period(value: object, expected: float | None) -> None:
    """No inferred offset may erase the distinction between raw time fields."""
    assert ca.seconds(value) == expected


def test_physical_onset_is_not_silently_relabelled_as_engagement() -> None:
    """A fixed real-world regression example remains a distinct semantic class."""
    event = {"event_id": "9_0", "period": 1, "frame_start": 56, "frame_physical_start": 34,
             "frame_end": 60, "time_start": "00:00:02.40", "time_end": "00:00:05.00"}
    result = ca.event_clock_check(event, ca.frame_lookup([frame(56, 4.6), frame(34, 2.4), frame(60, 5.)]))
    assert result["classification"] == "physical_start_only"
    assert result["engagement_delta_seconds"] == pytest.approx(2.2)
    assert result["physical_delta_seconds"] == 0
    assert result["end_matches"] is True
    assert result["automatic_correction"] is False


def test_missing_duplicate_and_wrong_period_frames_remain_unavailable() -> None:
    """Duplicate keys cannot be resolved by overwriting or nearest-time matching."""
    lookup = ca.frame_lookup([frame(1, .1), frame(1, .1), frame(2, .2, 2)])
    assert ca.resolve_frame(lookup, 1, 1)[1] == "duplicate_frame"
    assert ca.resolve_frame(lookup, 1, 2)[1] == "missing_same_period_frame"
    result = ca.event_clock_check({"period": 1, "frame_start": 1, "time_start": "00:00:00.1"}, lookup)
    assert result["classification"] == "unavailable"
    assert result["end_matches"] is None


def test_phase_interior_overlap_is_separate_from_shared_boundary() -> None:
    """Inclusive shared boundaries are not counted as interior conflicting intervals."""
    phases = [{"period": 1, "frame_start": 1, "frame_end": 3, "team_in_possession_id": 10},
              {"period": 1, "frame_start": 3, "frame_end": 5, "team_in_possession_id": 20},
              {"period": 1, "frame_start": 4, "frame_end": 5, "team_in_possession_id": 10}]
    result = ca.phase_checks(phases, [frame(i, i*.1) for i in range(1, 6)])
    assert result[1]["shared_team_change_boundary_rows"] == 1
    assert result[1]["conflicting_interior_rows"] == 0
    assert result[2]["conflicting_interior_rows"] == 2
    assert result[2]["status"] == "issues"


def test_missing_and_reversed_phase_intervals_are_retained() -> None:
    """A legacy single-row fallback is a counted failure, not a discarded record."""
    phases = [{"period": 1, "frame_start": 2, "frame_end": 9, "team_in_possession_id": 10},
              {"period": 1, "frame_start": 2, "frame_end": 1, "team_in_possession_id": 10}]
    result = ca.phase_checks(phases, [frame(1, .1), frame(2, .2)])
    assert len(result) == 2
    assert all(r["legacy_missing_end_collapse"] for r in result)
    assert "reversed_interval" in result[1]["issues"]


def test_native_gap_changes_index_horizon_and_insufficient_records_survive() -> None:
    """Native 10 Hz sampling is not a promise that every adjacent stored row is 0.1 s."""
    records = [frame(i, i*.1+(1 if i >= 10 else 0)) for i in range(35)]
    result = ca.timestamp_quality(records, "fixture")
    one = next(r for r in result if r["period"] == 1 and r["horizon_seconds"] == 1)
    assert one["incorrect_duration_pairs"] == 10
    assert one["maximum_horizon_error_seconds"] == pytest.approx(1)
    assert one["nonnative_time_steps"] == 1
    assert all(r["status"] == "insufficient" for r in result if r["period"] == 2)


def test_time_anomalies_are_counted_without_sorting_or_repair() -> None:
    """The raw sequence retains duplicate, reversed and missing times."""
    rows = ca.timestamp_quality([frame(1, .1), frame(1, .1), frame(2, .05), frame(3, None)], "raw")
    result = rows[0]
    assert result["invalid_timestamps"] == 1
    assert result["duplicate_frame_keys"] == 1
    assert result["nonincreasing_time_steps"] == 2


def test_state_diagnostics_expose_gaps_unknowns_and_half_continuation() -> None:
    """Compare old row-window behavior without replacing the published state function."""
    game = SimpleNamespace(period=np.array([1, 1, 1, 1, 2]), timestamp=np.array([0., .1, .2, 5., 0.]),
                           frame=np.arange(5), ball=np.full((5, 2), [50., 30.]), fps=10)
    possession = SimpleNamespace(team=np.array(["Home", "Away", None, "Away", "Away"], dtype=object),
                                  source=np.array(["provider_phase"]*5))
    rows = ca.state_checks(game, possession, {("Away", 1): 0., ("Home", 1): 105., ("Home", 2): 0.})
    assert sum(r["row_elapsed_disagreement"] for r in rows) == 1
    assert sum(r["known_after_unknown"] for r in rows) == 1
    assert sum(r["active_transition_from_previous_period"] for r in rows) == 1


def test_offball_denominator_product_and_missing_denominator() -> None:
    """Eligibility and conditional persistence must not be called marking accuracy."""
    result = ca.offball_denominators([{"match_id": "a", "frames": 100, "valid_frames": 50, "same_frames": 48},
                                      {"match_id": "b", "frames": 0, "valid_frames": 0, "same_frames": 0}])
    assert result[0]["same_over_all"] == pytest.approx(result[0]["eligible_over_all"]*result[0]["same_over_eligible"])
    assert result[0]["same_over_eligible"] == .96
    assert result[1]["status"] == "insufficient" and result[1]["same_over_eligible"] is None
    with pytest.raises(ValueError):
        ca.offball_denominators([{"match_id": "a", "frames": 100, "valid_frames": 50, "same_frames": 51}])


def test_grid_envelope_is_deterministic_and_retains_scope() -> None:
    """The empirical grid envelope does not assert a mathematical outer-test bound."""
    rows = [{"outer_test": "g1", "inner_validation": "g2", "inner_train": "g3", "lambda": x, "mse_m2": y}
            for x, y in ((.62, 4.), (.45, 3.96), (.75, 3.96))]
    envelope, profile = ca.inner_grid_envelope(rows)
    assert ca.inner_grid_envelope(rows[::-1]) == (envelope, profile)
    assert envelope[0]["best_lambda"] == .45
    assert envelope[0]["gain_percent"] == pytest.approx(100*(1-np.sqrt(.99)))
    assert "not_outer_upper_bound" in envelope[0]["scope"]


def test_exact_digest_detects_small_mutation() -> None:
    """Even a small feature change must fail the pipeline invariance audit."""
    a = np.array([1., 2.]); b = a.copy(); b[0] += 1e-12
    assert ca.digest_arrays({"a": a}) != ca.digest_arrays({"a": b})


def test_real_adapter_dynamic_clock_is_not_a_possession_input(tmp_path: Path) -> None:
    """Exercise the actual provider adapter with a synthetic, independently clocked event."""
    root = tmp_path/"42"; root.mkdir()
    metadata = {"home_team": {"id": 1}, "away_team": {"id": 2}, "players": [
        {"id": 1, "team_id": 1}, {"id": 2, "team_id": 2}]}
    (root/"42_match.json").write_text(json.dumps(metadata))
    (root/"42_tracking_extrapolated.jsonl").write_text("\n".join(json.dumps({"frame": i, "period": 1,
        "timestamp": f"00:00:00.{i}0", "player_data": [{"player_id": 1, "x": 0., "y": 0., "is_detected": True},
        {"player_id": 2, "x": 10., "y": 0., "is_detected": True}], "ball_data": {"x": 0., "y": 0.}}) for i in range(5)))
    pd.DataFrame([{"period": 1, "frame_start": 0, "frame_end": 4, "team_in_possession_id": 2}]).to_csv(root/"42_phases_of_play.csv", index=False)
    event_path = root/"42_dynamic_events.csv"
    pd.DataFrame([{"time_start": "00:00:00.2", "frame_start": 2, "lead_to_goal": False}]).to_csv(event_path, index=False)
    original = load_skillcorner_phase2_game(root)
    pd.DataFrame([{"time_start": "98:59:59", "frame_start": -999, "lead_to_goal": True}]).to_csv(event_path, index=False)
    mutated = load_skillcorner_phase2_game(root)
    assert not original[1].equals(mutated[1])
    np.testing.assert_array_equal(original[0].xy, mutated[0].xy)
    np.testing.assert_array_equal(original[3].team, mutated[3].team)
    np.testing.assert_array_equal(original[3].source, mutated[3].source)
    assert original[3].team.tolist() == ["Away"]*5
