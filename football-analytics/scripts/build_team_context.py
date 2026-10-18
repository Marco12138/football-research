"""Append source-separated league controls and feature-specific replay manifests."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import team_context as tc
from football_analytics import team_style as ts
from build_team_style import save_csv, save_json, sha


def build(run_id: str) -> Path:
    """Freeze before calculation, validate both sources, and keep all comparisons."""
    output = ROOT/"outputs/team_style"/run_id
    output.mkdir(parents=True, exist_ok=False)
    protocol = ROOT/"docs/preregistration/2026-10-18-team-context-v2.md"
    shutil.copy2(protocol, output/"protocol.md")
    config = tc.ContextConfig()
    raw = ROOT/"data/downloads/team_context/D1-2324.csv"
    notes = raw.parent/"notes.txt"
    base = ROOT/"outputs/team_style/20261018-leverkusen-style-v1a"
    base_manifest = json.loads((base/"manifest.json").read_text())
    freeze = {"run_id": run_id, "version": tc.VERSION, "analysis_nature": "exploratory_descriptive_no_causal_claim",
        "started_at": datetime.now(timezone.utc).isoformat(), "protocol_sha256": sha(protocol),
        "protocol_commit": "ebc2ef7", "config": tc.asdict(config), "source_urls": [tc.LEAGUE_URL, "https://football-data.co.uk/notes.txt"],
        "source_hashes": {"D1-2324.csv": sha(raw), "notes.txt": sha(notes), "base_manifest": sha(base/"manifest.json")},
        "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), ROOT/"analytics/football_analytics/team_context.py"]}}
    save_json(output/"execution_freeze.json", freeze)
    packages = []
    for path in sorted((base/"matches").glob("*.json.gz")):
        if sha(path) != base_manifest["files"][str(path.relative_to(base))]:
            raise ValueError("Frozen event package changed")
        packages.append(json.loads(gzip.decompress(path.read_bytes())))
    packages.sort(key=lambda p: (p["match"]["date"], p["match"]["match_id"]))
    league = tc.read_league(raw.read_bytes())
    strengths = tc.prior_strength(league, config)
    lookup = {(r["date"], r["home"], r["away"]): r for r in league}
    prior = {(r["date"], r["team"]): r for r in strengths}
    opponents, audit = {}, []
    for p in packages:
        m = p["match"]; r = lookup[m["date"], m["home"], m["away"]]
        if r["score"] != m["score"]:
            raise ValueError("Cross-source score mismatch")
        side = int(m["away"] == ts.TEAM)
        opponent = m["away"] if side == 0 else m["home"]
        opponents[m["match_id"]] = prior[m["date"], opponent]
        counts = p["counts"]["all"]
        audit.append({"match_id": m["match_id"], "date": m["date"], "opponent": opponent, "score_match": True,
            "statsbomb_shots": counts["shots"], "football_data_shots": r["shots"][side],
            "shot_difference": counts["shots"]-r["shots"][side],
            "statsbomb_opponent_shots": counts["opponent_shots"], "football_data_opponent_shots": r["shots"][1-side]})
    print("Validated 34 joins and 306 league matches; computing common-support tables", flush=True)
    comparisons = tc.league_comparison(league, strengths, config)
    context, cells = tc.context_comparison(packages, opponents, config)
    print("Selecting evidence from predeclared candidate rules", flush=True)
    examples, example_audit = tc.select_examples(packages, config)
    for c in examples:
        c["opponent_strength"] = opponents[c["match"]["match_id"]]
    cases = {c["case_id"]: c for c in examples}
    save_json(output/"cases.json", cases)
    summary = {"run_id": run_id, "version": tc.VERSION, "team": ts.TEAM, "config": tc.asdict(config),
        "coverage": {"league_matches": len(league), "league_teams": 18, "statsbomb_matches": len(packages),
            "all_league_event_coverage": False, "joined_scores": len(audit),
            "same_shot_count": sum(a["shot_difference"] == 0 for a in audit),
            "examples": len(examples), "unique_slices": len({(c["match"]["match_id"], c["period"], c["index"], c["end_index"]) for c in examples})},
        "league_source": "Football-Data.co.uk", "league_source_url": tc.LEAGUE_URL, "league": comparisons,
        "context": context, "strengths": [{"match_id": mid, **r} for mid,r in opponents.items()],
        "features": [{"metric": k, "label": v[1], "roles": tc.FEATURE_ROLES[k]} for k,v in ts.METRICS.items()],
        "examples": examples, "example_audit": example_audit, "cross_source_audit": audit,
        "limitations": ["StatsBomb该赛季只有本队34场：传球、压迫、xG等12项没有全联赛同口径事件参照。",
            "联赛4项仅在Football-Data单一来源内比较，不与StatsBomb射门计数混算。",
            "赛前积分率是强度代理，历史不足单列unknown；不是最终排名或真实潜在能力。",
            "标准化仅比较共同有暴露的情境，覆盖不足不可外推；它不是因果控制。",
            "事件前后分层是cohort-v2，回合分子分母统一归属起点状态，旧v1a原表保留。",
            "全联赛没有逐事件比分，因此联赛标准化不能消除比分效应。",
            "案例按预定义规则回顾选取，A/B不等于好坏，不报告预测准确率。",
            "切片是离散事件坐标序列，无同步视频、无连续球员或球轨迹。"]}
    save_json(output/"summary.json", summary)
    for name, rows in [("league_comparison.csv", comparisons), ("prematch_strength.csv", strengths),
                       ("cross_source_audit.csv", audit), ("context_standardization.csv", context),
                       ("context_cells.csv", cells), ("feature_cases.csv", examples), ("selection_audit.csv", example_audit)]:
        save_csv(output/name, rows)
    report = ["# 赛程情境与逐特征证据 v2", "", "追加探索性研究；不改旧模型/原画像，不报告战术因果。", "",
        "## 数据覆盖", f"Football-Data：306场18队；StatsBomb：34场本队事件；比分连接{len(audit)}/34。",
        f"两个来源本队射门数一致{summary['coverage']['same_shot_count']}/34，不混算。",
        "", "## 同来源联赛参照", "下表为勒沃库森与其余17队的共同赛程单元标准化，不能视为比分校正。",
        "|指标|本队原值|本队标准化|其余球队标准化|差值95%区间|参考覆盖|", "|---|---:|---:|---:|---|---:|"]
    for r in comparisons:
        if r["team"] == ts.TEAM:
            report.append(f"|{r['label']}|{r['raw_a']:.4f}|{r['standardized_a']}|{r['standardized_b']}|{r['interval']}|{r['reference_coverage']:.1%}|")
    report += ["", "## 比分与强弱对手分层", "cohort-v2；前22场定义参考暴露，后12场仅描述性比较。差值为后减前。",
        "|特征|原始差值|共同情境标准化差值|95%区间|参考覆盖|有效重采样|", "|---|---:|---:|---|---:|---:|"]
    for r in context:
        raw_delta = r["raw_a"]-r["raw_b"] if None not in (r["raw_a"], r["raw_b"]) else None
        report.append(f"|{r['label']}|{raw_delta}|{r['difference']}|{r['interval']}|{r['reference_coverage']:.1%}|{r['valid_bootstrap']}/1000|")
    report += ["", "## 片段与限制", f"12项共{len(examples)}个展示位置，{summary['coverage']['unique_slices']}个不同时间切片；全部候选数量与不足状态留档。",
        *["- "+s for s in summary["limitations"]], "", "数据来源：StatsBomb Open Data；Football-Data.co.uk。原始外部CSV只留本地，发布派生统计与源哈希。"]
    (output/"report.md").write_text("\n".join(report)+"\n")
    hashes = {str(p.relative_to(output)): sha(p) for p in sorted(output.rglob("*")) if p.is_file()}
    save_json(output/"manifest.json", freeze | {"status": "completed", "files": hashes, "coverage": summary["coverage"]})
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=tc.RUN)
    print(build(parser.parse_args().run_id))
