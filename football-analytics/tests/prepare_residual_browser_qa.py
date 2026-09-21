"""Create isolated browser-write fixtures; never copy a real review identity."""

from pathlib import Path
import csv
import json
import os
import uuid

ROOT = Path(__file__).resolve().parents[1]


def prepare() -> None:
    """Link read-only real artifacts and create a separate synthetic review run."""
    cover = os.getenv("TEST_COVER_RATIO") == "1"
    root = Path(os.getenv("BROWSER_QA_ARTIFACTS", str(ROOT/"var/residual-browser-qa/artifacts")))
    root.mkdir(parents=True, exist_ok=True)
    for name in ("20260919-residual-crossfit-v1", "20260921-cover-ratio-v1"):
        real = ROOT/"outputs/residual_diagnostics"/name
        link = root/name
        if real.exists() and not link.exists():
            link.symlink_to(real, target_is_directory=True)
    real = ROOT/"outputs/residual_diagnostics"/("20260921-cover-ratio-v1" if cover else "20260919-residual-crossfit-v1")
    folder = root/"qa-browser-residual"
    (folder/"cases").mkdir(parents=True, exist_ok=True)
    source = json.loads((real/"public_summary.json").read_text())
    source.update(run_id=folder.name, source="synthetic_browser_qa", summary=[], legacy_summary=[], folds=[], alignment=[], downloads=[], figures=[])
    if cover:
        source.update(selected_parameters=[], offball_checks=[], engagement_checks=[])
    (folder/"public_summary.json").write_text(json.dumps(source))
    aid = str(uuid.uuid4()); cid = uuid.uuid4().hex[:20]
    manifest = {"run_id": folder.name, "analysis_id": aid, "revision": 1, "status": "completed"}
    if cover:
        manifest.update(review_design="finite_pool_srs_v2", pool_size=1)
        (folder/"precision_budget.json").write_text(json.dumps({"critical_support_count": 1}))
    (folder/"manifest.json").write_text(json.dumps(manifest))
    case = manifest | {"case_id": cid, "protocol_id": "synthetic_qa", "source": "synthetic_browser_qa", "match_id": "qa",
        "player_id": "D", "period": 1, "timestamp": 10., "start_time": 6., "end_time": 12., "possession_team": "Away",
        "possession_source": "synthetic", "opponents": [{"id": "A", "team": "Away"}], "opponent_id": "A",
        "candidate_count": 1, "candidate_type": "single", "stratum": "s", "pair_distance_m": 3., "status": "ready",
        "quality": {"native_fps": 25, "display_fps": 5}, "frames": [
            {"timestamp": t, "players": [{"id": "D", "team": "Home", "x": 40+t, "y": 32},
                                          {"id": "A", "team": "Away", "x": 43+t, "y": 32}], "ball": [80, 40]}
            for t in (9.8, 10., 10.2)]}
    if cover:
        case.update(primary_reviewer="reviewer_1", double_review=True)
    (folder/"cases"/(cid+".json")).write_text(json.dumps(case))
    for name, rows in (("sampling_manifest", [case]), ("strata", [{"stratum": "s", "population_size": 1, "sample_size": 1, "game_type_shortage": 0}])):
        with (folder/(name+".csv")).open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    print(json.dumps({"root": str(root), "qa_analysis_id": aid, "qa_case_id": cid}))


if __name__ == "__main__":
    prepare()
