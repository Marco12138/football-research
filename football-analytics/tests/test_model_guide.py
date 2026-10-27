"""Concept pages retain assumptions, complete translations and stable reading links."""
from pathlib import Path

import numpy as np
import pytest
from jinja2 import Environment, FileSystemLoader

from backend.app.model_guide import get_model_guide

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_guide_has_complete_ordered_bodies(language):
    guide = get_model_guide(language)
    ids = [item["id"] for item in guide["chapters"]]
    assert len(ids) == len(set(ids)) == 10
    for i, identifier in enumerate(ids):
        current = get_model_guide(language, identifier)
        c = current["chapter"]
        assert all(c[k] for k in ("concept", "formula", "symbols", "derivation", "application", "boundary", "source"))
        assert len(c["derivation"]) >= 3
        assert (current["previous"]["id"] if current["previous"] else None) == (ids[i-1] if i else None)
        assert (current["next"]["id"] if current["next"] else None) == (ids[i+1] if i+1 < len(ids) else None)
        assert c["report_url"].startswith(("/api/football/research/", "/static/docs/coordinate-quality.", "/static/docs/bridge-scope."))
        assert (ROOT / c["source"].split(":")[0]).is_file()
        if language == "en":
            assert not any("\u4e00" <= char <= "\u9fff" for key in ("concept", "symbols", "boundary") for char in c[key])


def test_no_silent_chapter_fallback_or_shared_mutation():
    with pytest.raises(KeyError):
        get_model_guide("en", "invented")
    guide = get_model_guide(); guide["chapter"]["concept"] = "changed"
    assert get_model_guide()["chapter"]["concept"] != "changed"


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_bridge_methods_are_public_but_private_observations_are_not_linked(language):
    """A complete parallel methods chapter must not link unlicensed local examples."""
    guide = get_model_guide(language, "bridge-scope")
    chapter = guide["chapter"]
    assert guide["previous"]["id"] == "coordinate-quality"
    assert chapter["report_url"] == f"/static/docs/bridge-scope.{language}.md"
    assert (ROOT / "frontend" / chapter["report_url"].lstrip("/")).is_file()
    assert "pff-local" not in chapter["application_url"]
    assert "local-only bridges" in " ".join(chapter["formula"])


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_rendered_concept_precedes_application(language):
    env = Environment(loader=FileSystemLoader(ROOT/"frontend/templates"), autoescape=True)
    html = env.get_template("model_guide.html").render(
        lang=language, guide=get_model_guide(language, "passing-network"), t=lambda key: key,
        deployment={"serverless": False}, build_info={}, i18n_payload="{}")
    assert html.index('id="concept"') < html.index('id="formulas"') < html.index('id="derivation"') < html.index('id="application"')
    assert 'aria-current="page"' in html
    assert ("report.en.md" if language == "en" else "report.md") in html


def test_temporal_identity_under_stated_assumptions():
    rng = np.random.default_rng(20261021)
    x, y, g = rng.normal(size=(30, 4)), rng.normal(size=(3, 30)), np.array([.5, 2., 4.5])
    separate = np.stack([np.linalg.lstsq(h*x, target, rcond=None)[0] for h, target in zip(g, y)])
    shared = np.linalg.lstsq(np.concatenate([h*x for h in g]), y.ravel(), rcond=None)[0]
    np.testing.assert_allclose(shared, np.sum(g[:, None]**2*separate, axis=0)/np.sum(g**2), atol=1e-12)
