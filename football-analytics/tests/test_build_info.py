"""Tests for visible runtime build provenance."""

from __future__ import annotations

from pathlib import Path

from backend.app.build_info import collect_build_info


def test_build_info_has_version_commit_state_and_model_digest() -> None:
    """The page fingerprint should identify code even in a dirty checkout."""
    root = Path(__file__).resolve().parents[1]
    info = collect_build_info(root)
    assert info["app_version"] == "0.3.2"
    assert len(info["git_commit"]) >= 7
    assert info["git_dirty"] in {True, False, None}
    assert len(info["model_code_digest"]) == 12


def test_base_template_renders_build_fingerprint() -> None:
    """The shared footer must make stale-code execution visible."""
    root = Path(__file__).resolve().parents[1]
    text = (root / "frontend/templates/base.html").read_text(encoding="utf-8")
    assert "build_info.git_commit" in text
    assert "build_info.model_code_digest" in text
