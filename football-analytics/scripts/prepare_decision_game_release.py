"""Add the browser-private game to a verified public release using explicit paths."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from prepare_player_view_release import sha

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "20261016-decision-game-public-v1"
CHANGES = (
    "analytics/football_analytics/decision_game.py",
    "backend/app/api/decision_game.py", "backend/app/main.py", "vercel.json", ".vercelignore",
    "frontend/templates/decision_game.html", "frontend/templates/player_view.html", "frontend/templates/home.html",
    "frontend/static/js/decision-game.js", "frontend/static/js/decision-game-core.mjs",
    "frontend/static/js/player-view.js", "frontend/static/js/player-presentation.js", "frontend/static/js/player-presentation-core.mjs",
    "frontend/static/css/decision-game.css", "frontend/static/css/decision-game-scene.css",
    "README.md", "docs/decision-game-v1.md", "docs/player-view-v1.md",
    "docs/reports/2026-10-14-player-view-v1.md", "docs/reports/2026-10-15-player-presentation.md",
    "docs/reports/2026-10-16-decision-game-public.md",
    "tests/test_decision_game.py", "tests/decision_game_core.mjs", "tests/decision_game_browser.cjs",
    "tests/test_player_presentation.py", "tests/player_presentation_core.mjs", "tests/player_presentation_browser.cjs",
    "tests/test_player_view.py", "tests/player_view_core.mjs", "tests/player_view_browser.cjs",
    "scripts/prepare_player_view_release.py", "scripts/prepare_decision_game_release.py",
)


def allowed(name: str) -> bool:
    """Reject runtime stores, private exports, credentials and ambiguous paths."""
    path = Path(name)
    return (not path.is_absolute() and ".." not in path.parts
            and not {"var", ".git", ".vercel", "__pycache__", "node_modules"}.intersection(path.parts)
            and path.suffix not in {".db", ".sqlite", ".sqlite3", ".pyc"}
            and (not path.name.startswith(".env") or path.name == ".env.example")
            and not path.name.startswith(("decision-practice-", "session-"))
            and "cookies" not in path.name.lower())


def stage(previous: Path, destination: Path) -> dict:
    """Copy only hash-verified public files plus the small reviewed game increment."""
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    for name, expected in old["files"].items():
        source = previous/"football-analytics"/name
        if not allowed(name) or source.is_symlink() or sha(source) != expected:
            raise ValueError(f"Unsafe or changed previous artifact: {name}")
        target = app/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, target)
    for name in CHANGES:
        source = ROOT/name
        if not allowed(name) or source.is_symlink():
            raise ValueError(f"Unsafe increment: {name}")
        target = app/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, target)
    (destination/".vercel").mkdir()
    shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    receipt = {"release_id": RELEASE, "base_release": old["release_id"], "base_commit": old["base_commit"],
               "files": files, "changed_whitelist": list(CHANGES), "personal_records": "excluded",
               "public_practice_storage": "browser_only", "new_data_batches": 0,
               "bytes": sum((app/name).stat().st_size for name in files)}
    (destination/"release-manifest.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return {k: v for k, v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path); parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
