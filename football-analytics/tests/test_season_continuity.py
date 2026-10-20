"""Same-source results, strict history, explicit gaps and read-only publication."""
from copy import deepcopy
from datetime import date, timedelta
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from football_analytics import season_continuity as sc
from backend.app.api import team_style as api

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"outputs/team_style"/sc.RUN


def sample() -> list[dict]:
    """Produce distinct synthetic fixtures, not additional real evidence."""
    payload = {"matches": [{"date": str(date(2024, 8, 1)+timedelta(days=i*7)),
               "team1": sc.TEAM, "team2": f"Opponent {i}", "round": i+1,
               "score": {"ft": [i % 4, i % 2]}} for i in range(12)]}
    rows, failures = sc.normalize(payload, "2024/25")
    assert not failures
    return sc.team_records(rows, sc.TEAM)


def client(root: Path = ROOT) -> TestClient:
    """Keep all tests away from review databases."""
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=root)
    app.include_router(api.router)
    return TestClient(app)


@pytest.mark.parametrize("score", [None, {}, [0, 0], {"ft": [True, 0]}, {"ft": [-1, 0]}, {"ft": [1]}, {"ft": [1.0, 0]}])
def test_ambiguous_scores_stay_missing(score: object) -> None:
    """Neither shorthand nor malformed values become zero goals."""
    rows, errors = sc.normalize({"matches": [{"date":"2024-08-01", "team1":sc.TEAM, "team2":"X", "score":score}]}, "2024/25")
    assert len(rows) == len(errors) == 1
    r = sc.team_records(rows, sc.TEAM)[0]
    assert not r["eligible"] and all(r[k] is None for k in sc.METRICS)
    assert sc.aggregate([r])["goals_for_total"] is None


def test_duplicate_and_bad_date_are_retained() -> None:
    """Bad rows survive audit but cannot enter means."""
    row={"date":"bad", "team1":sc.TEAM,"team2":"X","score":{"ft":[0,0]}}
    records, errors=sc.normalize({"matches":[row,row]},"2024/25")
    assert len(records)==2 and len(errors)==4
    assert not any(r["eligible"] for r in records)
    assert all(r["score_valid"] for r in records)


@pytest.mark.parametrize("payload", [[], {}, {"matches":[None]}, {"matches":[{"team1":[]}]}])
def test_bad_input_is_explicit(payload: object) -> None:
    """Malformed structure has an actionable failure rather than a guessed record."""
    with pytest.raises(ValueError): sc.normalize(payload,"2024/25")


def test_rolling_future_invariance_and_season_reset() -> None:
    """Changing current/future outcomes cannot alter prior-only features."""
    rows=sample(); before=sc.with_rolling(rows)
    changed=deepcopy(rows)
    for r in changed[6:]:
        for k in sc.METRICS:r[k]=1000
    after=sc.with_rolling(changed)
    assert before[:6]==after[:6] and before[6]["prior"]==after[6]["prior"]
    assert before[3]["rolling"]["goals_for"] is None
    assert before[4]["rolling"]["goals_for"]==sum(r["goals_for"] for r in rows[:5])/5
    new=deepcopy(rows[0]);new["season"]="2025/26";new["date"]="2025-08-01"
    assert sc.with_rolling(rows+[new])[-1]["prior"]["points"] is None
    assert before==sc.with_rolling(list(reversed(rows)))


def test_same_day_and_missing_slot_are_not_skipped() -> None:
    """History excludes simultaneous dates, and missing games break complete windows."""
    rows=sample();rows[5]["date"]=rows[6]["date"]
    result=sc.with_rolling(rows)
    current=next(r for r in result if r["match_id"]==rows[6]["match_id"])
    assert rows[5]["match_id"] not in current["prior_match_ids"]
    for k in sc.METRICS:rows[3][k]=None
    assert sc.with_rolling(rows)[7]["rolling"]["points"] is None


def test_venue_perspective_and_loss_preservation() -> None:
    """An away loss is not reversed or filtered out."""
    records,_=sc.normalize({"matches":[{"date":"2024-08-01","team1":"X","team2":sc.TEAM,"score":{"ft":[3,0]}}]},"2024/25")
    r=sc.team_records(records,sc.TEAM)[0]
    assert (r["goals_for"],r["goals_against"],r["points"],r["result"])==(0,3,0,"L")


def test_real_three_seasons_and_immutable_legacy() -> None:
    """Check every fixture and published hash, not only season totals."""
    manifest=json.loads((OUT/"manifest.json").read_text())
    for name,digest in manifest["files"].items():
        assert hashlib.sha256((OUT/name).read_bytes()).hexdigest()==digest
    data=json.loads((OUT/"summary.json").read_text())
    assert len(data["matches"])==len({r["match_id"] for r in data["matches"]})==102
    assert [s["scored"] for s in data["seasons"]]==[34]*3
    assert [s["result_points_total"] for s in data["seasons"]]==[90,69,59]
    assert [s["league_coverage"]["valid_results"] for s in data["seasons"]]==[306,306,294]
    assert len(data["failures"])==12 and data["license"]=="CC0-1.0"
    assert sum(r["detail_match_id"] is not None for r in data["matches"])==34
    assert all(r[k] is None for r in data["matches"] for k in sc.UNAVAILABLE)
    assert all(v is None for v in data["seasons"][-1]["league_reference"].values())
    for r in data["matches"]:
        assert r["prior_latest_date"] is None or r["prior_latest_date"]<r["date"]
    old=json.loads((OUT/"legacy_preservation.json").read_text())
    for name,digest in old["files"].items():
        if (ROOT/name).exists():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest


def test_api_downloads_etag_and_write_denial() -> None:
    """Language-specific reports and compressed exports retain the same bytes."""
    c=client();url=api.router.prefix+"/continuity";r=c.get(url)
    assert r.status_code==200 and r.json()["total_team_matches"]==102
    assert c.get(url,headers={"If-None-Match":r.headers["etag"]}).status_code==304
    for name in ("report.md","report.en.md","match_records.csv","field_coverage.csv","failures.csv","sources.json","protocol.md"):
        assert c.get(url+"/files/"+name).status_code==200
    for name in ("raw.json","reviews.csv","legacy_preservation.json"):
        assert c.get(url+"/files/"+name).status_code==404
    assert c.post(url,json={}).status_code==405


def test_hash_failure_and_gzip_fallback(tmp_path: Path) -> None:
    """Corrected content cannot silently reuse an old result or ETag."""
    folder=tmp_path/"outputs/team_style"/sc.RUN;folder.mkdir(parents=True)
    packed=tmp_path/"data/processed/team_style_exports"/sc.RUN;packed.mkdir(parents=True)
    raw=b'{"value":1}'
    (packed/"summary.json.gz").write_bytes(gzip.compress(raw,mtime=0))
    manifest={"run_id":sc.RUN,"status":"completed","files":{"summary.json":hashlib.sha256(raw).hexdigest()}}
    (folder/"manifest.json").write_text(json.dumps(manifest));c=client(tmp_path);url=api.router.prefix+"/continuity"
    first=c.get(url);assert first.status_code==200
    (folder/"summary.json").write_text('{"value":2}')
    assert c.get(url).status_code==409
    manifest["files"]["summary.json"]=hashlib.sha256((folder/"summary.json").read_bytes()).hexdigest()
    (folder/"manifest.json").write_text(json.dumps(manifest))
    second=c.get(url);assert second.status_code==200 and first.headers["etag"]!=second.headers["etag"]
