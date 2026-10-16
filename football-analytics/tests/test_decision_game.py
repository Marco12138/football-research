"""Decision practice must not become an outcome-leaking or scientific scoring tool."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from football_analytics import decision_game as game
from backend.app.api import decision_game as api
from backend.app.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def cases() -> list[dict]:
    """Use only the already verified eight-case fixture, not new raw matches."""
    return [json.loads(p.read_text()) for p in sorted((ROOT/"outputs/player_view/20261014-player-view-v1b/cases").glob("sc-*.json"))]


def test_all_eight_choices_are_current_unique_and_target_is_covered():
    data = cases(); assert len(data) == 8
    for case in data:
        q = game.question(case); ids = [p["id"] for p in q["options"]]
        assert len(ids) == len(set(ids)) == 10
        result = game.comparison(case, ids[0])
        assert result["status"] == "comparable"
        assert result["actual_player_id"] in ids
        assert result["random_credit"] == .1
        assert len(result["rules"]) == 3


def test_future_and_supplier_values_cannot_change_question():
    case = cases()[0]; before = game.question(case)
    changed = deepcopy(case); changed["outcome"] = {"targeted_name": "SECRET", "options": []}
    for frame in changed["frames"]:
        if frame["timestamp"] > changed["t0"]:
            frame["ball"] = None; frame["players"] = []
    assert game.question(changed) == before
    serialized = json.dumps(before)
    for key in ("targeted", "received", "vendor", "lane_clearance", "rules", "outcome", "lead_to_shot"):
        assert key not in serialized


@pytest.mark.parametrize("selection", ["hold", "uncertain"])
def test_abstention_not_scored_as_wrong(selection):
    result = game.comparison(cases()[0], selection)
    assert result["agreement"] is None and not result["scored"]


def test_unavailable_truth_is_not_manufactured():
    case = cases()[0]; case["outcome"]["options"] = []
    result = game.comparison(case, game.question(case)["options"][0]["id"])
    assert result["status"] == "label_unavailable_or_outside_current_choices"
    assert result["agreement"] is None
    with pytest.raises(ValueError): game.comparison(case, "made-up")


@pytest.fixture
def client(tmp_path):
    """Only the temporary QA namespace receives test opinions."""
    app = FastAPI(); app.state.settings = replace(Settings.from_environment(), project_root=ROOT, var_dir=tmp_path, serverless=False)
    app.include_router(api.router)
    with TestClient(app) as client: yield client


def test_lock_binding_idempotency_and_no_research_writes(client):
    base = "/api/football/research/decision-game"; catalog = client.get(base).json()
    assert len(catalog["cases"]) == 8
    url = base+"/rounds/sc-8_10"; q = client.get(url).json()
    payload = {"session_id": str(uuid4()), "attempt_id": str(uuid4()), "input_sha256": q["input_sha256"],
               "selected_id": q["options"][0]["id"], "elapsed_seconds": 5, "reason": "QA only"}
    assert client.post(url+"/answer", json=payload|{"input_sha256": "0"*64}).status_code == 409
    response = client.post(url+"/answer", json=payload); assert response.status_code == 200
    assert response.json() == client.post(url+"/answer", json=payload).json()
    assert client.post(url+"/answer", json=payload|{"selected_id": "hold"}).status_code == 409
    assert max(f["timestamp"] for f in response.json()["replay"]["frames"]) > q["t0"]
    root = client.app.state.settings.var_dir
    saved = list((root/"decision_game").rglob("*.json")); assert len(saved) == 1
    record = json.loads(saved[0].read_text()); assert record["research_evidence"] is False
    assert record["binding"]["observer_id"] == q["carrier_id"]
    assert not (root/"player_view").exists()


def test_public_game_is_browser_only_and_never_writes_records(client):
    client.app.state.settings = replace(client.app.state.settings, serverless=True)
    base = "/api/football/research/decision-game"
    assert client.get(base).json()["storage"] == "browser_only"
    url = base+"/rounds/sc-8_10"; q = client.get(url).json()
    payload = {"input_sha256": q["input_sha256"]}
    response = client.post(url+"/reveal", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["storage"] == "browser_only"
    assert not {"selected_id", "agreement", "scored"} & body["evidence"].keys()
    assert len(body["replay"]["frames"]) == 41
    assert client.post(url+"/reveal", json={"input_sha256": "0"*64}).status_code == 409
    for field in ("selected_id", "reason", "session_id", "attempt_id", "assisted", "seen_before", "elapsed_seconds"):
        assert client.post(url+"/reveal", json=payload|{field: "PRIVATE"}).status_code == 422
    answer = payload | {"session_id": str(uuid4()), "attempt_id": str(uuid4()), "selected_id": "hold", "elapsed_seconds": 5, "reason": "PRIVATE"}
    assert client.post(url+"/answer", json=answer).status_code == 403
    assert not list(client.app.state.settings.var_dir.rglob("*.json"))


def test_public_reveal_evidence_same_for_all_players(client):
    url = "/api/football/research/decision-game/rounds/sc-8_10"
    q = client.get(url).json()
    evidence = client.post(url+"/reveal", json={"input_sha256": q["input_sha256"]}).json()["evidence"]
    case = next(c for c in cases() if c["case_id"] == "sc-8_10")
    for option in q["options"]:
        result = game.comparison(case, option["id"])
        assert evidence == {k: v for k, v in result.items() if k not in {"selected_id", "scored", "agreement"}}


def test_game_client_rules():
    node = os.getenv("NODE_BINARY")
    if not node: pytest.skip("NODE_BINARY required")
    subprocess.run([node, str(ROOT/"tests/decision_game_core.mjs")], check=True, capture_output=True, text=True)
