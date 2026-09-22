"""Run precommitted read-only clock diagnostics and append immutable public artifacts."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import gc
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"analytics"), str(ROOT/"scripts")]
from football_analytics import clock_audit as ca
from football_analytics import defensive_forces_skillcorner as adapter
from football_analytics.defensive_forces_phase2 import build_phase2_samples, SCALE_CANDIDATES
import evaluate_strong_kinematic_null as legacy

PROTOCOL = ROOT/"docs/preregistration/2026-09-22-clock-semantics-audit-v1.md"
REFERENCE = ROOT/"outputs/residual_diagnostics/20260921-cover-ratio-v1"


def sha(path: Path) -> str:
    """Hash large raw files in bounded chunks."""
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""): h.update(block)
    return h.hexdigest()


def committed(path: Path) -> str:
    """Require exact current bytes in git before any full-data audit."""
    repo = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, text=True).strip())
    relative = str(path.relative_to(repo))
    commit = subprocess.check_output(["git", "log", "-1", "--format=%H", "--", relative], cwd=repo, text=True).strip()
    if not commit or subprocess.check_output(["git", "show", f"{commit}:{relative}"], cwd=repo) != path.read_bytes():
        raise ValueError(f"Audit input code/protocol is not committed: {relative}")
    return commit


def save_json(path: Path, payload: dict) -> None:
    """Write a generated artifact with strict finite JSON."""
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def scan_native(path: Path) -> list[dict]:
    """Retain raw time anomalies without loading duplicate coordinate arrays."""
    records = []
    with path.open() as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip(): continue
            row = json.loads(line)
            records.append({"frame": ca.integer(row.get("frame")), "period": ca.integer(row.get("period")),
                            "seconds": ca.seconds(row.get("timestamp")), "line": number})
    return records


def input_digest(item: tuple) -> str:
    """Hash all adapter inputs consumed by the existing research caller."""
    game, _, groups, possession, _ = item
    return ca.digest_arrays({"frame": game.frame, "period": game.period, "time": game.timestamp, "xy": game.xy,
        "ball": game.ball, "observed": game.observed_mask, "ids": game.player_ids, "teams": game.teams,
        "groups": groups, "possession": possession.team, "possession_source": possession.source})


def load_through_research(item: tuple, mid: str) -> legacy.LoadedMatch:
    """Exercise the actual existing source dispatcher without touching other matches."""
    with patch.object(legacy, "SKILLCORNER_IDS", (mid,)), patch.object(legacy, "load_skillcorner_phase2_game", return_value=item):
        return legacy._load_source("SkillCorner", legacy.StrongKinematicNullConfig())[mid]


def feature_digest(loaded: legacy.LoadedMatch) -> dict:
    """Check at most 64 deterministic native anchors, with no fitted coefficients."""
    game = loaded.game; step = int(round(game.fps)); mask = loaded.context.eligible_frame_mask.copy()
    mask[-step:] = False
    candidates = np.flatnonzero(mask)
    candidates = candidates[game.period[candidates] == game.period[candidates+step]]
    candidates = candidates[np.isfinite(game.ball[candidates]).all(axis=1)]
    if len(candidates): candidates = candidates[np.linspace(0, len(candidates)-1, min(64, len(candidates)), dtype=int)]
    p = build_phase2_samples(game, loaded.context.groups, loaded.possession, horizon_frames=step,
        frame_indices=candidates, scales=SCALE_CANDIDATES[2], velocity_mode="causal_history", velocity_override=loaded.velocity,
        goal_sides=loaded.context.goal_sides, eligible_frame_mask=loaded.context.eligible_frame_mask)
    return {"candidate_frames": len(candidates), "player_anchors": len(p.frame_indices),
            "fingerprint": ca.digest_arrays({"frame": p.frame_indices, "players": p.player_indices, "states": p.states,
                "groups": p.groups, "possession_source": p.possession_sources, "velocity": p.velocities,
                "position": p.positions, "features": p.phase2_features,
                "acceleration": loaded.acceleration[p.frame_indices, p.player_indices]})}


def audit_match(mid: str) -> tuple[dict[str, list[dict]], dict]:
    """Audit one real match; keep both event semantics and the old pipeline intact."""
    root = ROOT/"data/downloads/skillcorner"/mid
    native = scan_native(root/f"{mid}_tracking_extrapolated.jsonl")
    lookup = ca.frame_lookup(native)
    original = adapter.load_skillcorner_phase2_game(root)
    events = original[1]
    engagements = events[events.event_type == "on_ball_engagement"].to_dict("records")
    event_rows = [ca.event_clock_check(event, lookup) for event in engagements]
    phases = pd.read_csv(root/f"{mid}_phases_of_play.csv", low_memory=False).to_dict("records")
    loaded = load_through_research(original, mid)
    before = feature_digest(loaded)
    game = loaded.game
    loaded_times = [{"frame": int(f), "period": int(p), "seconds": float(t)} for f, p, t in zip(game.frame, game.period, game.timestamp)]
    phase_rows = ([r | {"sequence": "raw_native"} for r in ca.phase_checks(phases, native)]
                  + [r | {"sequence": "legacy_loaded"} for r in ca.phase_checks(phases, loaded_times)])
    time_rows = ca.timestamp_quality(native, "raw_native")+ca.timestamp_quality(loaded_times, "legacy_loaded")
    states = ca.state_checks(game, loaded.possession, loaded.context.goal_sides)
    baseline_hash = input_digest(original)
    # Mutate only the dynamic-event dataframe returned by the real file reader.
    original_reader = pd.read_csv
    mutation = {"time_start": "98:59:59", "time_end": "98:59:59", "frame_start": -987654,
                "frame_end": -987654, "lead_to_shot": True, "lead_to_goal": True}

    def mutated_reader(path: Path, *args: object, **kwargs: object) -> pd.DataFrame:
        """Leave phase files untouched while replacing declared event-only inputs."""
        value = original_reader(path, *args, **kwargs)
        if Path(path).name == f"{mid}_dynamic_events.csv":
            value = value.copy()
            for key, replacement in mutation.items():
                if key in value: value[key] = replacement
        return value

    with patch.object(adapter.pd, "read_csv", side_effect=mutated_reader):
        mutated = adapter.load_skillcorner_phase2_game(root)
    after_loaded = load_through_research(mutated, mid)
    after = feature_digest(after_loaded)
    unchanged = baseline_hash == input_digest(mutated) and before == after
    if not unchanged: raise AssertionError(f"Dynamic event mutation affected the research path: {mid}")
    raw_frame_counts = Counter(r["frame"] for r in native if r["frame"] is not None)
    dependency = {"match_id": mid, "status": "passed" if before["player_anchors"] else "insufficient",
                  "input_fingerprint": baseline_hash, "before": before, "after": after,
                  "fields_mutated": list(mutation), "unchanged": unchanged,
                  "native_rows": len(native), "legacy_loaded_rows": len(game.frame),
                  "discarded_rows": len(native)-len(game.frame),
                  "invalid_period_rows": sum(r["period"] not in (1, 2) for r in native),
                  "invalid_timestamp_rows": sum(r["seconds"] is None for r in native),
                  "duplicate_global_frame_ids": sum(n-1 for n in raw_frame_counts.values() if n > 1),
                  "provider_preprocessing": "unknown", "provider_label_online_causality": "unknown",
                  "possession": original[4]["possession"], "provider_detected_ratio": original[4]["provider_detected_ratio"]}
    event_summary = []
    frame = pd.DataFrame(event_rows)
    for period, group in frame.groupby("period", dropna=False, sort=True):
        for subtype, part in [("all", group), *list(group.groupby("event_subtype", sort=True))]:
            counts = part.classification.value_counts()
            event_summary.append({"period": int(period) if pd.notna(period) else None, "event_subtype": subtype,
                "events": len(part), **{k: int(counts.get(k, 0)) for k in ("engagement_start_matches", "physical_start_only", "neither_start_matches", "unavailable")},
                "end_time_mismatches": int(part.end_matches.eq(False).sum()), "end_time_unavailable": int(part.end_matches.isna().sum())})
    tables = {"event_clock_checks": event_rows, "event_clock_summary": event_summary,
              "phase_checks": phase_rows, "timestamp_quality": time_rows, "state_checks": states}
    return {name: [{"source": "SkillCorner", "match_id": mid, **r} for r in rows] for name, rows in tables.items()}, dependency


def run(run_id: str) -> None:
    """Freeze code/input identities before a single append-only ten-match run."""
    paths = [PROTOCOL, Path(__file__), ROOT/"analytics/football_analytics/clock_audit.py",
             ROOT/"scripts/summarize_clock_audit.py", ROOT/"tests/test_clock_audit.py"]
    commits = {str(p.relative_to(ROOT)): committed(p) for p in paths}
    paths += [ROOT/"analytics/football_analytics"/f for f in ("defensive_forces_skillcorner.py", "defensive_forces_phase2.py",
              "causal_context.py", "strong_kinematic_null.py", "defensive_forces.py")]
    paths += [ROOT/"scripts/evaluate_strong_kinematic_null.py"]
    for p in paths: committed(p)
    output = ROOT/"outputs/skillcorner_clock_audit"/run_id
    output.mkdir(parents=True, exist_ok=False)
    inputs = [ROOT/"data/downloads/skillcorner"/mid/f"{mid}_{suffix}" for mid in ca.MATCH_IDS
              for suffix in ("match.json", "tracking_extrapolated.jsonl", "dynamic_events.csv", "phases_of_play.csv")]
    inputs += [REFERENCE/name for name in ("offball_checks.csv", "inner_selection.csv", "evaluation.csv", "sampling_manifest.csv")]
    manifest = {"run_id": run_id, "status": "running", "nature": "exploratory_read_only_audit",
                "created_at": datetime.now(timezone.utc).isoformat(), "match_ids": list(ca.MATCH_IDS),
                "protocol_commit": commits[str(PROTOCOL.relative_to(ROOT))], "commits": commits,
                "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in paths},
                "input_hashes": {str(p.relative_to(ROOT)): sha(p) for p in inputs},
                "models_refitted": False, "default_model_changed": False, "s4_authorized": False}
    save_json(output/"execution_freeze.json", manifest); save_json(output/"manifest.json", manifest)
    tables: dict[str, list[dict]] = {}; dependencies = []
    try:
        for mid in ca.MATCH_IDS:
            print(f"AUDIT {mid}", flush=True)
            current, dependency = audit_match(mid)
            for name, rows in current.items(): tables.setdefault(name, []).extend(rows)
            dependencies.append(dependency)
            for name, rows in tables.items(): pd.DataFrame(rows).to_csv(output/f"{name}.csv", index=False, encoding="utf-8-sig")
            save_json(output/"state_dependency.json", {"matches": dependencies, "scope": "client_pipeline_only_not_vendor_causality"})
            print(f"DONE {mid}: {len(current['event_clock_checks'])} events, dependency {dependency['status']}", flush=True)
            gc.collect()
        offball = ca.offball_denominators(pd.read_csv(REFERENCE/"offball_checks.csv").to_dict("records"))
        envelope, profile = ca.inner_grid_envelope(pd.read_csv(REFERENCE/"inner_selection.csv").to_dict("records"))
        for name, rows in (("offball_denominators", offball), ("inner_grid_envelope", envelope), ("inner_grid_profile", profile)):
            pd.DataFrame(rows).to_csv(output/f"{name}.csv", index=False, encoding="utf-8-sig")
        from summarize_clock_audit import finish
        finish(output, manifest, tables, dependencies, offball, envelope)
        print(f"COMPLETED {output}", flush=True)
    except Exception as exc:
        save_json(output/"manifest.json", manifest | {"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_id): parser.error("Invalid run ID")
    run(args.run_id)
