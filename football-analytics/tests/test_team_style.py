"""Synthetic time fences, exact denominators and real 34-match publication checks."""
from __future__ import annotations
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from football_analytics import team_style as ts
from backend.app.api import team_style as api

ROOT = Path(__file__).resolve().parents[1]


def match(mid: int = 1) -> dict:
    """Create metadata without making the final score an input feature."""
    return {"match_id": mid, "match_date": "2023-08-19", "home_team": {"home_team_name": ts.TEAM},
            "away_team": {"away_team_name": "Opponent"}, "home_score": 1, "away_score": 0}


def event(i: int, kind: str = "Pass", seconds: float = 1., team: str = ts.TEAM, **extra) -> dict:
    """Return one provider-shaped event with a stable fractional timestamp."""
    return {"id": f"e{i}", "index": i, "type": {"name": kind}, "team": {"name": team},
            "player": {"id": 1 if team == ts.TEAM else 2, "name": "Player"}, "period": 1,
            "timestamp": f"00:00:{seconds:06.3f}", "minute": 0, "second": int(seconds),
            "location": [70, 20], "possession": 1, "possession_team": {"name": ts.TEAM},
            "play_pattern": {"name": "Regular Play"}, "pass": {"end_location": [90, 20]}, **extra}


def test_score_is_pre_event_and_future_mutation_does_not_change_prefix() -> None:
    """A later goal or dismissal cannot relabel earlier game-state context."""
    raw = [event(1), event(2, "Shot", 3.25, shot={"outcome": {"name": "Goal"}, "statsbomb_xg": .2}), event(3, seconds=5)]
    rows, q = ts.normalize(raw, match())
    assert [r["state"] for r in rows] == ["drawing", "drawing", "leading"]
    assert rows[1]["seconds"] == 3.25 and q["score_matches_metadata"]
    mutated = deepcopy(raw); mutated[1]["shot"]["outcome"]["name"] = "Saved"
    assert ts.normalize(mutated, match())[0][0] == rows[0]


def test_own_goal_pair_is_not_double_counted() -> None:
    """Against/For records represent one score update."""
    rows, q = ts.normalize([event(1, "Own Goal Against", team="Opponent"), event(2, "Own Goal For"), event(3)], match())
    assert rows[-1]["score_before"] == [1, 0] and q["score_matches_metadata"]


def test_red_card_is_applied_once_after_the_event() -> None:
    """A duplicate provider card label cannot remove a second player."""
    raw = [event(1, "Foul Committed", team="Opponent", foul_committed={"card": {"name": "Red Card"}}),
           event(2, "Bad Behaviour", team="Opponent", bad_behaviour={"card": {"name": "Red Card"}}), event(3)]
    rows, _ = ts.normalize(raw, match())
    assert [r["numbers"] for r in rows] == ["equal", "advantage", "advantage"]


def test_failed_passes_stay_in_denominator_and_not_successful_entries() -> None:
    """Efficiency cannot be inflated by dropping failed passes."""
    raw = [event(1), event(2, **{"pass": {"end_location": [95, 60], "outcome": {"name": "Incomplete"}}}),
           event(3, "Shot", shot={"outcome": {"name": "Goal"}, "statsbomb_xg": .2})]
    p = ts.analyze_match(raw, match(), "development", ts.StyleConfig())
    c = p["counts"]["all"]
    assert c["passes"] == 2 and c["completed"] == 1 and c["entries"] == 1
    assert p["episodes"][0]["failed_passes"] == 1
    rate = next(r for r in ts.metric_rows([p]) if r["context"] == "all" and r["metric"] == "completed_pass_pct")
    assert rate["value"] == 50


def test_missing_coordinates_and_xg_are_not_silently_filled() -> None:
    """Non-spatial counts survive while unavailable geometry remains unavailable."""
    p = ts.analyze_match([event(1, location=None), event(2, "Shot", shot={})], match(), "development", ts.StyleConfig())
    assert p["counts"]["all"]["passes"] == 1 and p["quality"]["missing_shot_xg"] == 1
    row = next(r for r in ts.metric_rows([p]) if r["context"] == "all" and r["metric"] == "xg_per_shot")
    assert row["value"] is None and row["status"] == "no_exposure"


def test_defensive_efficiency_uses_opponent_possessions() -> None:
    """Opponent exposure is not replaced with our possession count."""
    raw = [event(1), event(2, team="Opponent", possession=2, possession_team={"name": "Opponent"}),
           event(3, "Shot", team="Opponent", possession=2, possession_team={"name": "Opponent"}, shot={"statsbomb_xg": .3}),
           event(4, team="Opponent", possession=3, possession_team={"name": "Opponent"})]
    package = ts.analyze_match(raw, match(), "development", ts.StyleConfig())
    rows = {r["metric"]: r for r in ts.metric_rows([package]) if r["context"] == "all"}
    assert rows["shots_conceded_per_100_opp_possessions"]["value"] == 50
    assert rows["xg_conceded_per_100_opp_possessions"]["value"] == 15


