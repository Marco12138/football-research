"""Cache exact pinned StatsBomb 360 bytes without copying existing event files."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import sys
import time
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics.team_style import SOURCE_COMMIT


def sha(raw: bytes) -> str:
    """Hash original uncompressed provider bytes."""
    return hashlib.sha256(raw).hexdigest()


def get(url: str) -> bytes:
    """Use bounded retries and preserve HTTP/JSON errors."""
    error = None
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=90); response.raise_for_status()
            json.loads(response.content)
            return response.content
        except (requests.RequestException, ValueError) as exc:
            error = exc; time.sleep(attempt+1)
    raise RuntimeError(f"Cannot fetch {url}: {error}")


def download() -> None:
    """Verify repository blob IDs, reusing eligible local caches before downloading."""
    old = ROOT/"data/downloads/team_style"/SOURCE_COMMIT
    cache = ROOT/"data/downloads/event_geometry"/SOURCE_COMMIT
    cache.mkdir(parents=True, exist_ok=True)
    treepath = cache/"tree.json"
    if not treepath.exists():
        treepath.write_bytes(get(f"https://api.github.com/repos/statsbomb/open-data/git/trees/{SOURCE_COMMIT}?recursive=1"))
    tree = json.loads(treepath.read_text())
    if tree.get("truncated"):
        raise ValueError("Truncated source tree")
    entries = {r["path"]: r for r in tree["tree"] if r["type"] == "blob"}
    matches = json.loads((old/"matches/9/281.json").read_text())
    rows = []
    for m in sorted(matches, key=lambda m: m["match_id"]):
        mid = m["match_id"]; relative = f"data/three-sixty/{mid}.json"
        entry = entries.get(relative)
        if entry is None:
            rows.append({"match_id": mid, "status": "not_in_pinned_source"}); continue
        out = cache/f"{mid}.json.gz"
        if out.exists():
            raw = gzip.decompress(out.read_bytes()); origin = "pinned_compressed_cache"
        else:
            raw = None; origin = "download"
            for candidate in [ROOT/f"data/downloads/statsbomb/bundesliga-2023-24/{mid}/three-sixty.json",
                              ROOT/f"data/downloads/statsbomb_bundesliga_2023_24_five_matches/three-sixty/{mid}.json"]:
                if candidate.exists():
                    content = candidate.read_bytes()
                    if hashlib.sha1(b"blob "+str(len(content)).encode()+b"\0"+content).hexdigest() == entry["sha"]:
                        raw = content; origin = "verified_existing_cache"; break
            if raw is None:
                raw = get(f"https://raw.githubusercontent.com/statsbomb/open-data/{SOURCE_COMMIT}/{relative}")
        if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest() != entry["sha"]:
            raise ValueError("Source blob mismatch: " + relative)
        frames = json.loads(raw)
        if not isinstance(frames, list):
            raise ValueError("Expected snapshot list")
        if not out.exists():
            tmp = out.with_suffix(".partial"); tmp.write_bytes(gzip.compress(raw, mtime=0)); tmp.replace(out)
        ep = old/f"events/{mid}.json"; eraw = ep.read_bytes()
        if hashlib.sha1(b"blob "+str(len(eraw)).encode()+b"\0"+eraw).hexdigest() != entries[f"data/events/{mid}.json"]["sha"]:
            raise ValueError("Existing events do not match fixed version")
        rows.append({"match_id": mid, "status": "verified", "frames": len(frames), "origin": origin,
                     "events_sha256": sha(eraw), "three_sixty_sha256": sha(raw), "blob": entry["sha"]})
        print(f"{mid}: {len(frames)} verified snapshots ({origin})", flush=True)
    (cache/"receipt.json").write_text(json.dumps({"commit": SOURCE_COMMIT, "matches": rows}, indent=2)+"\n")


if __name__ == "__main__":
    download()
