"""Authenticated Cloudflare R2/D1 persistence for stateless deployments."""

from __future__ import annotations

from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import mimetypes
from pathlib import Path
from tempfile import NamedTemporaryFile
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

import requests


class CloudPersistenceClient:
    """Call the private Cloudflare storage gateway with bounded timeouts."""

    def __init__(self, base_url: str, token: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = {"authorization": f"Bearer {token}"}

    def health(self) -> dict[str, Any]:
        """Return gateway health without exposing credentials."""
        return self._request("GET", "/health", authenticated=False).json()

    def put_analysis(self, payload: dict[str, Any]) -> None:
        """Upsert one complete analysis metadata payload in D1."""
        self._request("PUT", f"/analyses/{quote(payload['analysis_id'])}", json=payload)

    def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        """Load one analysis metadata payload from D1."""
        response = self._request("GET", f"/analyses/{quote(analysis_id)}", allow_404=True)
        return None if response.status_code == 404 else response.json()

    def list_analyses(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return recent cloud analysis metadata records."""
        return self._request("GET", "/analyses", params={"limit": limit}).json()["analyses"]

    def put_feedback(self, payload: dict[str, Any]) -> None:
        """Upsert one qualitative review in D1."""
        self._request("PUT", f"/feedback/{quote(payload['feedback_id'])}", json=payload)

    def list_feedback(self, analysis_id: str, revision: int | None, limit: int = 100) -> list[dict[str, Any]]:
        """Return cloud feedback for one analysis and optional revision."""
        params = {"limit": max(1, min(int(limit), 1000))}
        if revision is not None:
            params["revision"] = revision
        return self._request(
            "GET", f"/analyses/{quote(analysis_id)}/feedback", params=params
        ).json()["feedback"]

    def put_file(self, key: str, path: Path) -> None:
        """Upload one private artifact to R2 through the gateway."""
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        with path.open("rb") as handle:
            self._request(
                "PUT",
                f"/objects/{quote(key, safe='/')}",
                data=handle,
                headers={"content-type": content_type},
            )

    def get_file(self, key: str, destination: Path) -> bool:
        """Download one R2 object atomically; return false when absent."""
        response = self._request(
            "GET", f"/objects/{quote(key, safe='/')}", allow_404=True, stream=True
        )
        pending: Path | None = None
        try:
            if response.status_code == 404:
                return False
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Cold requests may restore the same immutable object concurrently.
            with NamedTemporaryFile(
                dir=destination.parent,
                prefix=f".{destination.name}.",
                suffix=".cloud-pending",
                delete=False,
            ) as handle:
                pending = Path(handle.name)
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        handle.write(chunk)
            pending.replace(destination)
            return True
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)
            response.close()

    def list_objects(self, prefix: str) -> list[dict[str, Any]]:
        """List R2 object metadata under one controlled prefix."""
        objects: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params = {"prefix": prefix}
            if cursor:
                params["cursor"] = cursor
            payload = self._request("GET", "/objects", params=params).json()
            objects.extend(payload["objects"])
            if not payload.get("truncated"):
                return objects
            cursor = payload.get("cursor")
            if not cursor:
                raise RuntimeError("Cloudflare R2 listing was truncated without a cursor.")

    def sync_tree(self, root: Path, prefix: str) -> int:
        """Upload every file with four bounded workers; propagate any failure."""
        if not root.exists():
            return 0
        paths = sorted(item for item in root.rglob("*") if item.is_file())
        keys = [f"{prefix.rstrip('/')}/{path.relative_to(root).as_posix()}" for path in paths]
        logging.getLogger("uvicorn.error").info("Cloud sync: %s files under %s", len(paths), prefix)
        with ThreadPoolExecutor(max_workers=4) as executor:
            for _ in executor.map(self.put_file, keys, paths):
                pass
        logging.getLogger("uvicorn.error").info("Cloud sync completed: %s", prefix)
        return len(paths)

    def restore_prefix(self, prefix: str, destination: Path) -> int:
        """Restore every object under prefix into a local runtime directory."""
        count = 0
        normalized = prefix.rstrip("/") + "/"
        for item in self.list_objects(normalized):
            key = str(item["key"])
            relative = key.removeprefix(normalized)
            if not relative or ".." in Path(relative).parts:
                continue
            if self.get_file(key, destination / relative):
                count += 1
        return count

    def _request(
        self,
        method: str,
        path: str,
        *,
        authenticated: bool = True,
        allow_404: bool = False,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> requests.Response:
        request_headers = dict(self.headers if authenticated else {})
        request_headers.update(headers or {})
        response = requests.request(
            method,
            self.base_url + path,
            headers=request_headers,
            timeout=self.timeout,
            **kwargs,
        )
        if allow_404 and response.status_code == 404:
            return response
        response.raise_for_status()
        return response


def record_to_cloud_payload(record: Any) -> dict[str, Any]:
    """Serialize a local SQLAlchemy-like analysis record for D1."""
    return {
        "analysis_id": record.analysis_id,
        "status": record.status,
        "source": record.source,
        "latest_revision": int(record.latest_revision),
        "inputs_json": record.inputs_json or {},
        "match_json": record.match_json or {},
        "capabilities_json": record.capabilities_json or {},
        "segment_json": record.segment_json or {},
        "model_params_json": record.model_params_json or {},
        "error_message": record.error_message,
        "created_at": record.created_at.isoformat(),
        "updated_at": record.updated_at.isoformat(),
    }


def cloud_payload_to_record(payload: dict[str, Any]) -> SimpleNamespace:
    """Create the record interface expected by AnalysisService."""
    values = dict(payload)
    for key in ("created_at", "updated_at"):
        value = values.get(key)
        values[key] = datetime.fromisoformat(value) if isinstance(value, str) else value
    return SimpleNamespace(**values)


def feedback_to_cloud_payload(record: Any) -> dict[str, Any]:
    """Serialize one feedback record for D1."""
    return {
        "feedback_id": record.feedback_id,
        "analysis_id": record.analysis_id,
        "revision": int(record.revision),
        "frame_id": record.frame_id,
        "start_time": record.start_time,
        "end_time": record.end_time,
        "model_params_json": record.model_params_json or {},
        "rating": record.rating,
        "notes": record.notes,
        "created_at": record.created_at.isoformat(),
    }


def cloud_payload_to_feedback(payload: dict[str, Any]) -> SimpleNamespace:
    """Create the feedback interface expected by response builders."""
    values = dict(payload)
    value = values.get("created_at")
    values["created_at"] = datetime.fromisoformat(value) if isinstance(value, str) else value
    return SimpleNamespace(**values)
