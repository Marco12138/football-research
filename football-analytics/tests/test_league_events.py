"""Supplier boundaries, causal state assignment and derived-only publication."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from football_analytics import league_events as le
from backend.app.api import team_style as api

ROOT = Path(__file__).resolve().parents[1]


def event(i: int, kind: str = "PASS", **kwargs) -> dict:
    """Create synthetic fixtures, not imputed or redistributed supplier records."""
    return {"id": i, "index": i, "periodId": 1, "gameTime": {"gameTimeInSec": float(i)},
        "squadId": 1, "actionType": kind, "action": "LOW_PASS", "result": "FAIL",
        "start": {"adjCoordinates": {"x": 0., "y": 0.}},
        "end": {"adjCoordinates": {"x": 30., "y": 25.}}, **kwargs}


def aggregate(events: list[dict]) -> tuple:
    """Use a minimal synthetic two-team game."""
    return le.match_cells(events, {"id": 1, "homeSquadId": 1, "awaySquadId": 2,
        "scheduledDate": "2023-08-18T12:00:00Z"}, {1: "A", 2: "B"}, le.LeagueConfig())


def test_failed_and_neutral_passes_are_not_success_or_dropped() -> None:
    """IMPECT neutral must not silently become StatsBomb completed."""
    for result in ["FAIL", "NEUTRAL", None]:
        r = le.event_features(event(0, result=result), le.LeagueConfig())
        assert r["passes"] == 1 and r["success"] == 0 and r["forward"] == 1


def test_coordinate_boundaries_and_length() -> None:
    """Use meters and preserve continuous start/end geometry."""
    e = event(0, end={"adjCoordinates": {"x": 3, "y": 4}})
    assert le.event_features(e, le.LeagueConfig())["length_sum"] == 5
    e["end"]["adjCoordinates"]["x"] = 60
    assert le.coordinates(e, "end") is None
    assert "located_pass" not in le.event_features(e, le.LeagueConfig())


def test_missing_fields_keep_denominator_and_quality() -> None:
    """Missing coordinates are exposed without inventing endpoint geometry."""
    rows, _, q = aggregate([event(0, end=None)])
    assert rows[0]["passes"] == 1 and "located_pass" not in rows[0]
    assert q["pass_coordinates_missing"] == 1


def test_future_goals_do_not_change_pre_event_state() -> None:
    """A late goal or own goal cannot alter earlier context strata."""
    a, _, _ = aggregate([event(0), event(1, "GOAL"), event(2)])
    b, _, _ = aggregate([event(0), event(1, "OWN_GOAL"), event(2)])
    assert next(r for r in a if r["state"] == "drawing")["passes"] == 1
    assert next(r for r in b if r["state"] == "drawing")["passes"] == 1
    assert next(r for r in a if r["state"] == "leading")["passes"] == 1
    assert next(r for r in b if r["state"] == "trailing")["passes"] == 1


def test_clock_keeps_decimal_period_offsets() -> None:
    """Native second-half clock starts at 10000, not minute 45."""
    rows, _, _ = aggregate([event(0), event(1, periodId=2, gameTime={"gameTimeInSec": 10000.123})])
    assert rows[0]["passes"] == 2
    with pytest.raises(ValueError, match="clock"):
        aggregate([event(0), event(1, periodId=2, gameTime={"gameTimeInSec": 2700})])


def test_duplicate_and_backwards_events_rejected() -> None:
    """Time/identity faults must fail the audit rather than silently sort clocks."""
    with pytest.raises(ValueError, match="Duplicate"):
        aggregate([event(0), event(0)])
    with pytest.raises(ValueError, match="clock"):
        aggregate([event(1), event(2, gameTime={"gameTimeInSec": .5})])


def test_no_video_counted_without_team() -> None:
    """Unavailable footage is not lost when its team is unspecified."""
    _, _, q = aggregate([event(0, "NO_VIDEO", squadId=None)])
    assert q["no_video"] == 1 and q["unassigned_team"] == 1


def test_schedule_rejects_two_games_per_opponent() -> None:
    """A team-centered season is not a complete league."""
    with pytest.raises(ValueError, match="Incomplete"):
        le.validate_schedule([], [])


def test_regains_are_not_pressure_events() -> None:
    """Different provider actions must not be forced into the old pressure metric."""
    assert le.event_features(event(0, "PRESSURE"), le.LeagueConfig()) == {}
    r = le.event_features(event(0, "INTERCEPTION"), le.LeagueConfig())
    assert r["regain_x"] == 52.5 and r["high_regain"] == 0


def test_release_hashes_full_coverage_and_eight_retained_features() -> None:
    """The real run is immutable and includes negative/unsupported comparisons."""
    folder = ROOT/"outputs/team_style"/le.RUN
    manifest = json.loads((folder/"manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest() == digest
    data = json.loads((folder/"summary.json").read_text())
    assert data["coverage"]["matches"] == 306 and data["coverage"]["teams"] == 18
    assert len(data["teams"]) == 18*8 and len(data["comparisons"]) == 8
    assert all(t["matches"] == 34 for t in data["teams"])
    assert data["bridge"]["status"] == "design_only_not_trained"


def test_api_cached_json_and_no_raw_downloads() -> None:
    """Exports are explicit, immutable aggregate files; raw event requests fail."""
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=ROOT); app.include_router(api.router)
    with TestClient(app) as client:
        route = "/api/football/research/team-style/league-events"
        response = client.get(route)
        assert response.status_code == 200
        assert client.get(route, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
        assert client.get(route+"/files/league_features.csv").status_code == 200
        for filename in ["events_122838.json", "source_hashes.json", "review.db"]:
            assert client.get(route+"/files/"+filename).status_code == 404
