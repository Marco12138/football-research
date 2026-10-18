"""Causal feature fences, paired samples and frozen task definitions."""
from copy import deepcopy
from pathlib import Path
import json
import numpy as np
import pytest

from football_analytics import event_geometry as eg, team_style as ts

MATCH = {"match_id": 1, "match_date": "2023-01-01", "home_team": {"home_team_name": ts.TEAM},
         "away_team": {"away_team_name": "Other"}, "home_score": 0, "away_score": 0}


def event(i: int, seconds: float, kind: str = "Ball Receipt*", **extra: object) -> dict:
    """Small synthetic provider fixtures, never substituted for real observations."""
    return {"id": str(i), "index": i, "period": 1, "timestamp": f"00:00:{seconds:06.3f}",
            "minute": 0, "second": int(seconds), "type": {"name": kind}, "possession": 1,
            "possession_team": {"name": ts.TEAM}, "team": {"name": ts.TEAM}, "player": {"id": 3, "name": "A"},
            "location": [50., 40.], **extra}


def snapshot(eid: str = "1") -> dict:
    """Synthetic partial visibility with a single known event actor."""
    return {"event_uuid": eid, "visible_area": [0., 0., 120., 0., 120., 80., 0., 80.], "freeze_frame": [
        {"actor": True, "teammate": True, "location": [50., 40.]},
        {"actor": False, "teammate": True, "location": [70., 40.]},
        *[{"actor": False, "teammate": False, "location": p} for p in ([55., 42.], [45., 40.], [80., 40.])]]}


def sample(raw: list[dict] | None = None, frames: list[dict] | None = None) -> tuple:
    """Extract fixtures through the same full path as real events."""
    return eg.extract_match(raw or [event(1, 1.), event(2, 2., "Pass", **{"pass": {"end_location": [70., 40.], "outcome": {"name": "Incomplete"}}}),
                                   event(3, 10., "Half End")], frames if frames is not None else [snapshot()], MATCH, eg.BridgeConfig())


def test_future_label_never_enters_features() -> None:
    a = [event(1, 1.), event(2, 2., "Pass", **{"pass": {"end_location": [70., 40.]}}), event(3, 10., "Half End")]
    b = deepcopy(a); b[1]["pass"]["end_location"] = [20., 40.]; b[1]["pass"]["recipient"] = {"id": 999}; b[1]["pass"]["outcome"] = {"name": "Incomplete"}
    r, s = sample(a)[0][0], sample(b)[0][0]
    assert r["label"] != s["label"] and r["features"] == s["features"] and r["input_sha256"] == s["input_sha256"]
    assert set(r["features"]) == set(eg.ARMS["events_geometry"])


def test_current_outcome_and_pressure_are_not_features() -> None:
    a = [event(1, 1.), event(2, 2., "Pass", **{"pass": {"end_location": [70., 40.]}}), event(3, 10., "Half End")]
    b = deepcopy(a); b[0].update(under_pressure=True, **{"ball_receipt": {"outcome": {"name": "Incomplete"}}})
    assert sample(a)[0][0]["features"] == sample(b)[0][0]["features"]


def test_future_snapshot_cannot_change_origin() -> None:
    a = sample(frames=[snapshot(), snapshot("2")])[0][0]
    f = snapshot("2"); f["freeze_frame"][0]["location"] = [90., 40.]
    b = sample(frames=[snapshot(), f])[0][0]
    assert a["input_sha256"] == b["input_sha256"]


def test_failed_pass_kept_and_not_intended_endpoint() -> None:
    r = sample()[0][0]
    assert r["label"] == "forward_pass" and r["target_outcome"] == "Incomplete"


def test_immediate_target_not_replaced_by_later_action() -> None:
    r, audit, _ = sample([event(1, 1.), event(2, 1.05, "Shot"), event(3, 2., "Dribble"), event(4, 10., "Half End")])
    assert not r and audit[0]["status"] == "insufficient_lead"


def test_carry_is_intermediate_not_automatically_dribble() -> None:
    rows, _, _ = sample([event(1, 1.), event(2, 1., "Carry", duration=2., carry={"end_location": [70., 40.]}), event(3, 10., "Half End")])
    assert rows[0]["label"] == "no_recorded_target"


