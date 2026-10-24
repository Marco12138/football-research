"""Release privacy and size gates are tested without private input files."""
import importlib.util
import gzip
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("public_release", ROOT / "scripts/public_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def fixture_app(tmp_path):
    root = tmp_path / "football-analytics"
    root.mkdir()
    (root / "release").mkdir()
    (root / "scripts").mkdir()
    (root / "scripts/public_release.py").write_text("# fixture\n")
    (root / ".python-version").write_text("3.12\n")
    (root / "vercel.json").write_text(json.dumps({"git": {"deploymentEnabled": False}}))
    (root / "api").mkdir()
    (root / "api/index.py").write_text("app = None\n")
    manifest = {"schema_version": 1, "files": {
        "api/index.py": release.digest((root / "api/index.py").read_bytes())}}
    (root / release.MANIFEST).write_text(json.dumps(manifest))
    release.write_rules(root)
    return root


@pytest.mark.parametrize("name", ["../secrets.json", "/tmp/data", "var/reviews.sqlite", ".env.production",
    "outputs/pff_local_audit/run/frames.json", "data/downloads/match.json", "public/reviews/a.json",
    "public/decision-practice-user.json", "private/case.json", "foo\\bar", "a/*", "a//b", "session-a.json"])
def test_private_paths_denied(name):
    assert not release.safe_path(name)


def test_whitelist_matches_gitignore_semantics_and_excludes_neighbors(tmp_path):
    root = fixture_app(tmp_path)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    candidates = ["football-analytics/api/index.py", "football-analytics/api/new-private.json",
        "football-analytics/var/reviews.db", "football-analytics/outputs/pff_local_audit/run/data.json",
        "football-analytics/.env", "personal-practice.json", "data/player.json"]
    result = subprocess.run(["git", "-C", str(tmp_path), "-c", "core.excludesFile=" + str(tmp_path / ".vercelignore"),
        "check-ignore", "--no-index", "--stdin"], input="\n".join(candidates), text=True, capture_output=True)
    assert result.returncode == 0
    assert result.stdout.splitlines() == candidates[1:]
    assert release.verify(root, check_root_ignore=True)["status"] == "passed"
    # Vercel's walker checks "api", not "api/", before descending into it.
    assert "!/api" in (root / ".vercelignore").read_text().splitlines()


def test_content_drift_and_source_budget(tmp_path, monkeypatch):
    root = fixture_app(tmp_path)
    monkeypatch.setattr(release, "SOURCE_LIMIT", 1)
    with pytest.raises(ValueError, match="exceeds budget"):
        release.verify(root)
    (root / "api/index.py").write_text("private_data = 1\n")
    with pytest.raises(ValueError, match="hash changed"):
        release.verify(root)


def test_symlink_source_denied(tmp_path):
    root = fixture_app(tmp_path)
    data = (root / "api/index.py").read_bytes()
    (root / "api/index.py").unlink()
    external = tmp_path / "external.py"
    external.write_bytes(data)
    (root / "api/index.py").symlink_to(external)
    with pytest.raises(ValueError, match="Symlink"):
        release.verify(root)


def test_stage_uses_committed_bytes_and_ignores_dirty_private_files(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    root = fixture_app(repo)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "fixture"], check=True)
    (root / "api/index.py").write_text("dirty = True\n")
    (root / "private.json").write_text("private")
    result = release.stage(repo, "HEAD", tmp_path / "stage")
    assert result["status"] == "passed"
    assert (tmp_path / "stage/football-analytics/api/index.py").read_text() == "app = None\n"
    assert not (tmp_path / "stage/football-analytics/private.json").exists()
    assert (root / "api/index.py").read_text() == "dirty = True\n"


def test_output_counts_real_bytes_and_detects_private_artifacts(tmp_path, monkeypatch):
    root = fixture_app(tmp_path)
    output = tmp_path / "output"
    function = output / "functions/api/index.func"
    (function / "api").mkdir(parents=True)
    (function / "api/index.py").write_bytes((root / "api/index.py").read_bytes())
    (function / "_vendor").mkdir()
    (function / "_vendor/library.so").write_bytes(b"0" * 100)
    result = release.check_output(output, root)
    assert result["functions"][0]["bytes"] == 111
    monkeypatch.setattr(release, "FUNCTION_LIMIT", 110)
    with pytest.raises(ValueError, match="exceeds budget"):
        release.check_output(output, root)
    (function / "api/private.json").write_text("private")
    with pytest.raises(ValueError, match="Unapproved"):
        release.check_output(output, root)


def test_empty_output_and_static_injection_denied(tmp_path):
    root = fixture_app(tmp_path)
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="No built functions"):
        release.check_output(output, root)
    function = output / "functions/api/index.func"
    (function / "api").mkdir(parents=True)
    (function / "api/index.py").write_bytes((root / "api/index.py").read_bytes())
    (output / "static").mkdir()
    (output / "static/private.json").write_text("private")
    with pytest.raises(ValueError, match="Unapproved public asset"):
        release.check_output(output, root)


def test_frozen_repository_manifest_and_rules():
    assert release.verify(ROOT, check_root_ignore=True)["status"] == "passed"
    manifest = release.load_manifest(ROOT)
    assert len(manifest["files"]) > 1000
    assert all(release.safe_path(name) for name in manifest["files"])
    assert "outputs/pff_local_audit" not in "\n".join(manifest["files"])


def test_every_packed_replay_matches_unchanged_frozen_original():
    manifest = release.load_manifest(ROOT)
    assert len(manifest["compressed_sources"]) >= 60
    for source, entry in manifest["compressed_sources"].items():
        raw = (ROOT / source).read_bytes()
        assert release.digest(raw) == entry["source_sha256"]
        assert gzip.decompress((ROOT / entry["path"]).read_bytes()) == raw


def test_missing_application_file_is_not_a_successful_small_bundle(tmp_path):
    root = fixture_app(tmp_path)
    output = tmp_path / "output"
    (output / "functions/api/index.func").mkdir(parents=True)
    with pytest.raises(ValueError, match="Missing"):
        release.check_output(output, root)


def test_only_known_packaging_metadata_is_allowed_and_counted(tmp_path):
    root = fixture_app(tmp_path)
    output = tmp_path / "output"
    function = output / "functions/api/index.func"
    (function / "api").mkdir(parents=True)
    (function / "api/index.py").write_bytes((root / "api/index.py").read_bytes())
    for name in release.BUILD_METADATA:
        path = function / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"metadata")
    assert release.check_output(output, root)["functions"][0]["bytes"] == 11 + 5 * 8
    (path.parent / "private.json").write_text("private")
    with pytest.raises(ValueError, match="Unapproved"):
        release.check_output(output, root)


def test_live_receipt_checks_size_and_exact_manifest(tmp_path, monkeypatch):
    root = fixture_app(tmp_path)
    receipt = {"status": "passed", "function_bytes": 123,
               "manifest_sha256": release.digest((root / release.MANIFEST).read_bytes())}
    monkeypatch.setattr(release.subprocess, "check_output", lambda args: json.dumps(receipt).encode())
    assert release.check_live("https://football-research-test.vercel.app", "vercel", root)["function_bytes"] == 123
    receipt["function_bytes"] = release.FUNCTION_LIMIT + 1
    with pytest.raises(ValueError, match="does not pass"):
        release.check_live("https://football-research-test.vercel.app", "vercel", root)
    with pytest.raises(ValueError, match="exact"):
        release.check_live("https://unrelated.example", "vercel", root)
