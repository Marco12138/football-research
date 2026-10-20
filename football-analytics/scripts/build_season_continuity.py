"""Audit licensed result coverage and build an additive three-season foundation."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import season_continuity as sc

RAW = ROOT/"data/downloads/source_readiness/20261020-recent-source-readiness-v1"
OUT = ROOT/"outputs/team_style"/sc.RUN
EVIDENCE = ROOT/"data/downloads/season_continuity"/sc.RUN
PROTOCOL = ROOT/"docs/preregistration/2026-10-20-season-continuity-v1.md"
ALIASES = dict(zip(
    ("Augsburg", "Bayer Leverkusen", "Bayern Munich", "Bochum", "Borussia Dortmund",
     "Borussia Mönchengladbach", "Darmstadt 98", "Eintracht Frankfurt", "FC Heidenheim",
     "FC Köln", "FSV Mainz 05", "Freiburg", "Hoffenheim", "RB Leipzig", "Union Berlin",
     "VfB Stuttgart", "Werder Bremen", "Wolfsburg"),
    ("FC Augsburg", sc.TEAM, "FC Bayern München", "VfL Bochum 1848", "Borussia Dortmund",
     "Borussia Mönchengladbach", "SV Darmstadt 98", "Eintracht Frankfurt", "1. FC Heidenheim 1846",
     "1. FC Köln", "1. FSV Mainz 05", "SC Freiburg", "TSG 1899 Hoffenheim", "RB Leipzig",
     "1. FC Union Berlin", "VfB Stuttgart", "SV Werder Bremen", "VfL Wolfsburg")))


def sha(path: Path) -> str:
    """Hash exact bytes rather than interpreted statistics."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, data: object) -> None:
    """Write generated finite JSON artifacts with stable key order."""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)+"\n")


def evidence() -> None:
    """Fetch permission/schema evidence only, never restricted match-stat pages."""
    import requests
    EVIDENCE.mkdir(parents=True, exist_ok=False)
    urls = {
        "readme.md": f"https://raw.githubusercontent.com/openfootball/football.json/{sc.COMMIT}/README.md",
        "license.md": f"https://raw.githubusercontent.com/openfootball/football.json/{sc.COMMIT}/LICENSE.md",
        "bundesliga_legal.html": "https://www.bundesliga.com/de/bundesliga/info/rechtliche-hinweise",
        "football_data_org_pricing.html": "https://www.football-data.org/pricing",
        "football_data_org_terms.html": "https://www.football-data.org/client/register",
    }
    receipts = {}
    for name, url in urls.items():
        item = {"url": url, "retrieved_at": datetime.now(timezone.utc).isoformat()}
        try:
            response = requests.get(url, timeout=(8, 30))
            item.update(http_status=response.status_code, final_url=response.url,
                        content_type=response.headers.get("Content-Type"))
            response.raise_for_status()
            if len(response.content) > 2_000_000:
                raise ValueError("Evidence response too large")
            (EVIDENCE/name).write_bytes(response.content)
            item.update(status="fetched", sha256=sha(EVIDENCE/name))
        except (requests.RequestException, ValueError) as exc:
            item.update(status="failed", error=type(exc).__name__)
        receipts[name] = item
        save(EVIDENCE/"receipts.json", receipts)
        print(name, item["status"], flush=True)


def csv_file(name: str, rows: list[dict], fields: list[str] | None = None) -> None:
    """Preserve nulls as empty cells and structured values as explicit JSON."""
    with (OUT/name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False, sort_keys=True) if isinstance(value, (list, dict)) else value for key, value in row.items()})


