"""Build an append-only eight-feature league report from verified local IMPECT files."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import league_events as le
from football_analytics import team_context as tc
from build_team_style import save_csv, save_json, sha
from download_impect_open import CACHE, blob_sha


def build() -> Path:
    """Freeze code and data hashes before reading aggregate feature results."""
    out = ROOT/"outputs/team_style"/le.RUN
    out.mkdir(parents=True, exist_ok=False)
    receipt = json.loads((CACHE/"receipt.json").read_text())
    def read(name: str) -> object:
        """Load cached exact original JSON with both SHA-256 and Git blob checks."""
        import hashlib
        raw = gzip.decompress((CACHE/(name+".gz")).read_bytes())
        if hashlib.sha256(raw).hexdigest() != receipt[name]["sha256"] or blob_sha(raw) != receipt[name]["git_blob"]:
            raise ValueError("Changed source: " + name)
        return json.loads(raw)
    protocol = ROOT/"docs/preregistration/2026-10-18-impect-league.md"
    shutil.copy2(protocol, out/"protocol.md")
    cfg = le.LeagueConfig()
    save_json(out/"execution_freeze.json", {"run_id": le.RUN, "protocol_commit": "8745700",
        "started_at": datetime.now(timezone.utc).isoformat(), "config": asdict(cfg),
        "protocol_sha256": sha(protocol), "source_commit": le.COMMIT, "source_receipt_sha256": sha(CACHE/"receipt.json"),
        "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), ROOT/"analytics/football_analytics/league_events.py", ROOT/"analytics/football_analytics/team_context.py"]},
        "nature": "exploratory_descriptive_no_training"})
    matches, squads = read("data/matches/matches_743.json"), read("data/squads/squads_743.json")
    names = le.validate_schedule(matches, squads)
    if le.TARGET not in names.values():
        raise ValueError("Target name mismatch: " + repr(names))
    rows, games, quality = [], [], []
    for i, m in enumerate(sorted(matches, key=lambda x: (x["scheduledDate"], x["id"]))):
        r, g, q = le.match_cells(read(f"data/events/events_{m['id']}.json"), m, names, cfg)
        rows.extend(r); games.append(g); quality.append(q)
        if i % 50 == 0:
            print(f"Processed {i+1}/306", flush=True)
    comparisons, raw, strengths = le.compare_season(rows, games, cfg)
    totals = Counter()
    for q in quality:
        totals.update({k: v for k,v in q.items() if k != "match_id"})
    # A second source checks final scores only, never supplies event numerators.
    fd = tc.read_league((ROOT/"data/downloads/team_context/D1-2324.csv").read_bytes())
    aliases = {"Bayer 04 Leverkusen": "Bayer Leverkusen", "1. FC Köln": "FC Köln", "1. FC Heidenheim 1846": "FC Heidenheim",
        "1. FSV Mainz 05": "FSV Mainz 05", "SV Darmstadt 98": "Darmstadt 98", "FC Bayern München": "Bayern Munich",
        "SV Werder Bremen": "Werder Bremen", "1. FC Union Berlin": "Union Berlin",
        "TSG 1899 Hoffenheim": "Hoffenheim", "RasenBallsport Leipzig": "RB Leipzig", "VfL Bochum": "Bochum",
        "VfL Wolfsburg": "Wolfsburg", "SC Freiburg": "Freiburg", "FC Augsburg": "Augsburg"}
    lookup = {(r["date"], r["home"], r["away"]): r["score"] for r in fd}
    score_audit = [{"match_id": g["match_id"], "matched": lookup.get((g["date"], aliases.get(g["home"],g["home"]), aliases.get(g["away"],g["away"]))) == g["score"]} for g in games]
    summary = {"run_id": le.RUN, "source": "IMPECT Open Data", "source_commit": le.COMMIT,
        "source_url": f"https://github.com/ImpectAPI/open-data/tree/{le.COMMIT}", "season": "2023/24", "team": le.TARGET,
        "coverage": {"matches": len(matches), "teams": len(names), "matches_per_team": 34, "events": totals["events"],
                     "score_join_pass": sum(x["matched"] for x in score_audit), "event_files_verified": len(matches)},
        "quality": dict(totals), "config": asdict(cfg), "comparisons": comparisons, "teams": raw,
        "available_sources": [
            {"source": "IMPECT", "season": "2023/24", "matches": 306, "complete_teams": 18, "type": "事件", "status": "已下载并逐文件核验；本轮18队统一重算"},
            {"source": "StatsBomb", "season": "2023/24", "matches": 34, "complete_teams": 1, "type": "事件+360快照", "status": "仅勒沃库森完整；其余球队各2场，不做全赛季排名"},
            {"source": "Football-Data", "season": "2023/24", "matches": 306, "complete_teams": 18, "type": "比赛汇总", "status": "旧参照保留；不是逐事件数据"},
            {"source": "Wyscout公开研究数据", "season": "2017/18", "matches": None, "complete_teams": None, "type": "历史事件", "status": "官方论文确认另一个赛季；本轮未下载，不替代2023/24"}],
        "limitations": ["这是换用IMPECT后对18队统一重算的新口径，不是把其他队接到旧StatsBomb分母上。",
            "八项并列为探索性描述；95%区间未作多重比较确认，不报告球队独有或战术因果。",
            "先前比分、主客场及赛前积分率只控制部分情境；红牌、阵容、赛程密度等未控制。",
            "成功传球需要接收队友压力低于80，NEUTRAL不算SUCCESS，不能等同StatsBomb完成率。",
            "夺回位置不是防线高度或压迫频率；射门距离不是射门价值或效率评分。",
            "相同比赛的不同供应商不是独立比赛复现；事件数据不能补造连续跑动或不可见对手。",
            "原始IMPECT数据仅本地研究，不上传GitHub或网站；公开衍生统计署名IMPECT。",
            "旧StatsBomb逐特征切片及反例继续保留，只是同类概念说明，不冒充IMPECT事件原文。"],
        "bridge": {"status": "design_only_not_trained", "hypotheses": [
            "球队事件画像提供起点之前的动作习惯先验，不等同此刻最佳选择。",
            "在可匹配比赛上对比事件信息与事件+已观测几何，用真实后续动作评分。",
            "检验局部规则提出的方向性预测是否在更多比赛出现，同时保留违背规则的片段。"],
            "gates": ["先核验事件-追踪匹配与时间对齐", "严格此前比赛画像、同样本整场留出", "训练侧选参，逐场报告增量与反例", "低数据模型只在经过验证的目标上扩展，不能输出虚构位置"]}}
    save_json(out/"summary.json", summary)
    save_csv(out/"league_features.csv", raw)
    save_csv(out/"comparisons.csv", comparisons)
    save_csv(out/"quality.csv", quality)
    save_csv(out/"prematch_strength.csv", strengths)
    save_csv(out/"score_audit.csv", score_audit)
    save_json(out/"source_hashes.json", receipt)
    report = ["# 同赛季全联赛事件比较", "", "本轮完成IMPECT全18队统一口径的追加探索分析。不是预测训练或因果辨识。", "",
        f"306场，18队各34场，{totals['events']:,}条事件；原文件逐个校验；最终比分外部核对{summary['coverage']['score_join_pass']}/306。",
        "", "|指标|本队原值|其他队原值|情境校正本队|情境校正其他队|差值95%区间|覆盖|有效抽样|", "|---|---:|---:|---:|---:|---|---:|---:|"]
    for r in comparisons:
        report.append(f"|{r['label']}|{r['raw_a']:.3f}|{r['raw_b']:.3f}|{r['standardized_a']}|{r['standardized_b']}|{r['interval']}|{r['reference_coverage']:.1%}|{r['valid_bootstrap']}|")
    report += ["", "## 全部边界", *['- '+x for x in summary['limitations']], "", "## 跨尺度研究", *['- '+x for x in summary['bridge']['hypotheses']],
        "", "尚未训练、没有新的预测准确率。完整公式、先验分层与参数见protocol.md。", "", "Data: IMPECT. https://github.com/ImpectAPI/open-data"]
    (out/"report.md").write_text("\n".join(report)+"\n")
    save_json(out/"manifest.json", {"run_id": le.RUN, "status": "completed", "files": {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()},
        "raw_data_publication": False, "personal_records": "excluded"})
    print(json.dumps(summary["coverage"]), flush=True)
    return out


if __name__ == "__main__":
    print(build())
