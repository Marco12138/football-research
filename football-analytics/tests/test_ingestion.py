"""StatsBomb ingestion and capability tests."""

from __future__ import annotations

import json

import pytest

from football_analytics.ingestion import load_statsbomb_bundle


def test_load_complete_statsbomb_bundle(statsbomb_files) -> None:
    """Read metadata, events, lineups, and matching360 data."""
    bundle = load_statsbomb_bundle(
        events_path=statsbomb_files["events"],
        matches_path=statsbomb_files["matches"],
        lineups_path=statsbomb_files["lineups"],
        three_sixty_path=statsbomb_files["three_sixty"],
        match_id=1,
    )

    assert len(bundle.events) == 6
    assert bundle.match.home_team == "Home FC"
    assert bundle.match.away_team == "Away FC"
    assert bundle.capabilities["interaction_field"] is True
    assert bundle.events.loc[bundle.events["event_id"].eq("e2"), "pass_recipient"].iloc[0] == "Home Two"


def test_missing_optional_files_return_capability_state(statsbomb_files) -> None:
    """Keep event analysis available when optional inputs are absent."""
    bundle = load_statsbomb_bundle(statsbomb_files["events"])

    assert bundle.capabilities["events"] is True
    assert bundle.capabilities["lineups"] is False
    assert bundle.capabilities["interaction_field"] is False
    assert bundle.quality_issues


def test_uuid_mismatch_disables_interaction_field(statsbomb_files, tmp_path) -> None:
    """Reject mismatched360 linkage without discarding event metrics."""
    mismatch = tmp_path / "mismatch.json"
    mismatch.write_text(
        json.dumps([{"event_uuid": "missing", "freeze_frame": []}]),
        encoding="utf-8",
    )
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"],
        three_sixty_path=mismatch,
    )

    assert bundle.capabilities["interaction_field"] is False
    assert any("do not overlap" in issue for issue in bundle.quality_issues)


def test_embedded_shot_freeze_frame_supports_exact_shot_replay(
    statsbomb_files,
    tmp_path,
) -> None:
    """Use provider-supplied shot positions without inventing interpolation."""
    events = json.loads(statsbomb_files["events"].read_text(encoding="utf-8"))
    shot = next(event for event in events if event["id"] == "e4")
    shot["shot"]["freeze_frame"] = [
        {
            "location": [109, 38],
            "teammate": False,
            "position": {"id": 1, "name": "Goalkeeper"},
        }
    ]
    events_path = tmp_path / "events-with-shot-frame.json"
    events_path.write_text(json.dumps(events), encoding="utf-8")

    bundle = load_statsbomb_bundle(events_path)

    assert bundle.capabilities["interaction_field"] is True
    frame = bundle.three_sixty["e4"]["freeze_frame"]
    assert frame[0]["actor"] is True
    assert frame[1]["keeper"] is True


def test_invalid_json_has_clear_error(tmp_path) -> None:
    """Return a readable validation error for malformed JSON."""
    broken = tmp_path / "events.json"
    broken.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_statsbomb_bundle(broken)
