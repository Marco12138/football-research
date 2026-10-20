"""Publish a reproducible metadata-only admission audit, not a style experiment."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import source_readiness as sr

CACHE = ROOT/"data/downloads/source_readiness"/sr.RUN
OUT = ROOT/"outputs/team_style"/sr.RUN


def sha(path: Path) -> str:
    """Hash source bytes, not timestamps or a mutable URL."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, value: object) -> None:
    """Write derived JSON with stable key ordering for content-aware caching."""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)+"\n")


def csv_file(path: Path, rows: list[dict]) -> None:
    """Write a small downloadable audit table, including failed observations."""
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def build() -> dict:
    """Check pinned catalogs, retain gaps and refuse unready cross-season claims."""
    receipts = json.loads((CACHE/"receipts.json").read_text())
    receipts["receipts"].update(json.loads((CACHE/"supplement.json").read_text())["receipts"])
    for name, row in receipts["receipts"].items():
        if row.get("sha256") and sha(CACHE/name) != row["sha256"]:
            raise ValueError("Changed source receipt: "+name)
    def read(name: str) -> object:
        """Parse only successfully fetched and hash-verified source documents."""
        if receipts["receipts"][name]["status"] != "fetched":
            raise ValueError("Unavailable required catalog: "+name)
        return json.loads((CACHE/name).read_text())
    iterations = read("impect/data/iterations.json")
    matches = read("impect/data/matches/matches_743.json")
    ic = sr.schedule_coverage([(str(m["homeSquadId"]), str(m["awaySquadId"])) for m in matches], [str(m["id"]) for m in matches])
    if len(iterations) != 1 or iterations[0]["dataVersion"] != "V3" or not ic["complete_schedule"] or not all(m["available"] for m in matches):
        raise ValueError("Catalog changed: review evidence before changing the admission conclusion")
    competitions = [r for r in read("statsbomb/data/competitions.json") if r["competition_id"] == 9]
    if {r["season_id"] for r in competitions} != {27, 281}:
        raise ValueError("New StatsBomb season: manual source review required")
    sb = read("statsbomb/matches/281.json")
    if len(sb) != 34 or not all("Bayer Leverkusen" in {m["home_team"]["home_team_name"],m["away_team"]["away_team_name"]} for m in sb):
        raise ValueError("StatsBomb coverage changed")
    dfl = read("dfl/figshare.json")
    dfl_top = [f for f in dfl["files"] if f["name"].startswith("DFL_03_02_events_raw_DFL-COM-000001")]
    dfl_second = [f for f in dfl["files"] if f["name"].startswith("DFL_03_02_events_raw_DFL-COM-000002")]
    if len(dfl_top) != 2 or len(dfl_second) != 5 or dfl["license"]["url"] != "https://creativecommons.org/licenses/by/4.0/":
        raise ValueError("DFL admission evidence changed")
    results = []
    for season in sr.SEASONS:
        games = read("openfootball/"+season.replace("/", "-")+".json")["matches"]
        c = sr.schedule_coverage([(g["team1"],g["team2"]) for g in games], [f"{g['date']}:{g['team1']}:{g['team2']}" for g in games])
        scored = sum(isinstance(g.get("score"),dict) and isinstance(g["score"].get("ft"),list)
                     and len(g["score"]["ft"]) == 2 for g in games)
        c.update(season=season, scored=scored, unverified_score_format=len(games)-scored, kind="results_not_events")
        results.append(c)
    spi_valid = {"season","date","league_id","spi1","spi2"}.issubset(set(next(csv.reader((CACHE/"spi/matches.csv").read_text().splitlines()), [])))
    if spi_valid:
        raise ValueError("SPI feed restored: inspect coverage before admitting it")
    sources = []
    def row(key: str, name: str, kind: str, season: str, zh: tuple[str, str, str], en: tuple[str, str, str], url: str, **flags: object) -> None:
        """Keep coverage, permission and time semantics visibly separate."""
        r = {"id": key, "name": name, "kind": kind, "season": season, "url": url,
             "coverage": {"zh": zh[0], "en": en[0]}, "rights": {"zh": zh[1], "en": en[1]},
             "time": {"zh": zh[2], "en": en[2]}, **flags}
        r["admission"] = sr.admission(r); sources.append(r)
    row("impect_open", "IMPECT Open Data", "events", "2023/24",
        ("306场、18队各34场；公开目录仅此一季。是已有基准，不是第二季。", "研究用途许可附限制；须署名，不可转发原始数据或商用。", "当前目录V3；元数据含事后重算日期，不能拿来证明赛前评级可得。"),
        ("306 games, 18 teams, 34 each; the public catalog contains only this baseline season.", "Restricted research terms; attribution required, no raw redistribution or commercial use.", "Catalog version V3; retrospective calculation dates do not establish prematch rating availability."),
        "https://github.com/ImpectAPI/open-data", coverage_verified=True, reuse_verified=True, time_verified=True, definitions_matched=True, event_files_verified=True)
    row("impect_customer", "IMPECT Customer API", "events", "2022/23",
        ("官方SDK示例列出德甲2022/23 iteration 518；未取得授权目录或306个事件文件。2024/25、2025/26完整覆盖待供应商确认。", "需客户数据授权；SDK的MIT许可不是比赛数据许可，未调用受限API。", "当前SDK支持V5，不支持V3。须同版两季导出与字段迁移审计，不能直接拼接。"),
        ("Official SDK example lists Bundesliga 2022/23 iteration 518; no entitled catalog or 306 event files obtained. Full 2024/25 and 2025/26 coverage remains unverified.", "Customer data entitlement required; the MIT SDK license does not license match data. No restricted API was called.", "Current SDK supports V5, not V3. Require matched-version exports and a definition audit for both seasons."),
        "https://github.com/ImpectAPI/impectPy")
    row("statsbomb", "StatsBomb Open Data", "events", "2023/24",
        ("德甲目录仍仅2015/16与2023/24；近四季仅2023/24，34场全是勒沃库森，不是306场全联赛。", "官方使用条款与署名要求；历史下载保持本地，旧衍生成果保留。", "同一JSON格式不保证采集定义、Pressure/Carry标注或xG版本跨季相同。"),
        ("Bundesliga catalog still has 2015/16 and 2023/24 only. Of the recent seasons, 34 Leverkusen games in 2023/24, not a 306-game league.", "Official terms and attribution apply. Historical inputs stay local and old derived results remain unchanged.", "A shared JSON schema does not prove identical collection definitions, Pressure/Carry annotation or xG versions."),
        "https://github.com/statsbomb/open-data")
    row("dfl", "DFL / Sportec IDSSE", "events", "2022/23",
        ("获授权开放集仅2场德甲＋5场德乙；不下载约2.6GB位置文件，不当作完整赛季。", "Figshare数据许可CC BY 4.0，论文明确DFL授权。", "另一个供应商与采集定义，可用于独立方法验证，不能补齐IMPECT赛季。"),
        ("Authorized open set: 2 Bundesliga and 5 second-division games. No multi-gigabyte tracking download; not a complete season.", "Figshare data: CC BY 4.0; the paper confirms DFL authorization.", "A different provider and definition system, useful for independent methods work but not filling IMPECT season gaps."),
        "https://doi.org/10.6084/m9.figshare.28196177", reuse_verified=True)
    row("spi", "FiveThirtyEight SPI", "rating", "through 2023-06-13",
        ("官方停止更新日期为2023-06-13，无法覆盖2023/24基准季；CSV地址本次200跳转到新闻HTML，并非数据。", "仓库默认数据CC BY 4.0；许可存在不代表数据当前可下载。", "文档明确spi1/spi2为赛前值；字段语义可确认，但当前历史文件与两季覆盖未核验。"),
        ("Official update cutoff: 2023-06-13, before the 2023/24 baseline. The CSV URL returned HTTP 200 news HTML, not data.", "Repository data default: CC BY 4.0. Licensing does not establish current file availability.", "Documentation defines spi1/spi2 as prematch ratings, but the historical file and two-season coverage are unverified."),
        "https://github.com/fivethirtyeight/data/tree/master/soccer-spi", reuse_verified=True)
    row("clubelo", "ClubElo", "rating", "unverified",
        ("历史日期接口HTTPS连接超时、HTTP返回502；/API跳到主页。仅说明本次路径未验证，不证明数据不存在。", "未核实适用于批量研究与公网衍生展示的许可；不使用第三方搬运或绕过访问控制。", "历史分数的发布时间、当日赛果更新顺序、时区及回修机制仍未知。"),
        ("Historical HTTPS probe timed out, HTTP returned 502, and /API redirected home. These path failures do not prove data absence.", "Bulk research and public-derivative rights unverified; no third-party repacks or access-control bypass.", "Historical publication timing, same-day result updates, timezone and revision policy remain unknown."),
        "https://clubelo.com/")
    row("impect_rating", "IMPECT Squad Ratings", "rating", "unverified",
        ("官方SDK列有squad ratings / coefficients / match predictions，但未取得历史输出。", "与商业事件相同，须单独确认数据与衍生展示授权。", "赛季评级不自动等于历史赛前评级；需as-of接口和版本证据。同源事件生成的评级亦非外生实力。"),
        ("The SDK lists squad ratings, coefficients and match predictions; no historical output obtained.", "Customer data and public-derivative permissions must be established separately.", "Season ratings are not automatically historical prematch ratings; require as-of/version evidence. Event-derived ratings are not exogenous ability."),
        "https://github.com/ImpectAPI/impectPy")
    row("football_data", "football-data.co.uk", "market_proxy", "recent seasons",
        ("比分、射门汇总和赔率不是逐事件赛季，也不是直接的球队实力真值。", "当前条款限制自动化/产品用途；本轮仅核查条款，未新增获取赔率。", "开盘与收盘赔率语义不同；若获许可仍须核查采集时间，不能混用赛后信息。"),
        ("Scores, shot totals and odds are not league event streams or ground-truth team ability.", "Current terms restrict automated/product use; this run read terms only and acquired no new odds.", "Opening and closing odds have different semantics; licensed use would still require timestamp verification."),
        "https://www.football-data.co.uk/data")
    row("openfootball", "OpenFootball", "results", "2022/23–2025/26",
        ("四季各306场、18队各34场。前三季比分字段完整；2025/26仅294场有明确ft字段，另12场简写格式待核实。不替代事件或独立评级。", "CC0，已核查固定提交的LICENSE.md。", "可用严格较早日期比分另建因果代理，但需另行登记；本轮未新建评级，不称外生实力。"),
        ("Four seasons each have 306 fixtures, 18 teams with 34 games. The first three have complete ft fields; 2025/26 has 294 explicit ft records and 12 unverified shorthand scores. Not events or external ratings.", "CC0, verified LICENSE.md at the pinned commit.", "Earlier-date results could support a separately registered causal proxy; none was built here and it would not be exogenous strength."),
        "https://github.com/openfootball/football.json", reuse_verified=True)
    assert not any(r["admission"]["admitted"] for r in sources)
    OUT.mkdir(parents=True, exist_ok=False)
    old = {str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/"outputs/team_style").rglob("*")) if p.is_file() and OUT not in p.parents}
    failures = [{"artifact":n,"status":str(r.get("http_status", "network_error")),"reason":r.get("error","unknown"),"interpretation":"path_unverified_not_proof_of_absence"} for n,r in receipts["receipts"].items() if r["status"] != "fetched"]
    failures.append({"artifact":"spi/matches.csv","status":"200","reason":"redirected_html_not_csv","interpretation":"unusable_feed_despite_http_success"})
    for result in results:
        if result["unverified_score_format"]:
            failures.append({"artifact":"openfootball/"+result["season"],"status":"semantic_review_required","reason":f"{result['unverified_score_format']}_shorthand_scores_without_explicit_ft","interpretation":"not_used_for_ratings_or_matching"})
    summary = {"run_id":sr.RUN, "checked_at":receipts["checked_at"], "scope":list(sr.SEASONS),
               "status":"audit_completed_validation_blocked", "validation_protocol_status":"draft_blocked",
               "new_event_seasons_admitted":0,"external_ratings_admitted":0,"existing_full_event_seasons":1,
               "new_style_results":False,"sources":sources,"result_calendars":results,
               "commits":receipts["commits"],"scope_limit":"official sources inspected, not an exhaustive proof of worldwide nonavailability"}
    save(OUT/"summary.json",summary); save(OUT/"source_receipts.json",receipts)
    save(OUT/"legacy_preservation.json",{"files":old,"unchanged":True})
    csv_file(OUT/"coverage.csv",results); csv_file(OUT/"failures.csv",failures)
    csv_file(OUT/"admission.csv",[{"source":r["name"],"kind":r["kind"],"season":r["season"],"admitted":r["admission"]["admitted"],"missing_or_failed":";".join(r["admission"]["missing_or_failed"]),"url":r["url"]} for r in sources])
    protocol = ROOT/"docs/preregistration/2026-10-20-recent-source-admission.md"
    shutil.copy2(protocol,OUT/"protocol.md")
    for en in (False,True):
        lang = "en" if en else "zh"
        title = "Recent Bundesliga source readiness" if en else "近四季德甲数据与赛前评级准入审计"
        lines = ["# "+title,"",sr.RUN,"",
            "Audit complete; cross-season validation BLOCKED. No new style result or model fit." if en else "清点完成；跨季验证仍阻断。未新增风格结果或模型拟合。",
            "", "Scope: four most recent completed seasons, 2022/23–2025/26; 2022/23 starts slightly before the rolling four-year boundary. Incomplete 2026/27 and historical 2015/16 are excluded." if en else "范围：最近四个完整赛季2022/23–2025/26；2022/23开季略早于滚动四年边界。排除未完赛2026/27和历史2015/16。",
            "", "One existing full event season; ZERO new admitted event seasons and ZERO admitted external rating feeds. No team-history substitution for distinctive style." if en else "已有1个完整联赛事件赛季；新增准入事件赛季0个、合格外部评级0个。不以单队历史差异替代独有风格证据。"]
        for r in sources:
            lines += ["", "## "+r["name"], "", r["coverage"][lang], "", r["rights"][lang], "", r["time"][lang], "", f"[{'Official source' if en else '官方来源'}]({r['url']})"]
        lines += ["", "## "+("Next admission requirements" if en else "待取得的证据"), "",
            "Request IMPECT matched-version exports: baseline 2023/24 plus a complete 2022/23, 2024/25 or 2025/26 season; 306 unique fixtures, 18 teams, 34 games each. V3/V5 cannot be silently joined. If both seasons need re-exporting, retain the V3 result and use a new batch." if en else "优先向IMPECT确认同版导出：2023/24基准加2022/23、2024/25或2025/26完整一季。要求306唯一比赛、18队各34场、逐场可用字段。V3/V5不得直接拼接；两季重导出须另起批次保留V3原结果。",
            "", "Request explicit research/public-derivative rights, schema/version changes and archived prematch ratings with publication and input-cutoff timestamps. No provider was contacted, no subscription purchased, and no authentication bypassed." if en else "需要研究与公网衍生展示授权、定义/版本变更说明、带发布时间和输入截止时间的历史赛前评级。本轮没有代发邮件、购买订阅或绕过认证。",
            "", "Rating condition: t_input <= t_available < t_kickoff, with known timezone. A date without publication semantics is insufficient. A retrospective points proxy or season-final rank is not an external prematch rating." if en else "评级条件：t_input ≤ t_available < t_kickoff，时区已知。只有日期但无发布时间语义仍不足；历史积分代理或赛季末排名不是独立赛前评级。",
            "", "## "+("What is not concluded" if en else "本次没有得出什么"), "",
            "No claim of stable or unique Leverkusen style, no new effect sizes, no source pooling, no selection based on new-season outcomes. Existing clips, counterexamples, failed runs and private reviews are unchanged. The search covers listed official sources, not every possible dataset. Statistical validation remains a blocked draft, not a frozen active protocol." if en else "不声称勒沃库森独有或稳定风格，不计算新效应量，不混合供应商，不按新季结果选择数据。旧片段、反例、失败运行和私人意见均未改动。搜索限于列明的官方来源，不声称世界上不存在其他数据。统计方案仍是阻断草案，不冒充已冻结生效。",
            "", "## "+("Reproduction and failures" if en else "复现与失败记录"), "",
            "Run scripts/audit_recent_sources.py in a new destination, then --complete-catalog; scripts/build_source_readiness.py builds from hash-verified receipts and refuses overwrites. The initial IMPECT filename probe returned 404; the documented matches_743.json path succeeded in an additive receipt. Network failures and HTML redirects remain in failures.csv." if en else "新目录运行scripts/audit_recent_sources.py，再运行--complete-catalog；scripts/build_source_readiness.py仅从哈希核验后的快照生成，并拒绝覆盖。初次IMPECT文件名探测404；按文档修正为matches_743.json后以追加回执成功取得，原失败保留。网络失败和HTML跳转均在failures.csv保留。"]
        (OUT/("report.en.md" if en else "report.md")).write_text("\n".join(lines)+"\n")
    save(OUT/"execution_record.json", {"nature":"metadata_only_readiness_audit_no_style_outcomes", "protocol_status":"admission_only_validation_draft_blocked", "protocol_sha256":sha(protocol),"source_receipts_sha256":sha(CACHE/"receipts.json"),"supplement_sha256":sha(CACHE/"supplement.json"),"code_hashes":{str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),ROOT/"scripts/audit_recent_sources.py",ROOT/"analytics/football_analytics/source_readiness.py"]}})
    assert all(sha(ROOT/n) == h for n,h in old.items())
    save(OUT/"manifest.json",{"run_id":sr.RUN,"status":"completed","raw_data_publication":False,"personal_records":"excluded","files":{p.name:sha(p) for p in sorted(OUT.iterdir()) if p.is_file()}})
    print(json.dumps({"run_id":sr.RUN,"sources":len(sources),"new_event_seasons_admitted":0,"external_ratings_admitted":0,"failures":len(failures),"old_files_unchanged":len(old)}))
    return summary


if __name__ == "__main__":
    build()
