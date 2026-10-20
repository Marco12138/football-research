"""Historical season admission, time ordering, immutable evidence and public API."""
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from football_analytics import cross_season as cs, team_context as tc, team_style as ts
from backend.app.api import team_style as api

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/team_style" / cs.RUN


def round_robin() -> dict:
    """Build a complete synthetic schedule for source validation only."""
    return {"matches": [{"date": "2023-08-01", "team1": f"Team {a}", "team2": f"Team {b}",
                         "score": {"ft": [1, 0]}} for a in range(18) for b in range(18) if a != b]}


def rows() -> tuple[list[dict], dict]:
    """Create 12 distinct match units per season, with three supporting matches."""
    units = {cs.SEASONS[0]: list(range(12)), cs.SEASONS[1]: list(range(20, 32))}
    result = []
    for season, ids in units.items():
        for i, mid in enumerate(ids[:3]):
            result.append({"match_unit": mid, "cell": "home:drawing:middle", "located_passes": 10,
                           "forward": (2 if season == cs.SEASONS[0] else 4)+i})
    return result, units


def client(root: Path = ROOT) -> TestClient:
    """Use a read-only isolated API application, never a review database."""
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=root); app.include_router(api.router)
    return TestClient(app)


def test_complete_results_and_explicit_name_mapping() -> None:
    """Require a complete same-provider results source, with no fuzzy joining."""
    assert len(cs.read_results(round_robin())) == 306
    assert cs.NAMES["Bayer 04 Leverkusen"] == ts.TEAM


@pytest.mark.parametrize("fault", ["missing", "duplicate", "negative", "bool", "date"])
def test_bad_results_rejected(fault: str) -> None:
    """Incomplete calendars and malformed results cannot silently enter priors."""
    payload = round_robin()
    if fault == "missing": payload["matches"].pop()
    if fault == "duplicate": payload["matches"][-1] = payload["matches"][0]
    if fault == "negative": payload["matches"][0]["score"]["ft"] = [-1, 0]
    if fault == "bool": payload["matches"][0]["score"]["ft"] = [True, 0]
    if fault == "date": payload["matches"][0]["date"] = "2023-02-30"
    with pytest.raises(ValueError): cs.read_results(payload)


def test_future_and_same_day_results_do_not_change_priors() -> None:
    """Only strictly earlier dates, not final-season ranks, affect strength."""
    games = [{"date": f"2023-08-{i+1:02}", "home": ts.TEAM, "away": "Peer", "score": [2, 0]} for i in range(9)]
    a = tc.prior_strength(games, tc.ContextConfig())
    changed = deepcopy(games)
    for game in changed[5:]: game["score"] = [0, 9]
    b = tc.prior_strength(changed, tc.ContextConfig())
    assert a[:12] == b[:12]
    assert all(r["latest_input_date"] is None or r["latest_input_date"] < r["date"] for r in a)


def test_join_failure_is_retained() -> None:
    """Score mismatch creates an audit failure and no usable prior."""
    m = {"match_id": 1, "match_date": "2023-08-01", "home_team": {"home_team_name": ts.TEAM},
         "away_team": {"away_team_name": "Peer"}, "home_score": 2, "away_score": 0}
    prior, audit = cs.join_priors([m], [{"date": "2023-08-01", "home": ts.TEAM, "away": "Peer", "score": [1, 0]}])
    assert prior == {} and audit[0]["status"] == "mismatch"


def test_fixed_support_ignores_outcomes_and_keeps_units() -> None:
    """Support and weights do not chase a favourable metric numerator."""
    data, units = rows(); a = cs.compare(data, units, "forward_pass_pct", draws=50)
    changed = deepcopy(data)
    for row in changed: row["forward"] *= 2
    b = cs.compare(changed, units, "forward_pass_pct", draws=50)
    assert a["support"] == b["support"] and a["weights"] == b["weights"]
    assert a["difference"] == pytest.approx(20.)
    assert b["difference"] == pytest.approx(40.)
    assert a["stability_claim"] == "not_identified"


