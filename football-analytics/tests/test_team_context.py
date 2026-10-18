"""Causal pre-match context, matched denominators and immutable replay evidence."""
from copy import deepcopy
import gzip
import json
import hashlib
from pathlib import Path
from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
import numpy as np
import pytest
from football_analytics import team_context as tc
from football_analytics import team_style as ts
from backend.app.api import team_style as api

ROOT = Path(__file__).resolve().parents[1]


def test_strength_excludes_current_future_and_same_day() -> None:
    """Later results or another same-date game cannot change a pre-game rating."""
    games = [{"date": f"2023-08-{d:02}", "home": "A", "away": "B", "score": [1, 0]} for d in range(1, 8)]
    original = tc.prior_strength(games, tc.ContextConfig())
    changed = deepcopy(games); changed[-1]["score"] = [0, 9]
    assert tc.prior_strength(changed, tc.ContextConfig()) == original
    changed.append({"date": "2023-08-07", "home": "B", "away": "C", "score": [9, 0]})
    assert tc.prior_strength(changed, tc.ContextConfig())[:14] == original
    assert original[0]["tier"] == "unknown" and original[-1]["latest_input_date"] == "2023-08-06"


def test_standardization_corrects_mixture_not_within_cell_rates() -> None:
    """Identical stratum rates can have different raw means and equal standards."""
    a = np.array([[[9., 9.], [0., 1.]], [[9., 9.], [0., 1.]]])
    b = np.array([[[1., 1.], [0., 9.]], [[1., 1.], [0., 9.]]])
    result = tc.compare(a, b, np.array([10., 10.]), 100, tc.ContextConfig(bootstrap_draws=20))
    assert result["raw_a"] == 90 and result["raw_b"] == 10
    assert result["standardized_a"] == result["standardized_b"] == 50
    assert result["difference"] == 0


def test_empty_support_is_not_filled_or_dropped() -> None:
    """Unsupported comparisons remain explicit, with missing values and coverage."""
    a, b = np.ones((2, 2, 2)), np.zeros((2, 2, 2))
    r = tc.compare(a, b, np.ones(2), 1, tc.ContextConfig())
    assert r["status"] == "insufficient" and r["difference"] is None and r["reference_coverage"] == 0


def test_paired_bootstrap_keeps_same_match_both_sides() -> None:
    """Identical paired arrays have exactly zero difference in all resamples."""
    a = np.array([[[1., 2.]], [[5., 3.]], [[2., 4.]]])
    r = tc.compare(a, a, np.ones(1), 1, tc.ContextConfig(bootstrap_draws=100), paired=True)
    assert r["interval"] == [0, 0] and r["valid_bootstrap"] == 100


def package() -> dict:
    """Use the first frozen public match without external requests."""
    path = sorted((ROOT/"outputs/team_style/20261018-leverkusen-style-v1a/matches").glob("*.gz"))[0]
    return json.loads(gzip.decompress(path.read_bytes()))


def test_cohort_denominators_have_same_state_and_do_not_change_old_package() -> None:
    """A goal's resulting state cannot move its own possession numerator."""
    p = package(); before = ts.digest(p)
    rows = tc.event_cells(p, "middle")
    assert sum(r.get("possessions", 0) for r in rows) == len(tc.possession_groups(p, True))
    assert sum(r.get("poss_shots", 0) for r in rows) == sum(e["type"] == "Shot" for c in tc.possession_groups(p, True) for e in c)
    assert ts.digest(p) == before
    for chain in tc.possession_groups(p, True):
        if any(e["type"] == "Shot" and e["outcome"] == "Goal" for e in chain):
            single = {**p, "events": chain}
            q = tc.event_cells(single, "middle")
            assert next(r for r in q if r.get("possessions"))["cell"] == chain[0]["state"]+":middle"


def test_feature_candidates_retain_failed_passes_and_source_coordinates() -> None:
    """Every candidate binds real event IDs; failed passes are valid counterexamples."""
    p = package(); candidates = tc.feature_candidates(p, tc.ContextConfig())
    assert {c["metric"] for c in candidates} == set(ts.METRICS)
    lookup = {e["event_id"]: e for e in p["events"]}
    failed = [c for c in candidates if c["metric"] == "completed_pass_pct" and c["role"] == "b"]
    assert failed and all(lookup[c["anchor_id"]]["outcome"] is not None for c in failed)
    assert all(set(c["focus_ids"]) <= lookup.keys() for c in candidates)
    assert len({c["case_id"] for c in candidates}) == len(candidates)


