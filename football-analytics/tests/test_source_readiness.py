"""Source gates, causal timestamps, immutable metadata and read-only exports."""
from copy import deepcopy
import hashlib
import gzip
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from football_analytics import source_readiness as sr
from backend.app.api import team_style as api

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"outputs/team_style"/sr.RUN


def client(root: Path = ROOT) -> TestClient:
    """Use a small isolated read-only app without a production review store."""
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=root)
    app.include_router(api.router)
    return TestClient(app)


def candidate() -> dict:
    """Create positive synthetic evidence, never claim a real source qualifies."""
    return {"kind":"events","season":"2024/25","coverage_verified":True,"reuse_verified":True,
            "time_verified":True,"definitions_matched":True,"event_files_verified":True}


@pytest.mark.parametrize("missing", ["coverage_verified","reuse_verified","time_verified","definitions_matched","event_files_verified"])
def test_event_admission_requires_every_gate(missing: str) -> None:
    """Unknown evidence or a truthy string cannot pass an independent gate."""
    row = candidate()
    assert sr.admission(row)["admitted"]
    for value in (None, False, "true"):
        row[missing] = value
        assert not sr.admission(row)["admitted"]


@pytest.mark.parametrize("season", ["2015/16","2023/24","2026/27",None])
def test_old_baseline_or_incomplete_season_is_not_replication(season: str | None) -> None:
    """Neither the old team-history season nor the baseline can fill the gap."""
    row = candidate(); row["season"] = season
    assert not sr.admission(row)["admitted"]


def test_rating_requires_actual_historical_coverage() -> None:
    """A licensed SDK, a date or a season ranking alone is insufficient."""
    row = {"kind":"rating","coverage_verified":True,"reuse_verified":True,"time_verified":True}
    assert not sr.admission(row)["admitted"]
    row.update(historical_feed_verified=True,covers_baseline_and_candidate=True)
    assert sr.admission(row)["admitted"]
    row["kind"] = "results"
    assert not sr.admission(row)["admitted"]


@pytest.mark.parametrize("available,cutoff,expected", [
    ("2024-08-23T18:00:00Z","2024-08-22T18:00:00Z",True),
    ("2024-08-23T20:00:00+02:00","2024-08-23T17:00:00Z",True),
    ("2024-08-23T18:30:00Z","2024-08-22T18:00:00Z",False),
    ("2024-08-23T19:00:00Z","2024-08-22T18:00:00Z",False),
    ("2024-08-23","2024-08-22",False),
    (None,None,False),
    ("bad","bad",False),
    ("2024-08-23T18:00:00Z","2024-08-23T18:10:00Z",False),
])
def test_asof_time_semantics(available: str | None, cutoff: str | None, expected: bool) -> None:
    """Known timezone and strict pre-kickoff availability prevent same-day leakage."""
    assert sr.rating_available_before("2024-08-23T18:30:00Z",available,cutoff)["eligible"] is expected


def test_complete_fixture_count_is_not_enough() -> None:
    """Require unique directed pairs and both team and match denominators."""
    pairs = [(str(a),str(b)) for a in range(18) for b in range(18) if a != b]
    ids = [str(i) for i in range(306)]
    assert sr.schedule_coverage(pairs,ids)["complete_schedule"]
    broken = deepcopy(pairs); broken[-1] = broken[0]
    assert not sr.schedule_coverage(broken,ids)["complete_schedule"]
    assert not sr.schedule_coverage(pairs,ids[:-1]+[ids[0]])["complete_schedule"]


def test_real_audit_remains_blocked_and_preserves_evidence() -> None:
    """Metadata acquisition creates no style effect and leaves old artifacts intact."""
    manifest = json.loads((OUT/"manifest.json").read_text())
    for name,digest in manifest["files"].items():
        assert hashlib.sha256((OUT/name).read_bytes()).hexdigest() == digest
    summary = json.loads((OUT/"summary.json").read_text())
    assert summary["new_event_seasons_admitted"] == summary["external_ratings_admitted"] == 0
    assert summary["validation_protocol_status"] == "draft_blocked"
    assert not summary["new_style_results"] and len(summary["sources"]) == 9
    assert not any(r["admission"]["admitted"] for r in summary["sources"])
    assert all(r["complete_schedule"] for r in summary["result_calendars"])
    assert [r["scored"] for r in summary["result_calendars"]] == [306,306,306,294]
    assert summary["result_calendars"][-1]["unverified_score_format"] == 12
    old = json.loads((OUT/"legacy_preservation.json").read_text())
    for name,digest in old["files"].items():
        if (ROOT/name).exists(): assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest


def test_api_bilingual_downloads_cache_and_raw_denial() -> None:
    """Only allowlisted derived records are accessible, with content-based ETags."""
    c=client(); url=api.router.prefix+"/source-readiness"
    response=c.get(url); assert response.status_code == 200
    assert c.get(url,headers={"If-None-Match":response.headers["etag"]}).status_code == 304
    for name in ("report.md","report.en.md","admission.csv","coverage.csv","failures.csv","protocol.md","source_receipts.json"):
        assert c.get(url+"/files/"+name).status_code == 200
    for name in ("events.json","matches.csv","legacy_preservation.json","cookies.txt"):
        assert c.get(url+"/files/"+name).status_code == 404
    assert c.post(url,json={}).status_code == 405


def test_changed_content_cannot_serve_stale_result(tmp_path: Path) -> None:
    """A changed artifact is rejected; a newly hashed value changes the ETag."""
    path=tmp_path/"outputs/team_style"/sr.RUN;path.mkdir(parents=True)
    def write(value: dict) -> None:
        """Create independent test artifacts outside the published batch."""
        raw=json.dumps(value).encode();(path/"summary.json").write_bytes(raw)
        (path/"manifest.json").write_text(json.dumps({"run_id":sr.RUN,"status":"completed","files":{"summary.json":hashlib.sha256(raw).hexdigest()}}))
    write({"v":1});c=client(tmp_path);url=api.router.prefix+"/source-readiness";first=c.get(url)
    (path/"summary.json").write_text('{}');assert c.get(url).status_code == 409
    write({"v":2});response=c.get(url,headers={"If-None-Match":first.headers['etag']})
    assert response.status_code == 200 and response.headers['etag'] != first.headers['etag']


def test_api_missing_audit_does_not_fall_back(tmp_path: Path) -> None:
    """An unavailable audit must not quietly serve an older experiment."""
    assert client(tmp_path).get(api.router.prefix+"/source-readiness").status_code == 404


def test_packaged_csv_preserves_hash_and_download(tmp_path: Path) -> None:
    """Serverless packaging excludes plain CSV, so verified gzip remains readable."""
    path=tmp_path/"outputs/team_style"/sr.RUN;path.mkdir(parents=True)
    packed=tmp_path/"data/processed/team_style_exports"/sr.RUN;packed.mkdir(parents=True)
    raw=b"source,admitted\nCandidate,false\n"
    (packed/"admission.csv.gz").write_bytes(gzip.compress(raw,mtime=0))
    (path/"manifest.json").write_text(json.dumps({"run_id":sr.RUN,"status":"completed","files":{"admission.csv":hashlib.sha256(raw).hexdigest()}}))
    response=client(tmp_path).get(api.router.prefix+"/source-readiness/files/admission.csv")
    assert response.status_code == 200 and response.content == raw
