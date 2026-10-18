"""Cache fixed official open files locally; never publish the licensed raw data."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import time
import requests

COMMIT = "d412b35943340d50867a48deddf64fb7b65c6191"
ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/downloads/impect" / COMMIT


def blob_sha(raw: bytes) -> str:
    """Verify exact Git blob bytes, not only a successful HTTP status."""
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def fetch(session: requests.Session, url: str) -> bytes:
    """Retry transient errors with bounded backoff and an explicit final error."""
    for attempt in range(4):
        try:
            response = session.get(url, timeout=(15, 90))
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Unreachable")


def main() -> None:
    """Download only events and small metadata, with resumable verified gzip cache."""
    CACHE.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    tree_path = CACHE / "tree.json"
    if not tree_path.exists():
        tree_path.write_bytes(fetch(session, f"https://api.github.com/repos/ImpectAPI/open-data/git/trees/{COMMIT}?recursive=1"))
    tree = json.loads(tree_path.read_bytes())
    if tree["sha"] != COMMIT or tree.get("truncated"):
        raise ValueError("Unexpected or incomplete official file tree")
    files = [x for x in tree["tree"] if x["type"] == "blob" and (
        x["path"].startswith("data/events/") or x["path"] in {
            "README.md", "LICENSE.pdf", "Documentation.pdf", "data/matches/matches_743.json",
            "data/squads/squads_743.json", "data/iterations.json", "img/impect_logo_black.svg"})]
    receipt = {}
    for i, item in enumerate(files):
        name = item["path"]
        path = CACHE / (name + ".gz")
        raw = gzip.decompress(path.read_bytes()) if path.exists() else fetch(session,
            f"https://raw.githubusercontent.com/ImpectAPI/open-data/{COMMIT}/{name}")
        if blob_sha(raw) != item["sha"]:
            raise ValueError("Official blob mismatch: " + name)
        if name.endswith(".json"):
            json.loads(raw)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            pending = path.with_suffix(".pending")
            pending.write_bytes(gzip.compress(raw, mtime=0))
            pending.replace(path)
        receipt[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "git_blob": item["sha"], "bytes": len(raw)}
        if i % 20 == 0:
            print(f"verified {i+1}/{len(files)}", flush=True)
    (CACHE / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"files": len(files), "event_files": sum(n.startswith("data/events/") for n in receipt),
                      "bytes": sum(r["bytes"] for r in receipt.values())}), flush=True)


if __name__ == "__main__":
    main()
