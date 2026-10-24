"""Read-only, aggregate release verification against an approved public inventory."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path

FUNCTION_LIMIT = 222 * 1024 * 1024
APPLICATION_DIRS = {"api", "analytics", "backend", "frontend", "cloud_seed", "data", "outputs", "vercel_frontend"}
BUILD_METADATA = {"analytics/football_interaction_analytics.egg-info/" + name for name in
                  ("PKG-INFO", "SOURCES.txt", "dependency_links.txt", "requires.txt", "top_level.txt")}


@lru_cache(maxsize=2)
def audit_release(root: Path) -> dict:
    """Measure only the immutable function root; never visit runtime /tmp stores."""
    raw = (root / "release/public-manifest.json").read_bytes()
    approved = json.loads(raw)["files"]
    seen, compiled = set(), set()
    total = unexpected = changed = private = external_links = 0
    root = root.resolve()
    for path in root.rglob("*"):
        if path.is_symlink() and not path.resolve().is_relative_to(root):
            external_links += 1
            continue
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        total += path.stat().st_size
        parts = path.relative_to(root).parts
        if parts[0] in {"var", "private", "reviews", "practice"} or "pff_local_audit" in parts:
            private += 1
        if parts[0] not in APPLICATION_DIRS or name in BUILD_METADATA:
            continue
        if name.endswith(".pyc"):
            if "__pycache__" in parts:
                source = path.parent.parent / (path.name.split(".")[0] + ".py")
            else:
                source = path.with_suffix(".py")
            source_name = source.relative_to(root).as_posix()
            if source_name in approved:
                compiled.add(source_name)
            else:
                unexpected += 1
            continue
        if name not in approved:
            unexpected += 1
        elif hashlib.sha256(path.read_bytes()).hexdigest() != approved[name]:
            changed += 1
        else:
            seen.add(name)
    required = {n for n in approved if n.split("/")[0] in APPLICATION_DIRS}
    missing = len(required - seen - compiled)
    passed = total <= FUNCTION_LIMIT and not any((unexpected, changed, private, missing, external_links))
    return {"status": "passed" if passed else "failed", "function_bytes": total,
            "limit_bytes": FUNCTION_LIMIT, "headroom_bytes": FUNCTION_LIMIT - total,
            "measurement": "uncompressed_immutable_function_root_including_bundled_dependencies",
            "runtime_downloaded_dependencies": "outside_deployment_size_measurement",
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "approved_application_files": len(required), "verified_source_files": len(seen),
            "compiled_source_files": len(compiled - seen), "missing_files": missing,
            "changed_files": changed, "unexpected_application_files": unexpected,
            "private_files": private, "external_symlinks": external_links}
