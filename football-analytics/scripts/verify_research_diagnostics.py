"""Append execution evidence without rewriting a frozen diagnostic manifest."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlparse
from urllib.request import ProxyHandler, build_opener

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    """Hash an existing artifact, including binary Parquet or image files."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(run: Path, previous: Path, base: str) -> None:
    """Check immutable artifacts, numeric identities, live review absence and tests."""
    destination = run / "verification.json"
    if destination.exists():
        raise ValueError("Refusing to overwrite execution evidence")
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["phase"] == "completed"
    matched = {entry["path"]: digest(run / entry["path"]) == entry["sha256"] for entry in manifest["files"]}
    assert all(matched.values()), "A frozen output changed after evaluation"
    tracked_code = {name: digest(ROOT/name) == expected for name, expected in manifest["hashes"].items()}
    assert all(tracked_code.values()), "Evaluation code or protocol changed after this run"
    repeat_names = ["candidate_manifest.json", "representative_manifest.json", "mask_manifest.json",
                    "directional_errors.csv", "preprocessing_sensitivity.csv", "reconstruction_metrics.csv"]
    repeated = {name: digest(run/name) == digest(previous/name) for name in repeat_names}
    assert all(repeated.values()), "The metadata clarification changed numerical results"
    errors = pd.read_csv(run / "directional_errors.csv")
    for arm in ("baseline", "candidate"):
        assert np.allclose(errors[f"{arm}_mse_x"]+errors[f"{arm}_mse_y"], errors[f"{arm}_mse_2d"])
    assert np.allclose(errors.gain_mse_x+errors.gain_mse_y, errors.gain_mse_2d)
    for _, group in errors.groupby(["source", "match_id"]):
        assert group.row_hash.nunique() == 1
    commit = "a044a540ca5d5df86ad242dc2bc308538c3ca096"
    protocol_path = "football-analytics/docs/preregistration/phase2-strong-kinematic-null-v1.md"
    frozen = subprocess.check_output(["git", "show", f"{commit}:{protocol_path}"], cwd=ROOT)
    freeze_matches = hashlib.sha256(frozen).hexdigest() == digest(ROOT/"docs/preregistration/phase2-strong-kinematic-null-v1.md")
    assert freeze_matches
    browser = json.loads((ROOT/"var/diagnostics-browser-20260914/verification.json").read_text())
    assert browser["status"] == "passed" and browser["console_errors"] == []
    if urlparse(base).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("This verifier checks a local service only")
    opener = build_opener(ProxyHandler({}))
    with opener.open(base+f"/api/football/research-diagnostics/{run.name}", timeout=20) as response:
        live = json.load(response)
    assert live["manifest"]["analysis_id"] == manifest["analysis_id"]
    assert sum(live["category_distribution"].values()) == 0, "Do not label real reviews as absent"
    test = subprocess.run([sys.executable, "-m", "pytest", "-rs"], cwd=ROOT, capture_output=True, text=True)
    assert test.returncode == 0, test.stdout+test.stderr
    with (run/"test_output.txt").open("x") as stream:
        stream.write(test.stdout+test.stderr)
    record = {
        "status": "passed", "verified_at": datetime.now(timezone.utc).isoformat(),
        "run_id": run.name, "analysis_id": manifest["analysis_id"],
        "frozen_A_commit": commit, "frozen_A_file_matches_commit": freeze_matches,
        "C_status": "pending_not_promoted", "gate_changed": False,
        "metadata_amendment_repeat_equal": repeated, "immutable_artifacts_verified": len(matched),
        "code_and_protocol_hashes_verified": len(tracked_code),
        "additive_mse_and_paired_row_hashes": "passed", "python": sys.executable,
        "packages": {name: importlib.metadata.version(name) for name in ["numpy", "pandas", "scipy", "pyarrow", "pytest"]},
        "executed_commands": [
            [sys.executable, "scripts/run_research_diagnostics.py", "--run-id", previous.name],
            [sys.executable, "scripts/run_research_diagnostics.py", "--run-id", run.name],
            [sys.executable, "scripts/audit_diagnostic_inputs.py", str(run)],
            [sys.executable, "scripts/summarize_research_diagnostics.py", str(run)],
            [sys.executable, "-m", "pytest", "-rs"],
            [os.environ.get("NODE_BINARY", "node"), "tests/research_diagnostics_browser.cjs"],
        ],
        "test_stdout": test.stdout, "test_stderr": test.stderr,
        "node_binary": os.environ.get("NODE_BINARY"), "browser": browser,
        "real_human_reviews": 0, "human_review_status": "pending",
        "QA_records": "automated_only_in_separate_8014_database_excluded_from_research",
        "live_url": base+"/research/strong-kinematic-null#diagnostics-workspace",
        "existing_8012": "not_stopped_or_replaced", "public_deployment": False,
        "known_limits": ["Only 1s prediction horizon", "Vendor smoothing unknown", "No true derivative ground truth",
                         "Reviewer aliases are not authentication", "No new confirmatory evidence or gate promotion"],
        "verification_fixes": ["Browser default selects latest completed run instead of preparing run",
                               "Local urllib probe ignores external proxy settings for loopback only",
                               "Generated report LaTeX escape warnings corrected without changing output text"],
        "supplement_hashes": {name: digest(run/name) for name in ["raw_input_audit.json", "report.md", "test_output.txt"]},
        "supplement_writer_hash": digest(Path(__file__)),
    }
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
    print(test.stdout)
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("previous_run_dir", type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:8013")
    args = parser.parse_args()
    verify(args.run_dir, args.previous_run_dir, args.base)
