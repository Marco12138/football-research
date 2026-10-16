"""Display-only pose regression; analytical inputs stay outside the renderer."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest


def test_presentation_pose_invariants() -> None:
    """Run causal gait, gaps, stable identity and root-position invariants."""
    node = os.environ.get("NODE_BINARY") or shutil.which("node")
    if not node:
        pytest.skip("Node runtime is required for presentation unit checks")
    subprocess.run([node, str(Path(__file__).with_name("player_presentation_core.mjs"))], check=True)