def test_evidence_selection_is_stable_and_does_not_fabricate_missing_cells() -> None:
    """A one-match input cannot satisfy two examples from distinct matches."""
    a, audit = tc.select_examples([package()], tc.ContextConfig())
    b, other = tc.select_examples([package()], tc.ContextConfig())
    assert a == b and audit == other
    assert len(audit) == 48 and any(r["status"] == "insufficient" for r in audit)


def test_league_rejects_incomplete_data() -> None:
    """A partial league cannot silently become an eighteen-team comparator."""
    with pytest.raises(ValueError):
        tc.read_league(b"Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST\n18/08/2023,A,B,1,0,2,1,1,0\n")


@pytest.fixture
def client() -> TestClient:
    """Read-only isolated app; never connect a personal review database."""
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=ROOT); app.include_router(api.router)
    return TestClient(app)


def test_real_release_integrity_and_coverage() -> None:
    """All four-by-eighteen comparisons and ninety-six case positions are explicit."""
    root = ROOT/"outputs/team_style"/tc.RUN
    manifest = json.loads((root/"manifest.json").read_text())
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest() == expected
    s = json.loads((root/"summary.json").read_text())
    assert s["coverage"]["joined_scores"] == 34
    assert s["coverage"]["league_matches"] == 306 and len(s["league"]) == 72
    assert len(s["examples"]) == 96 and len(s["context"]) == 12
    assert all(r["status"] == "complete" for r in s["example_audit"])
    assert not s["coverage"]["all_league_event_coverage"]
    assert all(r["latest_input_date"] is None or r["latest_input_date"] < r["date"] for r in s["strengths"])


def test_all_feature_api_cases_equal_original_events(client: TestClient) -> None:
    """Every A/B feature case has byte-equivalent semantic event observations."""
    base = "/api/football/research/team-style/context"
    response = client.get(base); assert response.status_code == 200
    assert client.get(base, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    for item in response.json()["examples"]:
        result = client.get(base+"/cases/"+item["case_id"])
        assert result.status_code == 200
        value = result.json()
        assert value["is_interpolated"] is False and value["data_mode"] == "event_sequence"
        p = json.loads(gzip.decompress((ROOT/f'outputs/team_style/{api.RUN}/matches/{item["match"]["match_id"]}.json.gz').read_bytes()))
        expected = [e for e in p["events"] if e["period"] == item["period"] and item["index"] <= e["index"] <= item["end_index"]]
        assert value["events"] == expected and len(expected) == item["event_count"]
    assert client.get(base+"/cases/not-real").status_code == 404
    assert client.get(base+"/files/private.json").status_code == 404
    assert client.post(base, json={"opinion": "not saved"}).status_code == 405


def test_new_exports_cache_and_tampering(client: TestClient, tmp_path: Path, monkeypatch) -> None:
    """Content-addressed responses invalidate with content, and corruption fails closed."""
    base = "/api/football/research/team-style/context"
    for name in api.CONTEXT_EXPORTS:
        r = client.get(base+"/files/"+name)
        assert r.status_code == 200
        assert r.content == (ROOT/"outputs/team_style"/tc.RUN/name).read_bytes()
    (tmp_path/"manifest.json").write_text(json.dumps({"run_id": tc.RUN, "status": "completed", "files": {"summary.json": "wrong"}}))
    (tmp_path/"summary.json").write_text("{}")
    monkeypatch.setenv("FOOTBALL_TEAM_CONTEXT_DIR", str(tmp_path))
    assert client.get(base).status_code == 409


def test_new_compressed_export_is_hash_verified(tmp_path: Path, monkeypatch) -> None:
    """Small cloud transport unpacks exactly the archived CSV bytes."""
    root = tmp_path/"run"; root.mkdir(); raw = b"team,value\r\nA,1\r\n"
    (root/"manifest.json").write_text(json.dumps({"run_id": tc.RUN, "status": "completed", "files": {
        "league_comparison.csv": hashlib.sha256(raw).hexdigest()}}))
    packed = tmp_path/"data/processed/team_style_exports"/tc.RUN; packed.mkdir(parents=True)
    (packed/"league_comparison.csv.gz").write_bytes(gzip.compress(raw, mtime=0))
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=tmp_path); app.include_router(api.router)
    monkeypatch.setenv("FOOTBALL_TEAM_CONTEXT_DIR", str(root))
    assert TestClient(app).get("/api/football/research/team-style/context/files/league_comparison.csv").content == raw
