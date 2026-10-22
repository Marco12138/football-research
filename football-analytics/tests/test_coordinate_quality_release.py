"""Public release paths exclude private observations and user records."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_code_only_release_boundary(monkeypatch):
    """Exercise the allow-list without requiring or reading private data."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("coordinate_release", ROOT / "scripts/prepare_coordinate_quality_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in module.CHANGES:
        assert module.public_path(name)
        assert not name.startswith(("outputs/", "data/", "public/"))
    for name in ("outputs/pff_local_audit/run/clip.json", "var/reviews.sqlite",
                 "data/downloads/raw.json", "../private.json", ".env", "decision-practice-user.json"):
        assert not module.public_path(name)
    assert "docs/releases/2026-10-22-coordinate-quality.md" in module.CHANGES
