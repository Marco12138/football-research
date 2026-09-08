"""Check official match link resolution and complete pinned import bundles."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from football_analytics.providers.catalog import DATASET_CATALOG
from football_analytics.providers.catalog_import import public_import_manifest, resolve_tracking_github_url


TRACKING = [d for d in DATASET_CATALOG if d.provider_id in {"metrica", "skillcorner"}]


@pytest.mark.parametrize("dataset", TRACKING, ids=lambda d: d.dataset_id)
def test_all_tracking_matches_resolve_directory_and_every_file(dataset):
    """Every official bundle file selects its whole match, never a partial team."""
    manifest = public_import_manifest(dataset.dataset_id)
    assert len(manifest["files"]) == (3 if dataset.provider_id == "metrica" else 4)
    assert len(manifest["source_version"]) == 40
    links = [manifest["github_match_url"]]
    for item in manifest["files"]:
        links.extend([item["github_url"], item["download_url"]])
    for link in links:
        result = resolve_tracking_github_url(link)
        assert result["dataset_id"] == dataset.dataset_id
        assert result["files"] == manifest["files"]


def test_master_url_maps_to_pinned_version():
    """Browsing master identifies a match but cannot override the imported version."""
    result = resolve_tracking_github_url("https://github.com/SkillCorner/opendata/tree/master/data/matches/1899585")
    assert result["source_version"] != "master"
    assert result["version_policy"] == "pinned_catalog"


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/private", "https://example.com/data/matches/1886347",
    "https://github.com/evil/opendata/tree/master/data/matches/1886347",
    "https://github.com/SkillCorner/opendata", "https://github.com/SkillCorner/opendata/tree/master/data/matches/9999999",
    "https://github.com@evil.com/SkillCorner/opendata/tree/master/data/matches/1886347",
    "https://github.com/SkillCorner/opendata/tree/master/data/matches/1886347/../../secret",
])
def test_unknown_or_external_links_are_not_imported(url):
    """Reject arbitrary remote addresses before any network or filesystem access."""
    with pytest.raises(ValueError):
        resolve_tracking_github_url(url)


def test_catalog_import_api_and_page():
    """Expose actionable matches and reject unsupported links with normal errors."""
    with TestClient(app) as client:
        response = client.get("/api/football/datasets/resolve-github", params={"url": "https://github.com/metrica-sports/sample-data/blob/master/data/Sample_Game_3/Sample_Game_3_events.json"})
        assert response.status_code == 200
        assert response.json()["dataset_id"] == "metrica-sample-game-3"
        assert client.get("/api/football/datasets/no-such-match/files").status_code == 404
        assert client.get("/api/football/datasets/resolve-github", params={"url": "https://example.com"}).status_code == 422
        page = client.get("/datasets?lang=zh-CN")
        assert page.status_code == 200
        assert page.text.count('class="catalog-row"') == sum(d.sample_supported for d in DATASET_CATALOG)
        assert "preview-fifa-world-cup-2026-official" not in page.text
        assert "选择比赛数据" in page.text
