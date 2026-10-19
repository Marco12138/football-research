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
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Avoid production review and practice storage."""
    app = FastAPI()
    monkeypatch.delenv("VERCEL", raising=False)
    app.state.settings = SimpleNamespace(project_root=ROOT)
    app.include_router(module.router)
    return TestClient(app)


def test_all_pdf_editions_have_complete_layout_audit() -> None:
    """All 38 source-bound editions retain text, values, formulae, and figures."""
    manifest = json.loads((BASE / "pdf-manifest.json").read_text())
    assert len(manifest["editions"]) == 38
    assert manifest["failures"] == []
    for pdf in manifest["editions"]:
        assert hashlib.sha256((ROOT / pdf["pdf"]).read_bytes()).hexdigest() == pdf["pdf_sha256"]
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


def test_cloud_pdf_redirect_is_content_addressed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The cloud validates source bindings, then serves PDF bytes outside the function."""
    monkeypatch.setenv("VERCEL", "1")
    item = client.get(module.router.prefix).json()["reports"][0]
    for lang in ("zh-CN", "en"):
        response = client.get(item["pdf_downloads"][lang], follow_redirects=False)
        digest = item["pdf_metadata"][lang]["sha256"]
        assert response.status_code == 307
        assert response.headers["location"] == f"/report-pdfs/{digest}/{item['id']}.{lang}.pdf"
        assert response.headers["cache-control"] == "no-store"
    manifest = module.pdf_catalog(ROOT)
    manifest["editions"][0]["markdown_sha256"] = "0" * 64
    monkeypatch.setattr(module, "pdf_catalog", lambda root: manifest)
    assert client.get(item["pdf_downloads"][manifest["editions"][0]["lang"]], follow_redirects=False).status_code == 409


def test_static_pdf_deployment_is_separate_from_compute() -> None:
    """PDFs are immutable static output, excluded from the Python deployment bundle."""
    config = json.loads((ROOT / "vercel.json").read_text())
    assert config["outputDirectory"] == "public"
    assert "public/**" in config["functions"]["api/index.py"]["excludeFiles"]
    assert len(config["functions"]["api/index.py"]["excludeFiles"]) <= 256