def test_addendum_preserves_original_ten_results(published: dict) -> None:
    """The defense addendum must not revise an already computed statistic."""
    old = json.loads((ROOT/"outputs/team_style/20261018-leverkusen-style-v1/summary.json").read_text())
    assert published["metrics"][:10] == old["metrics"]
    assert published["examples"] == old["examples"]


def test_pressure_window_never_crosses_half_and_keeps_incomplete() -> None:
    """Observation ending before five seconds is not counted as a failed regain."""
    raw = [event(1, "Pressure", 55., location=[90, 20], possession_team={"name": "Opponent"}), event(2, seconds=1., period=2)]
    p = ts.analyze_match(raw, match(), "development", ts.StyleConfig())
    assert next(e for e in p["episodes"] if e["kind"] == "pressure")["result"] == "incomplete"


def test_pressure_success_means_observed_action_not_pressure_itself() -> None:
    """A pressure event cannot self-label as possession regained."""
    raw = [event(1, "Pressure", 1., location=[90, 20]), event(2, seconds=4.), event(3, seconds=10)]
    p = ts.analyze_match(raw, match(), "development", ts.StyleConfig())
    assert next(e for e in p["episodes"] if e["kind"] == "pressure")["result"] == "own_action"


def test_invalid_timestamps_and_duplicate_ids_are_explicit() -> None:
    """Malformed time is reported; duplicate UUIDs fail rather than overwrite."""
    rows, q = ts.normalize([event(1, timestamp="bad")], match())
    assert rows[0]["seconds"] is None and q["missing_timestamps"] == 1
    with pytest.raises(ValueError, match="Duplicate"):
        ts.normalize([event(1), event(1)], match())


def test_training_threshold_and_prior_profile_ignore_future_matches() -> None:
    """Holdout outcomes may change descriptions but never the development threshold."""
    packages = [ts.analyze_match([event(1)], match(i), "development" if i == 1 else "temporal_holdout", ts.StyleConfig()) for i in (1, 2)]
    original = ts.evidence(packages, ts.StyleConfig())[0]
    mutated = deepcopy(packages); mutated[1]["episodes"][0]["passes"] = 9999
    assert ts.evidence(mutated, ts.StyleConfig())[0] == original
    before = ts.prior_profiles(ts.metric_rows(packages), [1, 2])
    mutated[1]["counts"]["all"]["passes"] = 9999
    after = ts.prior_profiles(ts.metric_rows(mutated), [1, 2])
    assert [r["prior_value"] for r in before] == [r["prior_value"] for r in after]


