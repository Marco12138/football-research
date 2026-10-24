"""Runtime publication receipts contain aggregates, not private records."""
import hashlib
import json

from backend.app.release_audit import audit_release


def fixture(root):
    (root / "release").mkdir()
    (root / "api").mkdir()
    (root / "api/index.py").write_text("app = None\n")
    manifest = {"files": {"api/index.py": hashlib.sha256(b"app = None\n").hexdigest()}}
    (root / "release/public-manifest.json").write_text(json.dumps(manifest))


def test_runtime_size_includes_dependencies_and_keeps_data_private(tmp_path):
    fixture(tmp_path)
    (tmp_path / "_vendor").mkdir()
    (tmp_path / "_vendor/library.so").write_bytes(b"0" * 100)
    result = audit_release(tmp_path)
    assert result["status"] == "passed"
    assert result["function_bytes"] == sum(p.stat().st_size for p in tmp_path.rglob("*") if p.is_file())
    assert str(tmp_path) not in json.dumps(result)
    assert "app = None" not in json.dumps(result)


def test_missing_changed_and_private_files_fail_closed(tmp_path):
    fixture(tmp_path)
    (tmp_path / "api/index.py").write_text("changed\n")
    (tmp_path / "var").mkdir()
    (tmp_path / "var/reviews.db").write_text("test fixture only")
    result = audit_release(tmp_path)
    assert result["status"] == "failed"
    assert result["changed_files"] == result["missing_files"] == result["private_files"] == 1


def test_compiled_only_sources_and_external_links(tmp_path):
    fixture(tmp_path)
    (tmp_path / "api/index.py").unlink()
    (tmp_path / "api/index.pyc").write_bytes(b"compiled fixture")
    assert audit_release(tmp_path)["compiled_source_files"] == 1
    audit_release.cache_clear()
    (tmp_path / "external").symlink_to("/etc/hosts")
    assert audit_release(tmp_path)["status"] == "failed"
    assert audit_release(tmp_path)["external_symlinks"] == 1


def test_runtime_budget_is_fail_closed(tmp_path, monkeypatch):
    fixture(tmp_path)
    monkeypatch.setattr("backend.app.release_audit.FUNCTION_LIMIT", 1)
    assert audit_release(tmp_path)["status"] == "failed"


def test_local_endpoint_does_not_scan_private_workspace(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app.main import app
    monkeypatch.setattr("backend.app.release_audit.audit_release", lambda root: (_ for _ in ()).throw(AssertionError()))
    with TestClient(app) as client:
        assert client.get("/api/football/release-status").status_code == 404
