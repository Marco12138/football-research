"""Synthetic audit regressions, not evidence about real match performance."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from scripts import test_frozen_state_stratification as audit


def _fixture(flags: np.ndarray | None = None) -> tuple[SimpleNamespace, SimpleNamespace]:
    """Build one anchor with two opponents at known metric distances."""
    game = SimpleNamespace(
        xy=np.array([[[0., 0.], [2., 0.], [3., 0.], [8., 0.]]]),
        teams=["Home", "Home", "Away", "Away"],
        observed_mask=flags,
        ball=np.array([[4., 0.]]),
        timestamp=np.array([0.]), period=np.array([1]),
    )
    sample = SimpleNamespace(phase2=SimpleNamespace(
        frame_indices=np.array([0]), player_indices=np.array([0]),
        positions=np.array([[0., 0.]]),
    ))
    return SimpleNamespace(game=game), sample


def test_missing_flags_do_not_imply_detection_or_reconstruction() -> None:
    """Finite coordinates remain usable while their detection status is unknown."""
    values = audit._local_geometry(*_fixture())
    assert values["opponents_within_10m"][0] == 2
    assert values["distance_to_ball_nearest_opponent"][0] == 3
    for key, array in values.items():
        if "detected" in key or "reconstructed" in key:
            assert np.isnan(array).all()


@pytest.mark.parametrize("detected", [False, True])
def test_explicit_flags_distinguish_zero_from_unknown(detected: bool) -> None:
    """An explicit all-false mask is measured zero rather than missing metadata."""
    values = audit._local_geometry(*_fixture(np.full((1, 4), detected, dtype=bool)))
    assert values["opponent_detected_share"][0] == float(detected)
    assert values["detected_opponents_within_10m"][0] == 2 * detected
    assert values["reconstructed_opponents_within_10m"][0] == 2 * (not detected)


def test_reported_subsets_partition_available_opponents() -> None:
    """Reported detection flags partition counts without changing total geometry."""
    values = audit._local_geometry(*_fixture(np.array([[True, True, True, False]])))
    assert values["opponent_detected_share"][0] == .5
    for radius in (5, 10, 15):
        assert values[f"opponents_within_{radius}m"][0] == (
            values[f"detected_opponents_within_{radius}m"][0]
            + values[f"reconstructed_opponents_within_{radius}m"][0]
        )


@pytest.mark.parametrize("axis", [0, 1])
def test_both_coordinates_must_be_finite(axis: int) -> None:
    """Invalid x or y cannot create a zero-distance count or carrier proxy."""
    loaded, sample = _fixture(np.array([[True, True, True, False]]))
    loaded.game.xy[0, 2, axis] = np.nan
    values = audit._local_geometry(loaded, sample)
    assert values["opponents_within_10m"][0] == 1
    assert values["distance_to_ball_nearest_opponent"][0] == 8
    assert values["opponent_detected_share"][0] == 0


def test_no_available_opponents_is_unknown_not_observed_zero() -> None:
    """A scene without opponent coordinates cannot support density estimates."""
    loaded, sample = _fixture()
    loaded.game.xy[0, 2:, :] = np.nan
    assert all(np.isnan(v).all() for v in audit._local_geometry(loaded, sample).values())


def test_missing_ball_only_disables_carrier_proxy() -> None:
    """Missing ball coordinates leave available opponent counts unchanged."""
    loaded, sample = _fixture()
    loaded.game.ball[:] = np.nan
    values = audit._local_geometry(loaded, sample)
    assert values["opponents_within_10m"][0] == 2
    assert np.isnan(values["distance_to_ball_nearest_opponent"][0])


def test_existing_run_directory_is_rejected_before_data_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing evidence must never be overwritten or trigger a new fit."""
    marker = tmp_path / "old.json"
    marker.write_text('{"retained": true}', encoding="utf-8")
    def unexpected_load(*args: object) -> None:
        """Fail if the guard runs too late."""
        pytest.fail("Data loading must not occur for an existing output directory")
    monkeypatch.setattr(audit.strong_null, "_load_source", unexpected_load)
    with pytest.raises(FileExistsError):
        audit.run("Synthetic", output_dir=tmp_path)
    assert marker.read_text(encoding="utf-8") == '{"retained": true}'


def test_synthetic_run_keeps_comparisons_and_unknown_json_separate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise CSV/JSON serialization without fitting or loading real matches."""
    loaded, sample = _fixture()
    n = len(audit.DEFENSIVE_STATES)
    sample.phase2.frame_indices = np.zeros(n, dtype=int)
    sample.phase2.player_indices = np.zeros(n, dtype=int)
    sample.phase2.positions = np.zeros((n, 2))
    sample.phase2.true_positions = np.zeros((n, 2))
    sample.phase2.states = np.array(audit.DEFENSIVE_STATES)
    matches = {"synthetic-1": loaded, "synthetic-2": loaded}
    def prediction(error: float) -> np.ndarray:
        """Make independent, known endpoint errors along x."""
        return np.column_stack((np.full(n, error), np.zeros(n)))
    monkeypatch.setattr(audit.strong_null, "_load_source", lambda *args: matches)
    monkeypatch.setattr(audit.strong_null, "SampleCache", lambda *args: SimpleNamespace(get=lambda *a: sample))
    monkeypatch.setattr(audit, "concatenate_strong_samples", lambda samples: sample)
    monkeypatch.setattr(audit, "fit_strong_model_suite", lambda train: None)
    monkeypatch.setattr(audit, "predict_strong_model_suite", lambda *args: {
        "general_kinematic": prediction(2), "phase2_interaction": prediction(1.2),
    })
    monkeypatch.setattr(audit, "_aligned_errors", lambda *args: {
        "null_error": np.full(n, 1.), "full_error": np.full(n, .8),
        "null_fallbacks": [], "interaction_fallbacks": [],
        "train_rows_per_cell": {"synthetic|state": n},
    })
    monkeypatch.setattr(audit, "MIN_STATE_ROWS", 1)
    monkeypatch.setattr(audit, "OUTPUT", tmp_path)
    result = audit.run("Synthetic")
    comparison = result["comparisons"]
    a, b, c = [comparison[key]["__all__"] for key in audit.COMPARISONS]
    assert [x["mean_gain_pct"] for x in (a, b, c)] == [40., -20., 20.]
    assert [x["mean_paired_sq_improvement"] for x in (a, b, c)] == [2.56, -.44, .36]
    for row in (a, b, c):
        assert row["mean_opponent_detected_share"] is None
        assert row["mean_reconstructed_opponents_within_10m"] is None
        assert row["mean_opponents_within_10m"] == 2
    json.dumps(result, allow_nan=False)
    paths = list(tmp_path.glob("*/summary_synthetic_h1.json"))
    assert len(paths) == 1
    assert json.loads(paths[0].read_text(encoding="utf-8")) == result
    rows = list(csv.DictReader((paths[0].parent / "folds_synthetic_h1.csv").open(encoding="utf-8")))
    assert all(row["detection_status"] == "unavailable" for row in rows)
    assert all(row["mean_opponent_detected_share"] == "" for row in rows)