def test_unsupported_and_resampling_failures_remain() -> None:
    """No cell merging or selection of only valid ordinary draws as evidence."""
    data, units = rows(); result = cs.compare(data, units, "forward_pass_pct", draws=300)
    assert result["weighted_range"]["failed"] == 0
    assert result["ordinary_range"]["failed"] > 0
    assert cs.compare(data[:1], units, "forward_pass_pct", draws=10)["status"] == "insufficient"
    assert result == cs.compare(data, units, "forward_pass_pct", draws=300)


def test_complete_run_hashes_and_old_results_preserved() -> None:
    """Raw inputs remain local; the derived batch and old results are immutable."""
    manifest = json.loads((OUT/"manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((OUT/name).read_bytes()).hexdigest() == digest
    preservation = json.loads((OUT/"legacy_preservation.json").read_text())
    assert preservation["unchanged"]
    for name, digest in preservation["files"].items():
        if (ROOT/name).exists(): assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest
    summary = json.loads((OUT/"summary.json").read_text())
    assert [x["events"] for x in summary["totals"]] == [115240, 137765]
    assert [x["matches"] for x in summary["totals"]] == [34, 34]
    assert len(summary["comparisons"]) == 12 and len(summary["cases"]) == 48
    assert summary["distinctive_style_replication"] == "blocked"
    assert all(x["status"] == "restricted_support" for x in summary["comparisons"])
    assert all(x["stability_claim"] == "not_identified" for x in summary["comparisons"])


def test_all_fixture_scores_and_history_dates_verified() -> None:
    """Match-level quality and causal input dates, not merely catalog counts."""
    reconciled = list(csv.DictReader((OUT/"match_reconciliation.csv").open(encoding="utf-8-sig")))
    assert len(reconciled) == 68 and {r["status"] for r in reconciled} == {"matched"}
    priors = list(csv.DictReader((OUT/"prematch_strength.csv").open(encoding="utf-8-sig")))
    assert all(not r["latest_input_date"] or r["latest_input_date"] < r["date"] for r in priors)


def test_case_sampling_reproducible_and_native() -> None:
    """The predeclared opposite feature roles survive, with no invented motion."""
    cases = json.loads((OUT/"cases.json").read_text())
    assert len(cases) == 48
    assert {v["match"]["split"] for v in cases.values()} == set(cs.SEASONS)
    assert all(not v["is_interpolated"] and v["data_mode"] == "event_sequence" for v in cases.values())
    assert all(v["events"] for v in cases.values())
    for season in cs.SEASONS:
        for metric in ts.METRICS:
            assert {v["case"]["role"] for v in cases.values() if v["case"]["metric"] == metric and v["match"]["split"] == season} == {"a", "b"}


def test_readonly_api_and_language_exports() -> None:
    """Public outputs bind caches to content and never expose raw uploads."""
    c = client(); url = api.router.prefix+"/cross-season"; response = c.get(url)
    assert response.status_code == 200
    assert c.get(url, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    for row in response.json()["cases"]:
        assert c.get(url+"/cases/"+row["case_id"]).status_code == 200
    assert c.get(url+"/cases/unknown").status_code == 404
    for name in ("report.md", "report.en.md", "comparisons.csv", "quality.csv", "protocol.md"):
        assert c.get(url+"/files/"+name).status_code == 200
    assert c.get(url+"/files/events.json").status_code == 404
    assert c.post(url, json={}).status_code == 405


def test_hash_mismatch_rejected(tmp_path: Path) -> None:
    """A corrected file cannot silently serve an old cached answer."""
    folder = tmp_path/"outputs/team_style"/cs.RUN; folder.mkdir(parents=True)
    (folder/"manifest.json").write_text(json.dumps({"run_id": cs.RUN, "status": "completed", "files": {"summary.json": "bad"}}))
    (folder/"summary.json").write_text('{}')
    assert client(tmp_path).get(api.router.prefix+"/cross-season").status_code == 409
