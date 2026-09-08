"""Cloud persistence behavior without contacting external services."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
import time

import pytest

from backend.app.cloud_persistence import CloudPersistenceClient
from backend.app.settings import Settings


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