def test_evidence_selection_is_stable_and_keeps_both_outcomes() -> None:
    """Frozen outcome-balanced exemplars are not selected by xG or high scores."""
    packages = []
    for mid in range(6):
        raw = [event(i, seconds=i, possession=i//4) for i in range(1, 8)]
        raw.append(event(8, "Shot", seconds=8, possession=1, shot={"outcome": {"name": "Saved"}}))
        packages.append(ts.analyze_match(raw, match(mid), "development", ts.StyleConfig()))
    assert ts.evidence(packages, ts.StyleConfig()) == ts.evidence(packages, ts.StyleConfig())
    assert {c["evidence_role"] for c in ts.evidence(packages, ts.StyleConfig())[1]} == {"supporting_example", "counterexample"}


@pytest.fixture
def published() -> dict:
    """Read an immutable derived run, not a private runtime database."""
    return json.loads((ROOT/"outputs/team_style"/api.RUN/"summary.json").read_text())


@pytest.fixture
def client() -> TestClient:
    """Use a minimal read-only app so tests never touch production opinions."""
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=ROOT); app.include_router(api.router)
    return TestClient(app)


def test_real_season_has_34_matches_and_consistent_scores(published: dict) -> None:
    """All real matches and pre-event score reconstructions pass the gate."""
    assert len(published["matches"]) == 34
    assert sum(m["split"] == "development" for m in published["matches"]) == 22
    assert all(m["quality"]["score_matches_metadata"] for m in published["matches"])
    assert all(m["quality"]["duplicate_event_ids"] == 0 for m in published["matches"])


def test_all_published_hashes_and_event_links_are_real(published: dict) -> None:
    """Every selected example resolves to the exact source event in its match."""
    root = ROOT/"outputs/team_style"/api.RUN
    manifest = json.loads((root/"manifest.json").read_text())
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest() == expected
    for c in published["examples"]:
        package = json.loads(gzip.decompress((root/f'matches/{c["match_id"]}.json.gz').read_bytes()))
        assert ts.clip(package, c["case_id"])["events"][0]["event_id"] == c["anchor_id"]


def test_api_pagination_cache_and_failures(client: TestClient, published: dict) -> None:
    """Bounded content-addressed requests and nonexistent cases are predictable."""
    base = "/api/football/research/team-style"
    response = client.get(base); assert response.status_code == 200
    assert client.get(base, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    mid = published["matches"][0]["match_id"]
    r = client.get(f"{base}/matches/{mid}/episodes?limit=3").json()
    assert len(r["items"]) == 3 and r["total"] > 3
    assert client.get(f"{base}/cases/{r['items'][0]['case_id']}").json()["data_mode"] == "event_sequence"
    assert client.get(base+"/cases/123-p1-999").status_code == 404
    assert client.get(base+"/files/private.json").status_code == 404
    assert client.get(base+"/files/stability.csv").status_code == 200
    assert client.post(base, json={"opinion": "never stored"}).status_code == 405


def test_tampered_publication_fails_closed(tmp_path: Path, monkeypatch, client: TestClient) -> None:
    """Changed underlying evidence cannot be served from an old content hash."""
    (tmp_path/"manifest.json").write_text(json.dumps({"status": "completed", "files": {"summary.json": "bad"}}))
    (tmp_path/"summary.json").write_text("{}")
    monkeypatch.setenv("FOOTBALL_TEAM_STYLE_DIR", str(tmp_path))
    assert client.get("/api/football/research/team-style").status_code == 409


def test_compressed_cloud_exports_preserve_frozen_bytes(tmp_path: Path, monkeypatch) -> None:
    """CSV transport compression must not alter downloads or bypass manifest hashes."""
    data = b"case_id,value\r\nexample,1\r\n"
    root = tmp_path/"run"; root.mkdir()
    (root/"manifest.json").write_text(json.dumps({"status": "completed", "files": {
        "episodes.csv": hashlib.sha256(data).hexdigest()}}))
    exports = tmp_path/"data/processed/team_style_exports"/api.RUN
    exports.mkdir(parents=True)
    packed = exports/"episodes.csv.gz"; packed.write_bytes(gzip.compress(data, mtime=0))
    app = FastAPI(); app.include_router(api.router)
    app.state.settings = SimpleNamespace(project_root=tmp_path)
    monkeypatch.setenv("FOOTBALL_TEAM_STYLE_DIR", str(root))
    with TestClient(app) as client:
        response = client.get("/api/football/research/team-style/files/episodes.csv")
        assert response.status_code == 200 and response.content == data
        assert 'filename="episodes.csv"' in response.headers["content-disposition"]
        packed.write_bytes(gzip.compress(b"changed"))
        assert client.get("/api/football/research/team-style/files/episodes.csv").status_code == 409


def test_cloud_rebuild_checks_source_and_semantics_then_caches(tmp_path: Path, monkeypatch, published: dict) -> None:
    """An excluded cloud payload is restored only when both hash layers agree."""
    mid = published["matches"][0]["match_id"]
    source_root = ROOT/"outputs/team_style"/api.RUN
    package = json.loads(gzip.decompress((source_root/f"matches/{mid}.json.gz").read_bytes()))
    root = tmp_path/"run"; root.mkdir()
    raw = b"[]"
    values = {"summary.json": published, "sources.json": {f"events/{mid}.json": hashlib.sha256(raw).hexdigest()},
              "execution_freeze.json": {"config": ts.asdict(ts.StyleConfig())}}
    hashes = {}
    for name, value in values.items():
        data = json.dumps(value).encode(); (root/name).write_bytes(data); hashes[name] = hashlib.sha256(data).hexdigest()
    (root/"manifest.json").write_text(json.dumps({"status": "completed", "files": hashes}))
    transport = tmp_path/"data/processed"; transport.mkdir(parents=True)
    (transport/"team_style_transport.json").write_text(json.dumps({"run_id": api.RUN, "matches": {str(mid): ts.digest(package)}}))
    settings = SimpleNamespace(project_root=tmp_path, var_dir=tmp_path/"runtime")
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings)))
    monkeypatch.setenv("FOOTBALL_TEAM_STYLE_DIR", str(root))
    calls = []
    def get(url: str, **kwargs):
        """Return a fixed provider byte sequence without external requests."""
        calls.append(url)
        return SimpleNamespace(content=raw, json=lambda: [], raise_for_status=lambda: None)
    monkeypatch.setattr(api.requests, "get", get)
    monkeypatch.setattr(ts, "analyze_match", lambda *args: package)
    assert api.match_package(request, mid) == package
    assert api.match_package(request, mid) == package and len(calls) == 1
    assert ts.SOURCE_COMMIT in calls[0]
    cache = next((settings.var_dir/"team_style"/api.RUN).glob("*.json"))
    cache.write_text("broken")
    monkeypatch.setattr(ts, "analyze_match", lambda *args: {"changed": True})
    with pytest.raises(api.HTTPException) as error:
        api.match_package(request, mid)
    assert error.value.status_code == 409
