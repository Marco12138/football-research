"""Small contract tests for strong-null evaluation scripts."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_script(name: str):
    """Load one analysis script without running its command-line entrypoint."""
    path = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_uncertainty_radius_keys_match_empirical_output_contract() -> None:
    """Nominal coverage must resolve to p50, p80, and p95 keys."""
    module = _load_script("evaluate_strong_null_uncertainty")
    assert [module._radius_key(value) for value in (0.5, 0.8, 0.95)] == [
        "p50", "p80", "p95"
    ]
