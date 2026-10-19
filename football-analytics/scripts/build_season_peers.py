"""Run the frozen peer protocol without modifying any prior release."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import season_peers as sp, league_events as le
from build_team_style import save_csv, save_json, sha
from download_impect_open import CACHE, blob_sha


def build() -> Path:
    """Verify source hashes, freeze implementation, retain all metric failures."""
    out = ROOT/"outputs/team_style"/sp.RUN
    out.mkdir(parents=True, exist_ok=False)
    cfg = sp.PeerConfig()
    protocol = ROOT/"docs/preregistration/2026-10-19-season-peer-support.md"
    shutil.copy2(protocol, out/"protocol.md")
    receipt = json.loads((CACHE/"receipt.json").read_text())
    frozen = {str(p.relative_to(ROOT)): sha(p) for directory in (ROOT/"outputs/team_style").iterdir()
              if directory.is_dir() and directory != out for p in directory.rglob("*") if p.is_file()}
    save_json(out/"execution_freeze.json", {"run_id": sp.RUN, "protocol_commit": "ec8855f",
        "started_at": datetime.now(timezone.utc).isoformat(), "config": asdict(cfg),
        "protocol_sha256": sha(protocol), "source_receipt_sha256": sha(CACHE/"receipt.json"),
        "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__),
            ROOT/"analytics/football_analytics/season_peers.py", ROOT/"analytics/football_analytics/league_events.py",
            ROOT/"analytics/football_analytics/team_context.py"]}, "nature": "exploratory_descriptive"})
    def read(name: str) -> Any:
        """Validate original provider bytes before aggregation."""
        raw = gzip.decompress((CACHE/(name+".gz")).read_bytes())
        if hashlib.sha256(raw).hexdigest() != receipt[name]["sha256"] or blob_sha(raw) != receipt[name]["git_blob"]:
            raise ValueError("Source hash mismatch: "+name)
        return json.loads(raw)
    matches, squads = read("data/matches/matches_743.json"), read("data/squads/squads_743.json")
    names = le.validate_schedule(matches, squads)
    rows, games, quality = [], [], []
    for i, m in enumerate(sorted(matches, key=lambda m: (m["scheduledDate"], m["id"]))):
        r, g, q = le.match_cells(read(f"data/events/events_{m['id']}.json"), m, names, le.LeagueConfig())
        rows.extend(r); games.append(g); quality.append(q)
        if i % 50 == 0:
            print(f"Verified {i+1}/306", flush=True)
    selected, eligibility = sp.qualify(rows, games)
    comparisons = [sp.compare_metric(selected, games, metric, cfg) for metric in le.METRICS]
    simulation = sp.synthetic_audit(cfg)
    summary = {"run_id": sp.RUN, "source": "IMPECT Open Data", "source_commit": le.COMMIT,
        "season": "2023/24", "team": le.TARGET, "config": asdict(cfg), "comparisons": comparisons,
        "balance": sp.balance(selected, eligibility), "synthetic_audit": simulation,
        "coverage": {"matches": len(games), "events": sum(q["events"] for q in quality)},
        "interval_semantics": "conditional_bayesian_match_weight_range_not_validated_frequentist_ci",
        "weighting": "exposure_weighted_not_equal_team", "remaining_confounding": ["opponent_strength", "within_tier_strength", "red_cards", "lineups", "schedule_density"],
        "case_policy": "unchanged_StatsBomb_concept_examples_not_IMPECT_event_evidence"}
    save_json(out/"summary.json", summary)
    save_csv(out/"eligibility.csv", eligibility)
    save_csv(out/"comparisons.csv", comparisons)
    save_csv(out/"support.csv", [{"metric": r["metric"], **c} for r in comparisons for c in r["support"]])
    save_csv(out/"balance.csv", summary["balance"])
    save_csv(out/"synthetic_interval_audit.csv", simulation)
    save_csv(out/"quality.csv", quality)
    for lang in ("zh", "en"):
        title = "赛前同档对照与固定共同支持" if lang == "zh" else "Prematch peer comparison and fixed common support"
        report = ["# "+title, "", "IMPECT 2023/24; 306 matches; eight retained metrics. Exploratory, not causal or confirmatory.",
            "", "Same-tier eligibility uses strictly earlier dates: at least five games and shrunk points/game >=1.8. No final table is used.",
            "Reference weights: early-period eligible peers. Cells: venue x pre-event score. Both arms and periods require >=3 matches per cell.",
            "The 95% range is conditional Bayesian match reweighting, NOT a validated frequentist confidence interval. Ordinary bootstrap failures remain visible.",
            "", "|Metric|Target|Peer|Difference|Conditional range|Reference coverage|Ordinary failures|Status|",
            "|---|---:|---:|---:|---|---:|---:|---|"]
        for r in comparisons:
            a = r["periods"]["all"]; q = r["conditional_match_weight_range"]; b = r["ordinary_bootstrap_audit"]
            report.append(f"|{r['label'] if lang=='zh' else r['metric']}|{a['target']}|{a['peer']}|{a['difference']}|{q['range'] if q else None}|{r['reference_coverage']:.3f}|{b['failure_rate'] if b else None}|{r['status']}|")
        report += ["", "## Balance / 平衡", json.dumps(summary["balance"], ensure_ascii=False),
            "", "## Limitations / 边界", "Own-tier membership does not equalize true ability. Opponent strength remains unadjusted and is audited. No unique style or causal claim follows from interval exclusion of zero.",
            "Whole-match weights retain within-match dependence, not all serial/team dependence. This complete season is a census; resampling is a conditional sensitivity analysis, not uncertainty about already-counted events.",
            "Low-support contexts are excluded and listed, never silently filled. Early/late comparisons reuse identical cells and weights. Eight exploratory comparisons have no multiplicity-adjusted discoveries.",
            "Existing positive examples and counterexamples remain StatsBomb conceptual illustrations, not IMPECT-native proof. No private reviews or raw supplier files are published.",
            "", "## Synthetic diagnostic / 合成诊断", json.dumps(simulation),
            "", "See protocol.md, execution_freeze.json, eligibility.csv and support.csv for all decisions. Data: IMPECT Open Data."]
        (out/("report.md" if lang == "zh" else "report.en.md")).write_text("\n".join(report)+"\n")
    unchanged = all(sha(ROOT/name) == expected for name, expected in frozen.items())
    if not unchanged:
        raise ValueError("Prior artifact changed during execution")
    save_json(out/"legacy_preservation.json", {"unchanged": unchanged, "files": frozen})
    save_json(out/"manifest.json", {"run_id": sp.RUN, "status": "completed", "files": {
        p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()}, "raw_data_publication": False,
        "personal_records": "excluded"})
    print(json.dumps(summary["balance"], ensure_ascii=False), flush=True)
    return out


if __name__ == "__main__":
    print(build())
