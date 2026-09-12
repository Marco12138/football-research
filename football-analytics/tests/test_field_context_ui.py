"""Analysis UI contract tests without publishing or modifying saved analyses."""

import os
from pathlib import Path
import shutil
import subprocess

from fastapi.testclient import TestClient
import pytest

from backend.app.main import app

ROOT = Path(__file__).resolve().parents[1]


def test_analysis_template_keeps_context_in_both_views() -> None:
    """Metadata context and rendering modules must load before analysis code."""
    response = TestClient(app).get("/analyses/ui-contract-test?lang=zh-CN")
    assert response.status_code == 200
    html = response.text
    assert 'id="analysis-context"' in html
    assert 'id="defensive-model-context"' in html
    assert 'id="configured-comparison-status"' in html
    assert html.index("field-rendering.js") < html.index("analysis.js?v=")
    assert html.index("analysis-context.js") < html.index("analysis.js?v=")
    assert 'class="analysis-context research-only"' not in html


def test_field_rendering_javascript_contracts() -> None:
    """Run actual JavaScript transforms, not text-only assertions."""
    node = os.environ.get("NODE_BINARY") or shutil.which("node")
    if not node:
        pytest.skip("Set NODE_BINARY to run the JavaScript rendering contracts")
    result = subprocess.run(
        [node, "--test", str(ROOT / "tests/field_rendering.test.cjs")],
        capture_output=True, text=True, timeout=30, cwd=ROOT,
    )
    assert result.returncode == 0, result.stdout + result.stderr
