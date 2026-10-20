"""Run a frozen historical comparison while preserving all earlier artifacts."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import cross_season as cs, team_context as tc, team_style as ts
from build_team_style import download, save_csv, save_json, sha


def build(protocol_commit: str) -> Path:
    """Freeze inputs before analysis; failures stop complete-season conclusions."""
    out = ROOT/"outputs/team_style"/cs.RUN
    if out.exists():
        raise FileExistsError("Append-only batch already exists")
    audit_cache = ROOT/"data/downloads/cross_season"/cs.RUN
    inventory = json.loads((audit_cache/"inventory.json").read_text())
    protocol = ROOT/"docs/preregistration/2026-10-19-cross-season-v1.md"
    code = [Path(__file__), ROOT/"analytics/football_analytics/cross_season.py", ROOT/"analytics/football_analytics/team_style.py", ROOT/"analytics/football_analytics/team_context.py"]
    legacy = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT/"outputs/team_style").rglob("*") if p.is_file()}
    out.mkdir(parents=True)
    shutil.copy2(protocol, out/"protocol.md")
    save_json(out/"source_inventory.json", inventory)
    freeze = {"run_id": cs.RUN, "protocol_commit": protocol_commit, "protocol_sha256": sha(protocol),
        "started_at": datetime.now(timezone.utc).isoformat(), "inventory_sha256": sha(audit_cache/"inventory.json"),
        "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in code}, "seed": cs.SEED, "draws": 2000,
        "analysis_nature": "exploratory_historical_replication_not_prospective", "training": False}
    save_json(out/"execution_freeze.json", freeze)
    packages, cells, sources, join_audit, priors, failures, qualities = [], [], {}, [], [], [], []
    units = {}
    for season, sid in (("2015/16", 27), ("2023/24", 281)):
        matches_path = audit_cache/f"matches_{sid}.json"
        matches = sorted(json.loads(matches_path.read_text()), key=lambda m: (m["match_date"], m["match_id"]))
        if len(matches) != 34 or len({m["match_id"] for m in matches}) != 34:
            raise ValueError("Season catalog incomplete")
        result_path = audit_cache/f"openfootball_{season.replace('/', '-')}.json"
        results = cs.read_results(json.loads(result_path.read_text()))
        linked, audit = cs.join_priors(matches, results)
        join_audit.extend(dict(r, season=season) for r in audit)
        save_csv(out/"match_reconciliation.csv", join_audit)
        if len(linked) != 34:
            save_json(out/"manifest.json", dict(freeze, status="failed", reason="result_reconciliation_failed"))
            raise ValueError("Results do not reconcile; no silent exclusions")
        units[season] = [m["match_id"] for m in matches]
        sources[f"catalog_{season}"] = sha(matches_path)
        sources[f"results_{season}"] = sha(result_path)
        for i, match in enumerate(matches):
            mid = match["match_id"]
            try:
                path = download(ROOT/"data/downloads/team_style"/ts.SOURCE_COMMIT, f"events/{mid}.json")
                sources[f"events/{mid}.json"] = sha(path)
                raw = json.loads(path.read_text())
                package = ts.analyze_match(raw, match, season, ts.StyleConfig())
                if not package["quality"]["score_matches_metadata"]:
                    raise ValueError("Event score mismatch")
                quality = cs.package_quality(raw, package)
                qualities.append(quality)
                packages.append(package)
                for side, prior in linked[mid].items():
                    priors.append(dict(prior, match_id=mid, season=season, side=side, source="OpenFootball CC0 results"))
                for row in tc.event_cells(package, linked[mid]["opponent"]["tier"]):
                    cells.append(dict(row, cell=package["match"]["venue"]+":"+row["cell"]))
                print(f"{season} {i+1}/34 {mid}: {len(raw)} events", flush=True)
            except (ValueError, RuntimeError, KeyError) as exc:
                failures.append({"season": season, "match_id": mid, "reason": str(exc)})
    save_csv(out/"failures.csv", failures or [{"status": "none", "count": 0}])
    if failures:
        save_json(out/"manifest.json", dict(freeze, status="failed", failures=failures))
        raise ValueError("Incomplete seasons; failures retained")
    comparisons = [cs.compare(cells, units, metric) for metric in ts.METRICS]
    for metric in comparisons:
        absent = [s for s in cs.SEASONS if not sum(q["event_types"].get("Pressure", 0) for q in qualities if q["season"] == s)]
        if absent and metric["metric"] in {"high_pressure_pct", "pressures_per_100_opp_passes", "defensive_height"}:
            metric.update(status="unavailable_channel", unavailable_seasons=absent)
    cases, selection = cs.choose_cases(packages)
    totals = [{"season": s, "matches": len(units[s]), "events": sum(q["events"] for q in qualities if q["season"] == s),
               "located_passes": sum(q["located_passes"] for q in qualities if q["season"] == s),
               "passes": sum(q["passes"] for q in qualities if q["season"] == s),
               "missing_shot_xg": sum(q["quality"]["missing_shot_xg"] for q in qualities if q["season"] == s)} for s in cs.SEASONS]
    summary = {"run_id": cs.RUN, "status": "completed", "source": "StatsBomb Open Data", "source_commit": ts.SOURCE_COMMIT,
        "seasons": list(cs.SEASONS), "totals": totals, "comparisons": comparisons,
        "inventory": inventory["rows"], "cases": [dict(r["case"], season=r["match"]["split"]) for r in cases.values()],
        "same_league_second_season": "unavailable", "distinctive_style_replication": "blocked",
        "strength_source": "OpenFootball CC0 historical results; earlier-date shrunk PPG, not exogenous strength",
        "legacy_case_policy": "preserved", "xg_calibration_comparable": "unknown",
        "limitations": ["Eight-year separation and different managers", "No second full-league event comparator",
            "Within-team changes do not identify club-specific style", "Conditional ranges are not calibrated 95% confidence intervals",
            "Source capture intensity and historical xG calibration are unverified", "Own strength, era, lineup and coach remain confounded",
            "Score archives are retrospective revisions, not archived as-of feeds", "Football-data new usage awaits permission review"]}
    save_json(out/"summary.json", summary)
    save_json(out/"cases.json", cases)
    save_json(out/"sources.json", sources)
    save_csv(out/"comparisons.csv", comparisons)
    save_csv(out/"support.csv", [dict(r, metric=m["metric"]) for m in comparisons for r in m["support"]])
    save_csv(out/"prematch_strength.csv", priors)
    save_csv(out/"quality.csv", qualities)
    save_csv(out/"case_selection.csv", selection)
    save_csv(out/"context_cells.csv", cells)
    if any(sha(ROOT/p) != h for p, h in legacy.items()):
        raise ValueError("Legacy artifact changed")
    save_json(out/"legacy_preservation.json", {"files": legacy, "unchanged": True})
    for lang in ("zh-CN", "en"):
        zh = lang == "zh-CN"
        text = ["# "+("勒沃库森历史赛季复核" if zh else "Leverkusen historical season comparison"), "",
            "Data: StatsBomb Open Data; OpenFootball CC0 results.", "",
            ("2015/16与2023/24各34场，非连续赛季，非同教练、非第二个全联赛对照。" if zh else "34 matches each in 2015/16 and 2023/24. Not consecutive seasons, not the same manager, and not a second full-league event comparison."), "",
            ("|指标|2015/16原始|2023/24原始|调整差值（后减前）|两季覆盖|状态|" if zh else "|Metric|2015/16 raw|2023/24 raw|Adjusted later-minus-earlier|Coverage|Status|"), "|---|---:|---:|---:|---|---|"]
        for m in comparisons:
            fmt = lambda x: "NA" if x is None else f"{x:.4f}"
            text.append(f"|{m['label'] if zh else m['metric']}|{fmt(m['raw'][0])}|{fmt(m['raw'][1])}|{fmt(m['difference'])}|{', '.join(fmt(x) for x in m['coverage'])}|{m['status']}|")
        text += ["", "## "+("边界与保留结果" if zh else "Limits and retained evidence"),
            ("全部12项与48个正反两侧片段均按冻结规则报告；片段不足会保留原因。区间包含零不是稳定性证明。xG版本不明，仅作描述。公式与支持规则见protocol.md，区间、原始计数和失败详见CSV。旧结果未覆盖。" if zh else "All 12 metrics and both case roles are retained under frozen rules. A range including zero does not prove stability. Unknown historical xG calibration makes xG descriptive only. See protocol.md for formulas, CSVs for ranges, counts and failures. Earlier artifacts remain unchanged."), "",
            ("尚不能回答哪些差异稳定且为勒沃库森独有：缺少第二个同供应商全联赛事件赛季。没有新训练、没有更改默认模型、没有使用私人评价。" if zh else "Club-distinctive stability remains blocked by the missing second full-league event season. No training, default-model change or private reviews."), "",
            "https://github.com/statsbomb/open-data", "https://github.com/openfootball/football.json", "https://github.com/ImpectAPI/open-data", "https://www.football-data.co.uk/data"]
        (out/("report.md" if zh else "report.en.md")).write_text("\n".join(text)+"\n")
    save_json(out/"manifest.json", dict(freeze, status="completed", raw_data_publication=False,
        completed_at=datetime.now(timezone.utc).isoformat(), files={str(p.relative_to(out)): sha(p) for p in out.iterdir() if p.is_file()}))
    print(json.dumps({"totals": totals, "cases": len(cases), "status": "completed"}), flush=True)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol-commit", required=True)
    build(parser.parse_args().protocol_commit)
