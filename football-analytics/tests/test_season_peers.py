"""Causal eligibility, fixed estimands, failed resamples and immutable publication."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import numpy as np
import pytest

from football_analytics import season_peers as sp, league_events as le
from backend.app.api import team_style as api

ROOT = Path(__file__).resolve().parents[1]


def fixture_rows() -> tuple[list[dict], list[dict]]:
    """Create fixed support with one rare cell excluded without reading outcomes."""
    rows, games = [], []
    for i in range(12):
        date = f"2024-{'01' if i < 6 else '03'}-{i+1:02}"
        games.append({"match_id": i, "date": date})
        for team, length in ((le.TARGET, 8.), ("Peer", 10.)):
            rows.append({"match_unit": i, "team": team, "date": date, "cell": "home:drawing",
                         "located_pass": 10, "length_sum": length*10})
    rows.append({"match_unit": 0, "team": le.TARGET, "date": "2024-01-01",
                 "cell": "home:trailing", "located_pass": 1, "length_sum": 1})
    return rows, games


def test_fixed_support_does_not_change_with_numerator() -> None:
    """Same support and reference weights across periods and changed outcomes."""
    rows, games = fixture_rows()
    cfg = replace(sp.PeerConfig(), draws=30)
    a = sp.compare_metric(rows, games, "pass_length", cfg)
    changed = deepcopy(rows)
    for row in changed:
        row["length_sum"] *= 4
    b = sp.compare_metric(changed, games, "pass_length", cfg)
    assert a["cells"] == b["cells"] == ["home:drawing"]
    assert a["weights"] == b["weights"] == [1.]
    assert all(p["difference"] == pytest.approx(-2.) for p in a["periods"].values())
    assert any(not c["included"] for c in a["support"])


def test_unavailable_support_retained() -> None:
    """Do not merge sparse strata to manufacture a successful result."""
    rows, games = fixture_rows()
    r = sp.compare_metric(rows[:2], games, "pass_length", replace(sp.PeerConfig(), draws=10))
    assert r["status"] == "insufficient"
    assert r["periods"]["all"]["difference"] is None
    assert len(r["support"]) == 6


def test_positive_weights_and_pairing_preserve_equal_arms() -> None:
    """Shared game weights retain exact within-match equality."""
    a = np.array([[[1., 3.]], [[8., 10.]], [[2., 5.]]])
    q = sp.intervals(a, a.copy(), np.array([1.]), 100., replace(sp.PeerConfig(), draws=100), 42)
    assert q["conditional_match_weight_range"]["range"] == [0., 0.]
    assert q["ordinary_bootstrap_audit"]["range"] == [0., 0.]


def test_failed_draws_recorded_not_silently_removed() -> None:
    """Positive weights avoid numerical dropout, not missing original support."""
    a = np.zeros((10, 1, 2));b = a.copy()
    a[0, 0] = [2, 3];b[1, 0] = [1, 3]
    q = sp.intervals(a, b, np.array([1.]), 1., replace(sp.PeerConfig(), draws=200), 7)
    assert q["ordinary_bootstrap_audit"]["failure_rate"] > .3
    assert q["conditional_match_weight_range"]["failure_rate"] == 0


def test_future_results_do_not_change_early_eligibility() -> None:
    """Same-date and later scores cannot affect prematch eligibility."""
    games = [{"match_id": i, "date": f"2024-01-{i+1:02}", "home": le.TARGET,
              "away": "Peer", "score": [2, 0]} for i in range(9)]
    _, before = sp.qualify([], games)
    changed = deepcopy(games);changed[-1]["score"] = [0, 10]
    _, after = sp.qualify([], changed)
    assert before == after
    assert all(x["latest_input_date"] is None or x["latest_input_date"] < x["date"] for x in before)
    assert sum(x["eligible"] for x in before) == 4


def test_reproducible_resampling() -> None:
    """No hidden random state changes the published range."""
    rows, games = fixture_rows();cfg = replace(sp.PeerConfig(), draws=40)
    assert sp.compare_metric(rows, games, "pass_length", cfg) == sp.compare_metric(rows, games, "pass_length", cfg)


def test_batch_and_legacy_hashes() -> None:
    """All old scientific artifacts survive unchanged; all eight results remain."""
    out = ROOT/"outputs/team_style"/sp.RUN
    manifest = json.loads((out/"manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((out/name).read_bytes()).hexdigest() == digest
    frozen = json.loads((out/"legacy_preservation.json").read_text())
    assert frozen["unchanged"]
    for name, digest in frozen["files"].items():
        if (ROOT/name).exists():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest
    summary = json.loads((out/"summary.json").read_text())
    assert len(summary["comparisons"]) == 8
    assert summary["coverage"] == {"matches": 306, "events": 939200}
    assert summary["balance"][0]["team_matches"] == 29
    assert summary["balance"][1]["team_matches"] == 104


def test_api_contract_and_content_bound_cache() -> None:
    """Read-only endpoints are hash-verified and expose no raw supplier events."""
    app = FastAPI();app.state.settings = SimpleNamespace(project_root=ROOT);app.include_router(api.router)
    client = TestClient(app);prefix = api.router.prefix+"/season-peers"
    response = client.get(prefix)
    assert response.status_code == 200
    assert response.json()["run_id"] == sp.RUN
    assert client.get(prefix, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    for file in ("report.md", "report.en.md", "comparisons.csv", "support.csv", "eligibility.csv"):
        assert client.get(prefix+"/files/"+file).status_code == 200
    assert client.get(prefix+"/files/events.json").status_code == 404
    assert client.post(prefix, json={}).status_code == 405


def test_formula_coverage_matches_all_provider_metrics() -> None:
    """Every season metric has a provider-specific expandable definition."""
    from football_analytics import team_style as ts, team_context as tc
    text = (ROOT/"frontend/static/js/team-formulas.js").read_text()
    for key in (*le.METRICS, *ts.METRICS, *tc.LEAGUE_METRICS):
        assert key+":" in text
    assert "Δx ≥ 5" in text
    assert "x₁ > x₀" in text


def test_hash_mismatch_rejected_before_cached_response(tmp_path: Path) -> None:
    """Data correction cannot be hidden behind a stale ETag."""
    directory = tmp_path/"outputs/team_style"/sp.RUN;directory.mkdir(parents=True)
    (directory/"manifest.json").write_text(json.dumps({"run_id": sp.RUN, "status": "completed", "files": {"summary.json": "0"*64}}))
    (directory/"summary.json").write_text('{}')
    app = FastAPI();app.state.settings = SimpleNamespace(project_root=tmp_path);app.include_router(api.router)
    assert TestClient(app).get(api.router.prefix+"/season-peers").status_code == 409


def test_static_vendor_copies_are_identical_when_staged() -> None:
    """Moving browser modules out of Python must preserve their exact bytes."""
    public = ROOT/"public/static/vendor"
    if public.exists():
        for path in public.rglob("*"):
            if path.is_file():
                assert path.read_bytes() == (ROOT/"frontend/static/vendor"/path.relative_to(public)).read_bytes()
        config = json.loads((ROOT/"vercel.json").read_text())
        assert "frontend/static/vendor/**" in config["functions"]["api/index.py"]["excludeFiles"]
        assert "static/vendor/" in config["rewrites"][0]["source"]
        assert len(config["functions"]["api/index.py"]["excludeFiles"]) <= 256
