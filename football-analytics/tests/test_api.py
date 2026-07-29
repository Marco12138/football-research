"""End-to-end API contract tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.main import app


client = TestClient(app)


def test_analysis_api_and_revision_flow(statsbomb_files) -> None:
    """Create, query, render, report, and recalculate one uploaded match."""
    with (
        statsbomb_files["events"].open("rb") as events,
        statsbomb_files["matches"].open("rb") as matches,
        statsbomb_files["lineups"].open("rb") as lineups,
        statsbomb_files["three_sixty"].open("rb") as three_sixty,
    ):
        response = client.post(
            "/api/football/analyses",
            files={
                "events_file": ("events.json", events, "application/json"),
                "matches_file": ("matches.json", matches, "application/json"),
                "lineups_file": ("lineups.json", lineups, "application/json"),
                "three_sixty_file": (
                    "three-sixty.json",
                    three_sixty,
                    "application/json",
                ),
            },
            data={"match_id": "1", "preset": "full_match"},
        )
    assert response.status_code == 202
    analysis_id = response.json()["analysis_id"]

    status = client.get(f"/api/football/analyses/{analysis_id}")
    assert status.status_code == 200
    assert status.json()["status"] == "completed"
    assert status.json()["revision"] == 1

    result = client.get(f"/api/football/analyses/{analysis_id}/results")
    assert result.status_code == 200
    payload = result.json()
    assert payload["analysis_id"] == analysis_id
    assert payload["match"]["home_team"] == "Home FC"
    assert payload["interaction_field"]["available"] is True
    assert len(payload["visualizations"]) == 5

    figure = client.get(payload["visualizations"][0]["url"])
    assert figure.status_code == 200
    assert figure.headers["content-type"] == "image/png"
    assert len(figure.content) > 1000

    report = client.get(
        f"/api/football/analyses/{analysis_id}/report?format=json"
    )
    assert report.status_code == 200
    assert "markdown" in report.json()

    recalculated = client.post(
        f"/api/football/analyses/{analysis_id}/recalculate",
        json={
            "segment": {
                "preset": "custom",
                "start_second": 10,
                "end_second": 30,
            },
            "interaction_field": {
                "grid_x": 24,
                "grid_y": 16,
                "influence_radius": 8,
            },
        },
    )
    assert recalculated.status_code == 202
    revised_status = client.get(f"/api/football/analyses/{analysis_id}").json()
    assert revised_status["status"] == "completed"
    assert revised_status["revision"] == 2
    revised = client.get(f"/api/football/analyses/{analysis_id}/results").json()
    assert revised["segment"]["start_second"] == 10
    assert revised["interaction_field"]["parameters"]["grid_x"] == 24


def test_unknown_analysis_uses_error_contract() -> None:
    """Return a stable external error envelope for unknown IDs."""
    response = client.get("/api/football/analyses/not-a-real-id")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "analysis_not_found"
