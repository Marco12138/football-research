"""Cloud persistence behavior without contacting external services."""

from __future__ import annotations

from dataclasses import dataclass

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
