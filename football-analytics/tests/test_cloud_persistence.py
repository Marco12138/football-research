"""Cloud persistence behavior without contacting external services."""

from __future__ import annotations

from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
import time

import pytest

from backend.app.cloud_persistence import CloudPersistenceClient
from backend.app.settings import Settings


def test_review_limit_is_forwarded_through_repository(monkeypatch):
    """All 120 judgments must reach the aggregate rather than a truncated first 100."""
    from backend.app.repositories.analyses import AnalysisRepository
    calls = []

    def fake_request(method, url, **kwargs):
        """Model the gateway's explicit response limit."""
        calls.append(kwargs["params"])
        return _Response({"feedback": [{"feedback_id": str(i), "created_at": "2026-09-20T00:00:00"}
                                      for i in range(min(120, kwargs["params"]["limit"]))]})

    monkeypatch.setattr("backend.app.cloud_persistence.requests.request", fake_request)
    cloud = CloudPersistenceClient("https://storage.example", "secret")
    repo = AnalysisRepository(None, cloud)
    assert len(repo.list_feedback("qa", 1, limit=1000)) == 120
    assert calls == [{"revision": 1, "limit": 1000}]
    cloud.list_feedback("qa", None, limit=9000)
    assert calls[-1] == {"limit": 1000}


def test_failed_cloud_review_does_not_block_retry(tmp_path, monkeypatch):
    """A cloud failure rolls back the ephemeral record instead of creating a false duplicate."""
    import requests
    from backend.app.database import create_database
    from backend.app.repositories.analyses import AnalysisRepository
    engine, sessions = create_database(f"sqlite:///{tmp_path / 'qa.db'}")
    cloud = CloudPersistenceClient("https://storage.example", "secret")
    repo = AnalysisRepository(sessions, cloud)

    def fail(payload):
        """Simulate an unavailable durable store."""
        raise requests.ConnectionError("test unavailable")

    monkeypatch.setattr(cloud, "put_feedback", fail)
    args = ("unique", "qa", 1, "case", 0., 6., {"offball_review": {}}, "offball_review", "test")
    with pytest.raises(requests.ConnectionError):
        repo.create_feedback(*args)
    assert AnalysisRepository(sessions).list_feedback("qa") == []
    monkeypatch.setattr(cloud, "put_feedback", lambda payload: None)
    assert repo.create_feedback(*args).feedback_id == "unique"
    assert len(AnalysisRepository(sessions).list_feedback("qa")) == 1
    engine.dispose()


def test_cloud_gateway_sql_contracts():
    """Run the actual Worker against local SQLite without touching cloud research records."""
    import os
    from pathlib import Path
    import shutil
    import subprocess
    node = os.environ.get("NODE_BINARY") or shutil.which("node")
    if not node:
        pytest.skip("Set NODE_BINARY for gateway JavaScript contracts")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([node, "--test", str(root / "tests/cloud_feedback.test.cjs")],
                            capture_output=True, text=True, timeout=30, cwd=root)
    assert result.returncode == 0, result.stdout + result.stderr


@dataclass
class _Response:
    """Minimal requests response used by pagination tests."""

    payload: dict
    status_code: int = 200

    def json(self):
        """Return the configured JSON body."""
        return self.payload

    def raise_for_status(self):
        """Match successful requests.Response behavior."""
        return None


def test_r2_object_listing_follows_all_cursors(monkeypatch):
    """A revision with more than 1000 objects must restore completely."""
    calls = []
    responses = iter(
        [
            _Response(
                {
                    "objects": [{"key": "analyses/a/one"}],
                    "truncated": True,
                    "cursor": "next-page",
                }
            ),
            _Response(
                {
                    "objects": [{"key": "analyses/a/two"}],
                    "truncated": False,
                    "cursor": None,
                }
            ),
        ]
    )

    def fake_request(method, url, **kwargs):
        calls.append(kwargs.get("params"))
        return next(responses)

    monkeypatch.setattr("backend.app.cloud_persistence.requests.request", fake_request)
    client = CloudPersistenceClient("https://storage.example", "secret")

    assert [row["key"] for row in client.list_objects("analyses/a/")] == [
        "analyses/a/one",
        "analyses/a/two",
    ]
    assert calls == [
        {"prefix": "analyses/a/"},
        {"prefix": "analyses/a/", "cursor": "next-page"},
    ]


def test_serverless_writes_require_complete_cloudflare_configuration(tmp_path):
    """A provider label alone must never enable durable public writes."""
    incomplete = Settings(
        project_root=tmp_path,
        var_dir=tmp_path / "var",
        database_url=f"sqlite:///{tmp_path / 'local.db'}",
        cors_origins=(),
        serverless=True,
        cloud_storage_backend="cloudflare",
    )
    complete = Settings(
        project_root=tmp_path,
        var_dir=tmp_path / "var",
        database_url=f"sqlite:///{tmp_path / 'cloud.db'}",
        cors_origins=(),
        serverless=True,
        cloud_storage_backend="cloudflare",
        cloud_gateway_url="https://storage.example",
        cloud_gateway_token="secret",
    )

    assert incomplete.cloud_writes_enabled is False
    assert complete.cloud_writes_enabled is True