def build() -> dict:
    """Build only from verified CC0 inputs; keep all previous batches unchanged."""
    old_receipts = json.loads((RAW/"receipts.json").read_text())
    receipts = json.loads((EVIDENCE/"receipts.json").read_text())
    if old_receipts["commits"]["openfootball"] != sc.COMMIT:
        raise ValueError("Unreviewed source version")
    for name in ("readme.md", "license.md"):
        if receipts[name].get("status") != "fetched" or sha(EVIDENCE/name) != receipts[name]["sha256"]:
            raise ValueError("Missing permission/schema evidence")
    if "CC0 1.0 Universal" not in (EVIDENCE/"license.md").read_text():
        raise ValueError("Unexpected license")
    inputs = {}
    for season in sc.PROCESS_ORDER:
        name = "openfootball/"+season.replace("/", "-")+".json"
        if sha(RAW/name) != old_receipts["receipts"][name]["sha256"]:
            raise ValueError("Changed cached input: "+name)
        inputs[name] = old_receipts["receipts"][name]
    old = {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT/"outputs/team_style").rglob("*")) if p.is_file()}
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT/"protocol.md").write_bytes(PROTOCOL.read_bytes())
    config = {"source_commit": sc.COMMIT, "team": sc.TEAM, "process_order": sc.PROCESS_ORDER,
              "window_matches": sc.WINDOW, "reset_at_season": True,
              "same_date_history": "excluded", "unknown_score": "retain_null_no_fallback",
              "advanced_fields": sc.UNAVAILABLE, "statistical_inference": False}
    save(OUT/"config.json", config)
    save(OUT/"execution_freeze.json", {"recorded_at": datetime.now(timezone.utc).isoformat(),
        "analysis_nature": "exploratory_descriptive_known_catalog", "protocol_sha256": sha(PROTOCOL),
        "config_sha256": sha(OUT/"config.json"), "inputs": inputs,
        "code": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), ROOT/"analytics/football_analytics/season_continuity.py"]},
        "scope": "no new model, no style validation, no retrospective preregistration"})
    save(OUT/"legacy_preservation.json", {"files": old})
    all_matches, failures = [], []
    for season in sc.PROCESS_ORDER:
        rows, errors = sc.normalize(json.loads((RAW/"openfootball"/(season.replace("/", "-")+".json")).read_text()), season)
        all_matches.extend(rows); failures.extend(errors)
    all_matches.sort(key=lambda r: (r["season"], r["date"] or "", r["match_id"]))
    team = sc.with_rolling(sc.team_records(all_matches, sc.TEAM))
    legacy_path = ROOT/"outputs/team_style/20261018-leverkusen-style-v1a/summary.json"
    legacy = json.loads(legacy_path.read_text())
    lookup = {(r["date"], ALIASES.get(r["home"]), ALIASES.get(r["away"])): r for r in legacy["matches"]}
    alignment = []
    for row in team:
        detail = lookup.get((row["date"], row["home"], row["away"])) if row["season"] == "2023/24" else None
        same_score = bool(detail and detail["score"] == [row["home_goals"], row["away_goals"]])
        if same_score:
            row["detail_match_id"] = detail["match_id"]
        row["detail_status"] = "verified_legacy_link" if same_score else "no_event_data"
        alignment.append({"match_id": row["match_id"], "season": row["season"], "date": row["date"],
                          "detail_match_id": row["detail_match_id"], "status": row["detail_status"],
                          "same_score": same_score if detail else None})
    seasons, league, fields = [], [], []
    for season in sc.SEASONS:
        matches = [r for r in all_matches if r["season"] == season]
        selected = [r for r in team if r["season"] == season]
        audit = sc.coverage(matches)
        for name in sorted({r["home"] for r in matches} | {r["away"] for r in matches}):
            record = {"season": season, "team": name, **sc.aggregate(sc.team_records(matches, name))}
            league.append(record)
        others = [r for r in league if r["season"] == season and r["team"] != sc.TEAM]
        reference = {key: sum(r["metrics"][key] for r in others)/len(others) if audit["result_complete"] else None for key in sc.METRICS}
        seasons.append({"season": season, **sc.aggregate(selected), "league_coverage": audit,
                        "league_reference": reference, "league_reference_status": "unadjusted_descriptive" if audit["result_complete"] else "unavailable_incomplete_results",
                        "legacy_event_matches": sum(r["detail_match_id"] is not None for r in selected)})
        for key in ("date", "full_time_score", *sc.METRICS, *sc.UNAVAILABLE):
            count = sum(r["eligible"] for r in selected) if key not in sc.UNAVAILABLE else 0
            fields.append({"season": season, "field": key, "valid_matches": count, "expected_matches": 34,
                           "status": "available" if count == 34 else "not_in_licensed_source",
                           "source": "OpenFootball", "definition": "score.ft" if key == "full_time_score" else key})
    sources = {"admitted": {"name": "OpenFootball", "commit": sc.COMMIT, "license": "CC0-1.0",
                 "url": "https://github.com/openfootball/football.json", "receipts": inputs,
                 "license_receipt": receipts["license.md"], "readme_receipt": receipts["readme.md"]},
               "not_admitted": [
                 {"name": "Bundesliga official statistics", "reason": "automated_use_restricted_no_permission_obtained", "url": receipts["bundesliga_legal.html"]["url"]},
                 {"name": "football-data.org Statistics Add-On", "reason": "no_entitlement_or_historical_field_coverage_verified", "url": receipts["football_data_org_pricing.html"]["url"]}],
               "evidence_receipts": receipts, "no_supplier_contact_or_purchase": True,
               "legal_notice_review": {"method": "web_search_tool_cached_page", "date": "2026-10-20", "section": "2.2", "finding": "automated_use_restricted", "direct_fetch": "403_retained_no_bypass"},
               "archive_semantics": "retrospective snapshot; original publication times unknown"}
    summary = {"run_id": sc.RUN, "status": "completed_results_layer_advanced_fields_missing", "team": sc.TEAM,
               "source": "OpenFootball", "source_commit": sc.COMMIT, "license": "CC0-1.0",
               "source_url": sources["admitted"]["url"], "seasons": seasons, "matches": team,
               "league": league, "field_coverage": fields, "config": config, "sources": sources,
               "failures": failures, "style_validation": "not_performed",
               "total_team_matches": len(team), "advanced_fields_available": False,
               "legacy_files_unchanged": len(old)}
    save(OUT/"summary.json", summary); save(OUT/"sources.json", sources)
    csv_file("match_records.csv", team)
    csv_file("league_matches.csv", all_matches)
    csv_file("league_summary.csv", [{k: v for k, v in r.items() if k != "metrics"} | r["metrics"] for r in league])
    csv_file("field_coverage.csv", fields); csv_file("legacy_links.csv", alignment)
    csv_file("failures.csv", failures, ["season", "match_id", "source_index", "home", "away", "reason"])
    for en in (False, True):
        lines = ["# Three-season results foundation" if en else "# 勒沃库森连续三季基础记录",
                 "", sc.RUN, "",
                 "Completed: licensed fixtures/results and a rolling timeline. NOT completed: per-match shots, possession, passing or tactical-style validation." if en else "已完成：有明确许可的逐场赛程/比分与滚动时间轴。未完成：逐场射门、控球、传球与战术风格验证。",
                 "", "|Season|Valid fixtures|W/D/L|GF/GA|Result points|League results|" if en else "|赛季|有效比赛|胜/平/负|进球/失球|比赛积分|联赛有效比分|",
                 "|---|---|---|---|---|---|"]
        for r in seasons:
            lines.append(f"|{r['season']}|{r['scored']}/{r['fixtures']}|{r['wins']}/{r['draws']}/{r['losses']}|{r['goals_for_total']}/{r['goals_against_total']}|{r['result_points_total']}|{r['league_coverage']['valid_results']}/306|")
        lines += ["", "## Definitions" if en else "## 定义",
                  "P_i = 3 I(GF_i > GA_i) + I(GF_i = GA_i). Mean = sum(z_i) / n_valid. Win% = 100 sum(I(win_i)) / n_valid. Clean-sheet% = 100 sum(I(GA_i=0)) / n_valid.",
                  "R_i = (z_i + ... + z_(i-4))/5. Requires five valid scheduled matches within one season. A separate prior-only value uses dates strictly before the selected match; same-date outcomes are excluded. No cross-season carry-over." if en else "R_i = (z_i + ... + z_(i-4))/5。仅同赛季连续5个赛程记录全部有效时计算。另提供日期严格早于该场的此前5场值，同日结果排除，不跨季续接。",
                  "", "## Coverage and boundaries" if en else "## 覆盖和边界",
                  f"All {len(team)} team fixtures are retained, including every loss, draw and scoreless match. {len(failures)} ambiguous league rows are retained without score imputation." if en else f"保留本队全部{len(team)}场，包括所有失利、平局和无进球场次。联赛{len(failures)}条歧义记录保留，不补造比分。",
                  "2025/26 league reference is unavailable until the ambiguous score shorthand is resolved; the team itself has 34 explicit full-time scores. No ranking from incomplete league results." if en else "2025/26联赛简写比分未核实时不计算新联赛基准线或完整排名；本队34场均有明确全场比分。",
                  "Shots, possession, passes, crosses, xG, pressures and recoveries remain null, not zero. Annual official totals are not spread across matches. No goals-per-shot or xG efficiency can be computed." if en else "射门、控球、传球、传中、xG、压迫及夺回均为null而不是0。不把官方赛季总数分摊到每场，不计算射门转化率或xG效率。",
                  "Past-date filtering prevents using later outcomes, but the downloaded archive does not prove historical data availability. Timezone and provider revision history are unknown; no predictive claim is made." if en else "此前日期筛选避免计算使用未来赛果，但下载的历史归档不能证明当时已可得。时区及供应商回修记录未知，不作预测结论。",
                  "All existing detailed analyses, league controls and counterexamples are unchanged. 2023/24 links only navigate to separately sourced StatsBomb evidence. Other seasons have no event replay." if en else "旧精细分析、联赛对照、反例不变；2023/24链接只跳转至独立StatsBomb证据，不混合指标。其余赛季无事件回放。",
                  "This is a longitudinal results layer, not proof of a distinctive or stable playing style. No tests of significance, adjustment for strength, training, or private reviews." if en else "这是连续赛季结果基础层，不是独有或稳定打法证据。未作显著性检验、实力调整、训练或私人评价。",
                  "", "## Source and reuse" if en else "## 来源与复用",
                  f"[OpenFootball / CC0](https://github.com/openfootball/football.json/tree/{sc.COMMIT}). Fixed cached inputs, permission receipts and SHA256 are in sources.json and execution_freeze.json. Community-maintained, not an error-free official feed." if en else f"[OpenFootball / CC0](https://github.com/openfootball/football.json/tree/{sc.COMMIT})。固定缓存、许可回执和SHA256见sources.json及execution_freeze.json。社区维护，不是无误差的官方数据流。",
                  "Official Bundesliga terms restrict automated use; no statistical pages were batch-collected. football-data.org lists a statistics add-on, but historical field coverage and entitlement are unverified. No purchase or account creation." if en else "德甲官方条款限制自动化使用，本轮不批量采集统计页。football-data.org列有统计附加包，但历史逐场覆盖与账户权限未核实。未购买或创建账户。",
                  "", "## Next step" if en else "## 下一步",
                  "Obtain a licensed three-season match-stat sample and a field-by-match coverage matrix before adding shots or possession. Never merge providers silently or overwrite frozen outputs." if en else "取得有授权的三季逐场统计样本及字段覆盖矩阵后，再增加射门与控球。不得静默混合供应商或覆盖冻结产物。"]
        (OUT/("report.en.md" if en else "report.md")).write_text("\n".join(lines)+"\n")
    if any(sha(ROOT/name) != digest for name, digest in old.items()):
        raise ValueError("Legacy artifacts changed during build")
    save(OUT/"manifest.json", {"run_id": sc.RUN, "status": "completed", "raw_data_publication": False,
         "personal_records": "excluded", "files": {p.name: sha(p) for p in sorted(OUT.iterdir()) if p.is_file()}})
    return {"run_id": sc.RUN, "seasons": seasons, "legacy_linked": sum(r["detail_match_id"] is not None for r in team), "failure_rows": len(failures)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-only", action="store_true")
    args = parser.parse_args()
    evidence() if args.evidence_only else print(json.dumps(build(), ensure_ascii=False, indent=2))
