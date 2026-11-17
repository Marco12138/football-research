"""The public overview preserves provenance, bilingual bodies and privacy boundaries."""
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.model_guide import get_model_guide
from backend.app.research_overview import get_research_overview

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("lang", ["zh-CN", "en"])
def test_complete_map_and_references(lang):
    overview = get_research_overview(lang)
    nodes = {n["id"]: n for n in overview["nodes"]}
    ids = [i for b in overview["branches"] for i in b["children"]]
    assert len(overview["branches"]) == 8
    assert len(nodes) == len(ids) == len(set(ids)) == 38
    assert set(ids) == set(nodes)
    for n in nodes.values():
        for field in ("title", "status_label", "body", "data", "boundary", "source"):
            assert n[field]
            if lang == "en":
                assert not re.search(r"[\u4e00-\u9fff]", n[field])
        assert (ROOT / n["source"]).is_file()
        assert n["related"] and set(n["related"]) <= set(nodes)
        if n["formula"]:
            assert n["reading"]
            if lang == "en":
                assert not re.search(r"[\u4e00-\u9fff]", n["reading"])
        if n["chapter"]:
            get_model_guide(lang, n["chapter"])
        for field in ("target", "chapter_url"):
            if n.get(field):
                assert parse_qs(urlsplit(n[field]).query)["lang"] == [lang]


def test_public_only_and_no_shared_mutation():
    overview = get_research_overview("en")
    serialized = json.dumps(overview)
    for secret in ("/Users/", "/Volumes/", "pff-local", "pff_local_audit", "gameEventId", "visibility_mask"):
        assert secret not in serialized
    nodes = {n["id"]: n for n in overview["nodes"]}
    assert nodes["pff"]["status"] == "boundary"
    assert not nodes["pff"]["target"]
    assert nodes["duration"]["status"] == "local" and not nodes["duration"]["target"]
    assert nodes["increment"]["status"] == nodes["value"]["status"] == "proposed"
    assert "unverified" in nodes["cuts"]["boundary"]
    assert "2/190" in nodes["classification"]["body"]
    assert "not physical forces" in nodes["forces"]["boundary"]
    overview["nodes"][0]["body"] = "mutated"
    assert get_research_overview("en")["nodes"][0]["body"] != "mutated"


@pytest.mark.parametrize("lang", ["zh-CN", "en"])
def test_read_only_route_and_navigation(lang):
    with TestClient(app) as client:
        response = client.get("/research/overview", params={"lang": lang})
        assert response.status_code == 200
        html = response.text
        assert html.count('data-node="') == 38
        assert 'id="ro-content"' in html
        assert f'/research/overview?lang={lang}' in html
        assert "<form" not in html and "localStorage" not in html
        assert client.post("/research/overview", json={"opinion": "test"}).status_code == 405
        assert client.get("/research/models?chapter=bridge-scope&lang=" + lang).status_code == 200


def test_source_does_not_access_personal_stores_or_models():
    content = (ROOT / "backend/app/research_overview.py").read_text()
    assert "sqlite" not in content and "open(" not in content
    js = (ROOT / "frontend/static/js/research-overview.js").read_text()
    assert "localStorage" not in js and "fetch(" not in js
    assert "innerHTML" not in js