def test_cloud_sync_preserves_all_files_with_bounded_concurrency(tmp_path, monkeypatch):
    """Concurrency changes transport only, never the artifact set or bytes."""
    for index in range(12):
        (tmp_path / f"{index}.json").write_text(str(index))
    client = CloudPersistenceClient("https://storage.example", "secret")
    lock = Lock()
    state = {"active": 0, "peak": 0}
    seen = {}

    def put(key, path):
        """Record worker overlap and uploaded bytes."""
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
        time.sleep(0.01)
        with lock:
            seen[key] = path.read_text()
            state["active"] -= 1

    monkeypatch.setattr(client, "put_file", put)
    assert client.sync_tree(tmp_path, "analyses/test") == 12
    assert seen == {f"analyses/test/{index}.json": str(index) for index in range(12)}
    assert 1 < state["peak"] <= 4


def test_cloud_sync_does_not_hide_failed_upload(tmp_path, monkeypatch):
    """An incomplete cloud revision must not be reported as synced."""
    (tmp_path / "result.json").write_text("{}")
    client = CloudPersistenceClient("https://storage.example", "secret")

    def fail(*args):
        """Simulate a failed storage request."""
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(client, "put_file", fail)
    with pytest.raises(RuntimeError, match="storage unavailable"):
        client.sync_tree(tmp_path, "analyses/test")


def test_chunk_offload_preserves_bytes_before_eviction(tmp_path, monkeypatch):
    """Offloading changes storage location, not frame contents or ordering."""
    from backend.app.services.analysis import _offload_saved_chunk
    path = tmp_path / "tracking-00001.json"
    payload = b'{"frames":[{"timestamp":1.2},{"timestamp":1.3}]}'
    path.write_bytes(payload)
    client = CloudPersistenceClient("https://storage.example", "secret")
    saved = {}
    monkeypatch.setattr(client, "put_file", lambda key, source: saved.update({key: source.read_bytes()}))
    _offload_saved_chunk(client, path, "analyses/a/chunk.json")
    assert saved["analyses/a/chunk.json"] == payload
    assert not path.exists()


def test_failed_chunk_offload_retains_local_copy(tmp_path, monkeypatch):
    """A network failure cannot cause deletion of an unpersisted chunk."""
    from backend.app.services.analysis import _offload_saved_chunk
    path = tmp_path / "chunk.json"
    path.write_text("{}")
    client = CloudPersistenceClient("https://storage.example", "secret")

    def fail(*args):
        """Simulate storage refusing the chunk."""
        raise RuntimeError("unavailable")

    monkeypatch.setattr(client, "put_file", fail)
    with pytest.raises(RuntimeError):
        _offload_saved_chunk(client, path, "analyses/a/chunk.json")
    assert path.read_text() == "{}"


def test_concurrent_downloads_have_independent_atomic_files(tmp_path, monkeypatch):
    """Two cold requests for one artifact cannot consume each other's temp file."""
    barrier = Barrier(2)

    class Response:
        """Synchronize both downloads after their output files are opened."""
        status_code = 200

        def iter_content(self, chunk_size):
            """Return identical immutable object bytes from overlapping requests."""
            barrier.wait(timeout=5)
            yield b"complete artifact"

        def close(self):
            """Match the streaming response cleanup interface."""

    client = CloudPersistenceClient("https://storage.example", "secret")
    monkeypatch.setattr(client, "_request", lambda *args, **kwargs: Response())
    destination = tmp_path / "figure.png"
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(client.get_file, "figure.png", destination) for _ in range(2)]
        assert all(future.result(timeout=10) for future in futures)
    assert destination.read_bytes() == b"complete artifact"
    assert list(tmp_path.iterdir()) == [destination]


def test_failed_download_preserves_previous_artifact(tmp_path, monkeypatch):
    """An interrupted stream leaves no partial artifact or orphan temp file."""
    closed = []

    class Response:
        """Fail after one downloaded chunk."""
        status_code = 200

        def iter_content(self, chunk_size):
            """Simulate a connection closing mid-object."""
            yield b"partial"
            raise RuntimeError("stream interrupted")

        def close(self):
            """Record cleanup of the failed streaming response."""
            closed.append(True)

    client = CloudPersistenceClient("https://storage.example", "secret")
    monkeypatch.setattr(client, "_request", lambda *args, **kwargs: Response())
    destination = tmp_path / "figure.png"
    destination.write_bytes(b"previous artifact")
    with pytest.raises(RuntimeError, match="stream interrupted"):
        client.get_file("figure.png", destination)
    assert destination.read_bytes() == b"previous artifact"
    assert list(tmp_path.iterdir()) == [destination]
    assert closed == [True]


def test_absent_download_closes_response(tmp_path, monkeypatch):
    """An R2 404 is explicit and does not create a local file."""
    closed = []

    class Response:
        """Minimal absent-object streaming response."""
        status_code = 404

        def close(self):
            """Record socket cleanup."""
            closed.append(True)

    client = CloudPersistenceClient("https://storage.example", "secret")
    monkeypatch.setattr(client, "_request", lambda *args, **kwargs: Response())
    assert client.get_file("missing.png", tmp_path / "missing.png") is False
    assert not list(tmp_path.iterdir())
    assert closed == [True]
