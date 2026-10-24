"""Translation integrity, version binding, and read-only language downloads."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import re
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.app.api.report_translations import router

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "frontend/static/research-reports"
MANIFEST = json.loads((PUBLISHED / "manifest.json").read_text())


@pytest.fixture
def client() -> TestClient:
    """Use a minimal app without any review database or cloud initialization."""
    app = FastAPI()
    app.state.settings = SimpleNamespace(project_root=ROOT)
    app.include_router(router)
    return TestClient(app)


@pytest.mark.parametrize("entry", MANIFEST["reports"], ids=lambda e: e["id"])
def test_frozen_source_and_full_english_tables(entry: dict) -> None:
    """All source tables and numeric precision survive, with no untranslated prose."""
    original = (ROOT / entry["source"]).read_bytes()
    english = (PUBLISHED / entry["english"]).read_bytes()
    assert hashlib.sha256(original).hexdigest() == entry["source_sha256"]
    assert hashlib.sha256(english).hexdigest() == entry["english_sha256"]
    assert not re.search(r"[\u3400-\u9fff]|\{\{", english.decode())
    tables = lambda text: re.findall(r"(?m)^\|.*(?:\n\|.*)*", text)
    left, right = tables(original.decode()), tables(english.decode())
    assert len(left) == len(right)
    for a, b in zip(left, right):
        assert len(a.splitlines()) == len(b.splitlines())
        assert re.findall(r"[-+]?\d+(?:\.\d+)?", a) == re.findall(r"[-+]?\d+(?:\.\d+)?", b)
    assert entry["source_sha256"] in english.decode()
    assert "not a new experiment" in english.decode()


@pytest.mark.parametrize("lang", ["en", "zh-CN"])
def test_download_language_hashes_and_no_cross_language_304(client: TestClient, lang: str) -> None:
    """Downloads match exact language bytes and never share an ETag across editions."""
    for entry in MANIFEST["reports"]:
        url = f"{router.prefix}/{entry['id']}?lang={lang}"
        response = client.get(url)
        assert response.status_code == 200
        assert response.headers["content-language"] == lang
        expected = entry["english_sha256"] if lang == "en" else entry["source_sha256"]
        assert hashlib.sha256(response.content).hexdigest() == expected
        assert f".{lang}.md" in response.headers["content-disposition"]
        assert client.get(url, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
        other = "zh-CN" if lang == "en" else "en"
        assert client.get(url.replace("lang=" + lang, "lang=" + other),
                          headers={"If-None-Match": response.headers["etag"]}).status_code == 200


def test_registry_and_unknown_downloads(client: TestClient) -> None:
    """Only explicit public reports are available, not arbitrary files or languages."""
    response = client.get(router.prefix)
    assert response.status_code == 200
    assert len(response.json()["reports"]) == 19
    assert len({r["id"] for r in MANIFEST["reports"]}) == 19
    for entry in response.json()["reports"]:
        assert set(entry["downloads"]) == {"en", "zh-CN"}
    assert client.get(router.prefix + "/private-review").status_code == 404
    assert client.get(router.prefix + "/target-feasibility?lang=fr").status_code == 422


def test_stale_source_fails_before_cache_hit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Corrected source bytes cannot silently retain a stale English download."""
    from backend.app.api import report_translations as module
    response = client.get(router.prefix + "/target-feasibility?lang=en")
    stale = json.loads(json.dumps(MANIFEST))
    stale["reports"][0]["source_sha256"] = "0" * 64
    monkeypatch.setattr(module, "catalog", lambda root: stale)
    assert client.get(router.prefix + "/target-feasibility?lang=en",
                      headers={"If-None-Match": response.headers["etag"]}).status_code == 409


def test_repeatable_generation_preserves_originals() -> None:
    """A rebuild is deterministic and changes no frozen source report."""
    spec = importlib.util.spec_from_file_location("report_builder", ROOT / "scripts/build_report_translations.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    before = (PUBLISHED / "manifest.json").read_bytes()
    module.build()
    assert (PUBLISHED / "manifest.json").read_bytes() == before
    for entry in MANIFEST["reports"]:
        assert hashlib.sha256((ROOT / entry["source"]).read_bytes()).hexdigest() == entry["source_sha256"]


def test_historical_failure_and_pending_review_boundaries() -> None:
    """Translation does not turn exploratory or negative findings into new passage."""
    assert "not met" in (PUBLISHED / "en/cover-ratio.md").read_text()
    assert "all are pending" in (PUBLISHED / "en/wide-pressure.md").read_text()
    assert "not a prediction upper bound" in (PUBLISHED / "en/target-diagnostics.md").read_text()
    assert "historical report: **passed**" in (PUBLISHED / "en/skillcorner-phase2.md").read_text()


def test_vercel_report_inclusion_length() -> None:
    """Keep the runtime publication pattern within Vercel's schema limit."""
    pattern = json.loads((ROOT / "vercel.json").read_text())["functions"]["api/index.py"]["includeFiles"]
    assert len(pattern) <= 256
    assert "outputs/**" in pattern
    files = json.loads((ROOT / "release/public-manifest.json").read_text())["files"]
    for entry in MANIFEST["reports"]:
        assert entry["source"] in files


def test_historical_report_only_publication_exception() -> None:
    """The old run exposes one frozen report, not excluded tables or match files."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from prepare_report_translation_release import historical_report_exception
        expected = historical_report_exception("football-analytics/")
        assert expected.splitlines() == [
            "!/football-analytics/outputs/team_style/20261018-leverkusen-style-v1/",
            "/football-analytics/outputs/team_style/20261018-leverkusen-style-v1/*",
            "!/football-analytics/outputs/team_style/20261018-leverkusen-style-v1/report.md",
        ]
        files = json.loads((ROOT / "release/public-manifest.json").read_text())["files"]
        old_run = "outputs/team_style/20261018-leverkusen-style-v1/"
        assert [name for name in files if name.startswith(old_run)] == [old_run + "report.md"]
    finally:
        sys.path.pop(0)
