"""Public file manifests and offline resolution of allow-listed GitHub links."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from .catalog import DATASET_CATALOG, get_dataset
from .download import _download_plan


def public_import_manifest(dataset_id: str) -> dict[str, Any]:
    """Describe exactly the pinned files downloaded by the existing adapter."""
    descriptor = get_dataset(dataset_id)
    if not descriptor.sample_supported:
        raise ValueError("This catalog entry has no supported match import.")
    items, _, _ = _download_plan(dataset_id, Path("."))
    files = []
    for item in items:
        parts = urlsplit(item.url).path.strip("/").split("/")
        if parts[0] == "media":
            parts = parts[1:]
        owner, repo, revision, *path = parts
        files.append({
            "filename": item.output.name,
            "github_url": f"https://github.com/{owner}/{repo}/blob/{revision}/{'/'.join(path)}",
            "download_url": item.url,
            "source_version": revision,
        })
    first = urlsplit(files[0]["github_url"])
    directory = first.path.replace("/blob/", "/tree/", 1).rsplit("/", 1)[0]
    return {
        "dataset_id": dataset_id,
        "provider_id": descriptor.provider_id,
        "title": descriptor.title,
        "github_match_url": f"https://github.com{quote(directory, safe='/')}",
        "files": files,
        "source_version": files[0]["source_version"],
        "import_url": f"/api/football/datasets/{dataset_id}/analyses",
    }


def _github_resource(url: str) -> tuple[str, str, str]:
    """Parse an official GitHub file/folder link without fetching user input."""
    parsed = urlsplit(url.strip())
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port:
        raise ValueError("Use an HTTPS GitHub match folder or file link.")
    parts = unquote(parsed.path).strip("/").split("/")
    if any(part in {".", "..", ""} for part in parts):
        raise ValueError("Invalid GitHub path.")
    if parsed.hostname == "github.com" and len(parts) >= 5 and parts[2] in {"blob", "tree", "raw"}:
        owner, repo, _, revision, *path = parts
    elif parsed.hostname == "raw.githubusercontent.com" and len(parts) >= 4:
        owner, repo, revision, *path = parts
    elif parsed.hostname == "media.githubusercontent.com" and len(parts) >= 5 and parts[0] == "media":
        _, owner, repo, revision, *path = parts
    else:
        raise ValueError("Choose a match folder or file from the official Metrica or SkillCorner GitHub repository.")
    return f"{owner}/{repo}".lower(), revision, "/".join(path)


def resolve_tracking_github_url(url: str) -> dict[str, Any]:
    """Resolve a known match; imports always use our pinned source version."""
    repo, _, path = _github_resource(url)
    for descriptor in DATASET_CATALOG:
        if descriptor.provider_id not in {"metrica", "skillcorner"}:
            continue
        manifest = public_import_manifest(descriptor.dataset_id)
        candidates = [manifest["github_match_url"]] + [f["github_url"] for f in manifest["files"]]
        if any((repo, path) == (candidate_repo, candidate_path)
               for candidate_repo, _, candidate_path in map(_github_resource, candidates)):
            return {**manifest, "requested_url": url, "version_policy": "pinned_catalog"}
    raise ValueError("This link is not a supported match. Choose one of the 3 Metrica or 10 SkillCorner matches in the catalog; repository home pages are not match files.")
