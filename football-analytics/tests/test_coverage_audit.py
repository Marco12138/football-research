"""Coverage regression tests use synthetic data, not evidence of model validity."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from football_analytics.coverage_audit import audit_game, average_ranks, spearman_diagnostic
from scripts.audit_tracking_coverage import summary_row, write_reports


def _game(frames: int = 40, *, detected: bool = True) -> SimpleNamespace:
    """Build four players and a varying ball position on a metric pitch."""
    return SimpleNamespace(
        xy=np.full((frames, 4, 2), 20.0),
        ball=np.column_stack((np.linspace(5, 45, frames), np.full(frames, 34.0))),
        teams=["Home", "Home", "Away", "Away"],
        player_ids=["h1", "h2", "a1", "a2"],
        frame=np.arange(frames), fps=10.0,
        observed_mask=np.ones((frames, 4), dtype=bool) if detected else None,
    )


def test_average_ranks_preserve_ties() -> None:
    """Repeated values receive the mean of their occupied ranks."""
    np.testing.assert_array_equal(average_ranks(np.array([3, 1, 1, 2])), [4, 1.5, 1.5, 3])


@pytest.mark.parametrize("constant_side", ["left", "right", "both"])
def test_constant_counts_are_undefined(constant_side: str) -> None:
    """A constant count cannot create arbitrary correlation from tie ordering."""
    a, b = np.arange(40.0), np.arange(40.0)
    if constant_side in ("left", "both"):
        a[:] = 22
    if constant_side in ("right", "both"):
        b[:] = 22
    assert spearman_diagnostic(a, b) == {"rho": None, "pairs": 40, "status": "constant_input"}


def test_tied_correlation_matches_independent_pandas_and_order_invariance() -> None:
    """Check average-rank Pearson arithmetic and invariance to paired reordering."""
    import pandas as pd

    a = np.tile([1, 1, 2, 3, 3], 10)
    b = np.tile([5, 2, 2, 1, 4], 10)
    expected = np.corrcoef(pd.Series(a).rank(), pd.Series(b).rank())[0, 1]
    assert spearman_diagnostic(a, b)["rho"] == pytest.approx(expected)
    order = np.random.default_rng(4).permutation(len(a))
    assert spearman_diagnostic(a[order], b[order])["rho"] == pytest.approx(expected)


def test_pairwise_missing_values_and_minimum_pairs() -> None:
    """Filter nonfinite pairs, then check the minimum sample count."""
    a, b = np.arange(40.0), np.arange(40.0)
    a[:5] = np.nan
    b[5:10] = np.inf
    assert spearman_diagnostic(a, b)["status"] == "insufficient_pairs"
    assert spearman_diagnostic(a, b, min_pairs=30)["rho"] == pytest.approx(1)


def test_detection_not_finite_counts_drives_association_and_team_gap() -> None:
    """Imputed complete scenes must not conceal genuine detection asymmetry."""
    game = _game()
    game.observed_mask[:, :] = False
    game.observed_mask[:, 0] = True
    game.observed_mask[20:, 1] = True
    report = audit_game(game, "test", "SkillCorner")
    assert report["team_available_counts"]["mean_absolute_frame_gap"] == 0
    assert report["team_detected_counts"]["mean_absolute_frame_gap"] == 1.5
    rho = report["missingness_associations"]["count_vs_ball_to_nearest_goal"]
    assert rho["status"] == "ok" and rho["rho"] > 0.8
    assert report["coverage_detected"]["detected_share_of_finite"] == 0.375


def test_swapping_team_advantage_does_not_cancel_frame_gap() -> None:
    """Mean signed gaps can vanish while every frame is asymmetric."""
    game = _game()
    game.observed_mask[:20, 2:] = False
    game.observed_mask[20:, :2] = False
    gap = audit_game(game, "test", "SkillCorner")["team_detected_counts"]
    assert gap["absolute_mean_gap"] == 0
    assert gap["mean_absolute_frame_gap"] == 2


def test_missing_observation_flags_remain_unknown() -> None:
    """Metrica-style missing flags are unavailable, not 100% detection."""
    report = audit_game(_game(detected=False), "test", "Metrica")
    assert report["observation_status"] == "unavailable"
    assert report["coverage_detected"]["detected_share_of_finite"] is None
    assert summary_row(report)["rho_status"] == "unavailable"
    assert report["coverage_available"]["available_frames"]["median"] == 4
    assert report["admission"]["status"] == "not_evaluated"
    json.dumps(report, allow_nan=False)


def test_all_false_flags_are_measured_zero_not_unknown() -> None:
    """A reported all-false mask remains distinct from an absent mask."""
    game = _game()
    game.observed_mask[:] = False
    report = audit_game(game, "test", "SkillCorner")
    assert report["coverage_detected"]["detected_share_of_finite"] == 0
    assert report["observation_status"] == "provider_reported"


def test_requires_both_player_and_ball_coordinates() -> None:
    """Finite X with missing Y is not a usable coordinate."""
    game = _game()
    game.xy[0, 0, 1] = np.nan
    game.ball[1, 1] = np.nan
    report = audit_game(game, "test", "SkillCorner")
    assert report["coverage_detected"]["flagged_detected_without_finite_xy"] == 1
    assert report["cohorts"]["player_and_ball_coordinates_available"] == 39


def test_blackouts_and_substitutes_are_not_active_roster_denominators() -> None:
    """No-data frames are explicit and a season roster is not an on-pitch count."""
    game = _game()
    game.xy = np.concatenate((game.xy, np.full((40, 2, 2), np.nan)), axis=1)
    game.xy[:4] = np.nan
    game.observed_mask = np.concatenate((game.observed_mask, np.zeros((40, 2), dtype=bool)), axis=1)
    game.teams += ["Home", "Away"]
    game.player_ids += ["h3", "a3"]
    report = audit_game(game, "test", "SkillCorner")
    assert report["roster_players_including_substitutes"] == 6
    assert report["on_pitch_expected_count"] is None
    assert report["cohorts"]["no_player_coordinates"] == 4
    assert report["coverage_available"]["available_frames"]["frames"] == 36
    assert "full_roster_frame_ratio" not in report["coverage_available"]


@pytest.mark.parametrize("empty", [True, False])
def test_empty_and_all_missing_frames_are_serializable(empty: bool) -> None:
    """An empty cohort cannot emit NaN or silently pass admission."""
    game = _game(0 if empty else 40)
    game.xy[:] = np.nan
    report = audit_game(game, "test", "SkillCorner")
    assert report["coverage_detected"]["detected_share_of_finite"] is None
    assert report["coverage_available"]["available_frames"]["median"] is None
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("problem", ["mask_shape", "mask_type", "duplicate_id", "ball_shape", "teams_shape"])
def test_malformed_inputs_raise_readable_errors(problem: str) -> None:
    """Reject ambiguous masks and inconsistent dimensions before statistics."""
    game = _game()
    if problem == "mask_shape":
        game.observed_mask = np.ones((40, 3), dtype=bool)
    elif problem == "mask_type":
        game.observed_mask = np.full((40, 4), np.nan)
    elif problem == "duplicate_id":
        game.player_ids[-1] = game.player_ids[0]
    elif problem == "ball_shape":
        game.ball = game.ball[:, :1]
    else:
        game.teams = ["Home"]
    with pytest.raises(ValueError):
        audit_game(game, "test", "SkillCorner")


def test_reports_are_versioned_strict_json_and_non_overwriting(tmp_path: Path) -> None:
    """Keep historical runs untouched and unknown CSV values blank."""
    report = audit_game(_game(detected=False), "test", "Metrica")
    out = tmp_path / "new-run"
    write_reports([report], out, {"schema_version": report["schema_version"]})
    stored = json.loads((out / "coverage_metrica_test.json").read_text())
    assert stored["schema_version"] == "coverage-audit-v2"
    before = (out / "coverage_summary.csv").read_bytes()
    with pytest.raises(FileExistsError):
        write_reports([report], out, {})
    assert before == (out / "coverage_summary.csv").read_bytes()
    with (out / "coverage_summary.csv").open() as handle:
        row = next(csv.DictReader(handle))
    assert row["detected_share_of_finite"] == ""
    assert not any("rmse" in key or "gain" in key for key in row)


def test_audit_does_not_modify_input() -> None:
    """Audit must not change coordinates, detection flags or prediction inputs."""
    game = _game()
    xy, flags, ball = game.xy.copy(), game.observed_mask.copy(), game.ball.copy()
    audit_game(game, "test", "SkillCorner")
    np.testing.assert_array_equal(game.xy, xy)
    np.testing.assert_array_equal(game.observed_mask, flags)
    np.testing.assert_array_equal(game.ball, ball)
