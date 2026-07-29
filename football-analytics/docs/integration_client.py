"""Minimal external-site client for the football analysis REST contract."""

from __future__ import annotations

import os
import time

import requests


BASE_URL = os.getenv(
    "FOOTBALL_ANALYTICS_BASE_URL",
    "http://127.0.0.1:8000",
).rstrip("/")


def create_sample_analysis() -> dict:
    """Create the pinned sample through the same public endpoint as an external site."""
    response = requests.post(
        f"{BASE_URL}/api/football/analyses",
        data={"sample_id": "leverkusen-dortmund-3895158"},
        timeout=120,
    )
    response.raise_for_status()
    return response.json()


def wait_for_results(analysis_id: str) -> dict:
    """Poll by analysis_id until a result or failure is available."""
    for _ in range(120):
        status = requests.get(
            f"{BASE_URL}/api/football/analyses/{analysis_id}",
            timeout=20,
        ).json()
        if status["status"] == "completed":
            result = requests.get(
                f"{BASE_URL}/api/football/analyses/{analysis_id}/results",
                timeout=30,
            )
            result.raise_for_status()
            return result.json()
        if status["status"] == "failed":
            raise RuntimeError(status["error"])
        time.sleep(1)
    raise TimeoutError("Analysis did not finish within two minutes.")


if __name__ == "__main__":
    created = create_sample_analysis()
    completed = wait_for_results(created["analysis_id"])
    print(completed["analysis_id"], completed["status"], completed["match"])