def test_censored_window_retained_as_failure() -> None:
    rows, audit, q = sample([event(1, 1.), event(2, 3., "Half End")])
    assert not rows and audit[0]["status"] == "censored" and q["excluded_censored"] == 1


def test_deduplication_uses_same_actor_possession_history() -> None:
    _, audit, _ = sample([event(1, 1.), event(2, 2.), event(3, 10., "Half End")], [snapshot(), snapshot("2")])
    assert audit[1]["status"] == "deduplicated_receipt"


def test_future_duration_is_not_history() -> None:
    raw = [event(0, 0., "Carry", duration=5), event(1, 1.), event(2, 2., "Dribble"), event(3, 10., "Half End")]
    assert sample(raw)[0][0]["features"]["team_carry10"] == 0
    raw[0]["duration"] = .5
    assert sample(raw)[0][0]["features"]["team_carry10"] == 1


def test_orphan_and_duplicate_uuid_quarantined_with_candidates() -> None:
    for frames in ([snapshot("999")], [snapshot(), snapshot()]):
        rows, audit, quality = sample(frames=frames)
        assert not rows and audit and quality["quarantined"]
        assert audit[0]["geometry_error"] == "missing_360"


def test_time_fault_not_sorted_away() -> None:
    rows, audit, _ = sample([event(1, 2.), event(2, 1., "Dribble"), event(3, 10., "Half End")])
    assert not rows and audit[0]["status"] == "nonmonotone_match_time"


def test_missing_geometry_preserves_label_audit() -> None:
    rows, audit, _ = sample(frames=[])
    assert not rows and audit[0]["label"] == "forward_pass" and audit[0]["geometry_error"] == "missing_360"


def test_segment_projection_uses_endpoint_distance() -> None:
    assert eg.segment_distance(np.array([-3., 4.]), np.array([0., 0.]), np.array([10., 0.])) == 5
    assert eg.segment_distance(np.array([3., 4.]), np.zeros(2), np.zeros(2)) == 5


def test_geometry_is_translation_invariant_except_visibility() -> None:
    r = sample()[0][0]; assert r["features"]["nearest_opponent"] == 5
    f = snapshot(); f["freeze_frame"][0]["actor"] = False
    assert eg.geometry({"start": [50., 40.]}, f, eg.BridgeConfig())[1] == "actor_not_unique"


def test_support_gate_does_not_merge_rare_class() -> None:
    rows, _, q = sample()
    result = eg.eligibility(rows, [q], eg.BridgeConfig())
    assert not result["passed"] and "insufficient_class_support" in result["failures"]


def test_representative_sampling_and_row_hash_deterministic() -> None:
    rows = [{"match_id": i, "index": j, "event_id": f"{i}-{j}", "label": label, "input_sha256": "fixed"}
            for i in range(12) for j, label in enumerate(eg.CLASSES)]
    assert eg.representative_cases(rows, 1) == eg.representative_cases(list(reversed(rows)), 1)
    assert len(eg.representative_cases(rows, 1)) == 8
    assert eg.row_hash(rows) != eg.row_hash(rows[::-1])


def test_probability_scores_and_empty_class_retained() -> None:
    m = eg.metrics(np.array([0, 1]), np.array([[.7, .1, .1, .1], [.1, .7, .1, .1]]))
    assert m["log_loss"] == pytest.approx(-np.log(.7)) and m["brier"] == pytest.approx(.12)
    assert m["recall"] == [1., 1., None, None] and m["macro_f1"] == .5


def test_fit_scaler_only_sees_training_matches() -> None:
    pytest.importorskip("sklearn")
    from football_analytics.event_geometry_fit import fit, probabilities
    rows = [{"match_id": m, "label": eg.CLASSES[k], "features": {"x": float(k+m)}} for m in range(4) for k in range(4)]
    model, meta = fit(rows, ("x",), 1.)
    extreme = [{"match_id": 100, "features": {"x": 9999.}}]
    probabilities(model, extreme, ("x",))
    assert meta["training_matches"] == [0, 1, 2, 3] and meta["mean"] == [3.]
    assert model.steps[0][1].mean_[0] == 3.
