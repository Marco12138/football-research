"""Additive PDF downloads preserve the Markdown editions and frozen evidence."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.app.api import report_translations as module

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "frontend/static/research-reports"


@pytest.fixture
def client() -> TestClient:
    """Avoid production review and practice storage."""
    app = FastAPI()
    app.state.settings = SimpleNamespace(project_root=ROOT)
    app.include_router(module.router)
    return TestClient(app)


def test_all_pdf_editions_have_complete_layout_audit() -> None:
    """All 38 source-bound editions retain text, values, formulae, and figures."""
    manifest = json.loads((BASE / "pdf-manifest.json").read_text())
    assert len(manifest["editions"]) == 38
    assert manifest["failures"] == []
    for pdf in manifest["editions"]:
        assert hashlib.sha256((BASE / pdf["pdf"]).read_bytes()).hexdigest() == pdf["pdf_sha256"]
        assert hashlib.sha256((ROOT / pdf["source"]).read_bytes()).hexdigest() == pdf["markdown_sha256"]
        assert pdf["pages"] > 0
        for key in ("missing_text", "missing_numbers", "blank_pages", "out_of_page_text"):
            assert not pdf["quality"][key]
        assert pdf["layout"]["math"] == pdf["counts"]["math"]
        assert pdf["layout"]["tables"] == pdf["counts"]["tables"]
        assert pdf["layout"]["headings"] == pdf["counts"]["headings"]
        assert pdf["quality"]["images"] >= pdf["counts"]["images"]
        for image in pdf["figures"]:
            assert hashlib.sha256((ROOT / image["source"]).read_bytes()).hexdigest() == image["sha256"]


@pytest.mark.parametrize("lang", ["zh-CN", "en"])
def test_pdf_downloads_and_format_specific_cache(client: TestClient, lang: str) -> None:
    """Binary downloads use separate format/language ETags and exact PDF bytes."""
    entries = client.get(module.router.prefix).json()["reports"]
    assert len(entries) == 19
    for item in entries:
        response = client.get(item["pdf_downloads"][lang])
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF-")
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["content-language"] == lang
        assert f'.{lang}.pdf"' in response.headers["content-disposition"]
        assert hashlib.sha256(response.content).hexdigest() == item["pdf_metadata"][lang]["sha256"]
        assert client.get(item["pdf_downloads"][lang], headers={"If-None-Match": response.headers["etag"]}).status_code == 304
        markdown = client.get(item["downloads"][lang], headers={"If-None-Match": response.headers["etag"]})
        assert markdown.status_code == 200
        expected = item["english_sha256"] if lang == "en" else item["source_sha256"]
        assert hashlib.sha256(markdown.content).hexdigest() == expected
    assert client.get(module.router.prefix + "/target-feasibility?format=exe").status_code == 422


def test_pdf_source_mismatch_precedes_304(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A cached PDF cannot hide a changed source or stale edition binding."""
    url = module.router.prefix + "/pressing-method?lang=en&format=pdf"
    good = client.get(url)
    manifest = module.pdf_catalog(ROOT)
    for pdf in manifest["editions"]:
        if pdf["id"] == "pressing-method" and pdf["lang"] == "en":
            pdf["markdown_sha256"] = "0" * 64
    monkeypatch.setattr(module, "pdf_catalog", lambda root: manifest)
    assert client.get(url, headers={"If-None-Match": good.headers["etag"]}).status_code == 409


def test_missing_pdf_never_disables_original(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The old Markdown download is backward compatible without PDF artifacts."""
    monkeypatch.setattr(module, "pdf_catalog", lambda root: {"editions": []})
    url = module.router.prefix + "/target-feasibility"
    assert client.get(url).status_code == 200
    assert client.get(url + "?format=pdf").status_code == 404
    assert client.get(module.router.prefix).json()["reports"][0]["pdf_downloads"] == {}
