"""Coach-first information architecture regression tests."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app


PROJECT_ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)


def test_analysis_page_defaults_to_coach_layer_without_removing_research() -> None:
    """Keep coach decisions first while preserving every advanced workspace."""
    response = client.get("/analyses/example-analysis")

    assert response.status_code == 200
    assert 'id="coach-view-toggle"' in response.text
    assert 'id="research-view-toggle"' in response.text
    assert 'id="coach-decision-cards"' in response.text
    assert 'id="open-research-view"' in response.text
    assert 'class="content-section research-only" id="event-value-section"' in response.text
    assert 'id="defensive-interaction-panel"' in response.text
    assert 'id="feedback-form"' in response.text


def test_brief_is_decision_first_and_uses_compact_summary_response() -> None:
    """Avoid downloading the full event collection for a one-page brief."""
    response = client.get("/analyses/example-analysis/brief")
    script = (PROJECT_ROOT / "frontend/static/js/brief.js").read_text(
        encoding="utf-8"
    )

    assert response.status_code == 200
    assert 'class="brief-priority"' in response.text
    assert "决策摘要" in response.text
    assert 'class="brief-evidence"' in response.text
    assert "/results/summary" in script
    assert ".slice(0, 2)" in script


def test_public_snapshot_has_same_two_layer_product_structure() -> None:
    """Keep the Vercel snapshot aligned with the local product hierarchy."""
    html = (PROJECT_ROOT / "vercel_frontend/index.html").read_text(
        encoding="utf-8"
    )
    script = (PROJECT_ROOT / "vercel_frontend/app.js").read_text(
        encoding="utf-8"
    )

    assert 'class="coach-mode"' in html
    assert 'id="priority-cards"' in html
    assert 'data-view="coach"' in html
    assert 'data-view="research"' in html
    assert "function renderPriorities" in script
    assert "function setView" in script


def test_new_translation_catalog_is_valid_and_complete() -> None:
    """Require both supported languages for the new decision-copy keys."""
    messages = json.loads(
        (PROJECT_ROOT / "frontend/static/i18n/messages.json").read_text(
            encoding="utf-8"
        )
    )
    for key in (
        "coach.observation",
        "coach.evidence",
        "coach.trainingQuestion",
        "coach.openReplay",
        "coach.evidenceLevel.freezeFrame",
    ):
        assert set(messages[key]) == {"zh-CN", "en"}

