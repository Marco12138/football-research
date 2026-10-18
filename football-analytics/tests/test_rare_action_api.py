"""Publication must retain failures while keeping origin/reveal and personal data separate."""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.app.api import rare_action as api


@pytest.fixture
def client():
    app = FastAPI(); app.state.settings = SimpleNamespace(project_root=Path(__file__).resolve().parents[1])
    app.include_router(api.router)
    return TestClient(app)


def test_all_failure_cases_reveal_explicitly(client):
    root = "/api/football/research/rare-actions"
    response = client.get(root); assert response.status_code == 200
    assert client.get(root, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    s = response.json(); assert len(s["cases"]) == 12
    assert s["external"]["completed_matches"] == s["external"]["locked_matches"] == 10
    for c in s["cases"]:
        assert c["group"] == "diagnostic"
        origin = client.get(root+"/cases/"+c["event_id"]).json()
        assert "reveal" not in origin and "diagnostic_group" not in origin
        assert origin["origin"]["end"] is None
        reveal = client.get(root+"/cases/"+c["event_id"]+"/reveal").json()
        assert reveal["chain"] and reveal["diagnostic_group"]
        assert all(not e["snapshot"]["is_interpolated"] for e in reveal["chain"] if e["snapshot"])


def test_exports_are_read_only(client):
    root = "/api/football/research/rare-actions"
    for name in api.EXPORTS: assert client.get(root+"/files/"+name).status_code == 200
    assert client.get(root+"/files/external_models_frozen.json").status_code == 404
    assert client.get(root+"/cases/unknown").status_code == 404
    assert client.post(root, json={"review": "never write"}).status_code == 405
