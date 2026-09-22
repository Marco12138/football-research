"""Present audited clock and denominator evidence without publishing new model scores."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def save(path: Path, value: dict) -> None:
    """Serialize finite public JSON, including explicit unavailable values."""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def match_summary(mid: str, tables: dict[str, list[dict]], dependency: dict) -> dict:
    """Keep the native and application time audits separate and expose every failure."""
    events = [r for r in tables["event_clock_summary"] if r["match_id"] == mid and r["event_subtype"] == "all"]
    phases = [r for r in tables["phase_checks"] if r["match_id"] == mid and r["sequence"] == "legacy_loaded"]
    stamps = [r for r in tables["timestamp_quality"] if r["match_id"] == mid and r["sequence"] == "legacy_loaded"]
    states = [r for r in tables["state_checks"] if r["match_id"] == mid]
    result = {"match_id": mid, "source": "SkillCorner", "native_rows": dependency["native_rows"],
              "loaded_rows": dependency["legacy_loaded_rows"], "discarded_rows": dependency["discarded_rows"],
              "provider_detected_ratio": dependency["provider_detected_ratio"],
              "dependency_unchanged": dependency["unchanged"], "feature_anchors": dependency["before"]["player_anchors"],
              "dependency_status": dependency["status"], "phase_count": len(phases),
              "phase_issues": sum(r["status"] != "ok" for r in phases),
              "phase_missing_end_collapses": sum(bool(r["legacy_missing_end_collapse"]) for r in phases),
              "phase_interior_conflicts": sum(r["conflicting_interior_rows"] for r in phases),
              "phase_shared_boundaries": sum(r["shared_team_change_boundary_rows"] for r in phases),
              "possession": dependency["possession"], "horizons": []}
    for k in ("events", "engagement_start_matches", "physical_start_only", "neither_start_matches", "unavailable",
              "end_time_mismatches", "end_time_unavailable"):
        result[k] = sum(r[k] for r in events)
    for k in ("frames", "known_after_unknown", "turnover_from_previous_period", "active_transition_from_previous_period",
              "invalid_elapsed", "same_period_turnover_comparable", "row_elapsed_disagreement",
              "outside_pitch_ball_frames", "outside_pitch_distance_fallback"):
        result["state_"+k] = sum(r[k] for r in states)
    for h in (.2, .4, 1., 2., 3.):
        group = [r for r in stamps if r["horizon_seconds"] == h]
        maxima = [r["maximum_horizon_error_seconds"] for r in group if r["maximum_horizon_error_seconds"] is not None]
        result["horizons"].append({"seconds": h, "pairs": sum(r["comparable_index_pairs"] for r in group),
                                   "incorrect_duration_pairs": sum(r["incorrect_duration_pairs"] for r in group),
                                   "maximum_error_seconds": max(maxima) if maxima else None})
    return result


def figures(out: Path, matches: list[dict], offball: list[dict]) -> None:
    """Draw measured categories without treating eligibility or field semantics as truth."""
    (out/"figures").mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 4.4), layout="constrained")
    bottom = [0]*len(matches)
    keys = (("engagement_start_matches", "Engagement start", "#287a75"),
            ("physical_start_only", "Physical start only", "#cb9850"),
            ("neither_start_matches", "Neither", "#b9515f"), ("unavailable", "Unavailable", "#777777"))
    for key, label, color in keys:
        values = [r[key] for r in matches]
        ax.bar([r["match_id"] for r in matches], values, bottom=bottom, label=label, color=color)
        bottom = [a+b for a, b in zip(bottom, values)]
    ax.set(title="SkillCorner | onset clock audit | no automatic correction", ylabel="On-ball engagement events")
    ax.tick_params(axis="x", rotation=35); ax.legend(fontsize=8, ncol=2)
    ax.grid(axis="y", alpha=.15); ax.set_axisbelow(True)
    fig.savefig(out/"figures/event_clock_semantics.png", dpi=170); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8.5, 4), layout="constrained")
    for offset, key, label, color in ((-.24, "same_over_all", "Same / all", "#b9515f"),
                                    (0, "eligible_over_all", "Eligible / all", "#536c91"),
                                    (.24, "same_over_eligible", "Same / eligible", "#287a75")):
        ax.bar([i+offset for i in range(len(offball))], [100*r[key] if r[key] is not None else 0 for r in offball],
               width=.23, label=label, color=color)
    ax.set(xticks=list(range(len(offball))), xticklabels=[r["match_id"].replace("sample-game-", "Game ") for r in offball],
           ylim=(0, 105), ylabel="Frame fraction (%)", title="Metrica | denominator audit | not marking accuracy")
    ax.legend(fontsize=9); ax.grid(axis="y", alpha=.15); ax.set_axisbelow(True)
    fig.savefig(out/"figures/offball_denominators.png", dpi=170); plt.close(fig)


def finish(out: Path, manifest: dict, tables: dict[str, list[dict]], dependencies: list[dict],
           offball: list[dict], envelope: list[dict]) -> None:
    """Complete an immutable audit with a bounded public summary and explicit next gates."""
    matches = [match_summary(d["match_id"], tables, d) for d in dependencies]
    figures(out, matches, offball)
    fields = ("events", "engagement_start_matches", "physical_start_only", "neither_start_matches", "unavailable",
              "phase_count", "phase_issues", "phase_missing_end_collapses", "phase_interior_conflicts", "phase_shared_boundaries",
              "state_frames", "state_row_elapsed_disagreement", "state_active_transition_from_previous_period",
              "state_outside_pitch_distance_fallback", "feature_anchors", "native_rows", "loaded_rows", "discarded_rows")
    totals = {key: sum(r[key] for r in matches) for key in fields}
    totals["dependency_passed_matches"] = sum(r["dependency_status"] == "passed" for r in matches)
    totals["incorrect_duration_pairs_1s"] = sum(next(h["incorrect_duration_pairs"] for h in r["horizons"] if h["seconds"] == 1) for r in matches)
    limits = ["本轮是十场既有 SkillCorner 的只读探索性审计，不是训练或留出预测成绩；Metrica 三场仅复算旧 CSV。",
              "身体活动开始与对抗接触开始属于不同事件语义；不逐行选择较小差值，也未修正旧标签一致率。",
              "动态事件字段扰动不变仅验证本项目客户端依赖；供应商阶段标签生成的在线因果性仍为 unknown。",
              "原生时间、阶段边界或回退问题只登记影响范围，本轮不修改预处理、标签、预测目标或旧模型。",
              "同一对象/有资格帧衡量规则条件下连续性，不是盯防真值；失去资格不等于换人或身份错误。",
              "六格内层包络只适用于已见训练/验证组合与有限网格，不是外层重拟合或连续参数空间的上界。",
              "90主例含85单候选与5多候选；旧60例不合并，没有人工判断就不计算有效率。",
              "没有运行 S3/S4、P3/P5 或九场保留集，没有升级默认模型或改变任何工程/科学门槛。"]
    public = {"run_id": manifest["run_id"], "kind": "clock_semantics_audit", "nature": manifest["nature"],
              "protocol_commit": manifest["protocol_commit"], "reference_run": "20260921-cover-ratio-v1",
              "models_refitted": False, "default_model_changed": False, "s4_authorized": False,
              "matches": matches, "totals": totals, "offball_denominators": offball, "inner_grid_envelope": envelope,
              "semantic_mapping_status": "review_required_no_automatic_mapping",
              "supplier_label_online_causality": "unknown", "limitations": limits,
              "review_sample": {"main_cases": 90, "single_candidate": 85, "multiple_candidate": 5, "repeat_judgments": 30,
                                "old_sample_combined": False, "assessment": "pending_human_review"},
              "figures": ["event_clock_semantics.png", "offball_denominators.png"],
              "downloads": ["event_clock_checks.csv", "event_clock_summary.csv", "phase_checks.csv", "timestamp_quality.csv",
                            "state_checks.csv", "state_dependency.json", "offball_denominators.csv", "inner_grid_envelope.csv",
                            "inner_grid_profile.csv", "execution_freeze.json", "manifest.json", "report.md"]}
    lines = ["# SkillCorner 时间语义与 S1/S2 分母审计", "", "## 〇、本次任务", "只读核查动态事件、阶段标签和原生时间的依赖，保留所有旧分数并追加解释。", "",
             "## 一、数学口径", r"\[\delta_e^{eng}=t_{track}(f_{eng})-t_{event},\quad\delta_e^{phys}=t_{track}(f_{phys})-t_{event}.\]",
             "两者分别以旧审计0.1秒容差核对；不选较小差值修复，不拟合偏移。",
             r"\[S/N=(V/N)(S/V),\quad G_{a\to b}^{grid}=100\left(1-\frac{\min_{\lambda\in\Lambda} RMSE_b(M_{a,\lambda})}{RMSE_b(M_{a,0.62})}\right).\]",
             "N为全帧，V为有资格帧，S为保持起点对象帧。网格包络是训练一场、验证一场的已见描述，不是两场重拟合后的外层上界。",
             "## 二、数据与依赖", f"SkillCorner十场，原始{totals['native_rows']}行，现有加载器保留{totals['loaded_rows']}行；供应商平滑与在线标签可得性unknown。",
             f"审计协议提交：{manifest['protocol_commit']}。输入、代码SHA-256见execution_freeze.json。来源不混池、九场未访问。",
             "现有状态依赖 phases_of_play 的帧区间，缺失处用2.5米最近球员回退；动态事件字段不直接决定状态。",
             "## 三、实现与验证范围", "审计器调用原数据适配器及研究加载入口；只扰动动态事件时间、帧号和下游结果字段，比较全部加载数组、控球来源及最多64个预定起点的实际研究特征哈希。",
             f"输入与抽检特征不变：{totals['dependency_passed_matches']}/10场；共{totals['feature_anchors']}个球员锚点。不是全量预测或供应商生成算法的因果证明。",
             "## 四、实际结果", "以下全部为数据描述，不是模型留出增益。", "",
             "|比赛|有球对抗|接触起点匹配|仅身体起点匹配|两者不匹配|不可比较|阶段问题|单帧回退|", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in matches:
        lines.append(f"|{r['match_id']}|{r['events']}|{r['engagement_start_matches']}|{r['physical_start_only']}|{r['neither_start_matches']}|{r['unavailable']}|{r['phase_issues']}|{r['phase_missing_end_collapses']}|")
    lines += ["", f"总计{totals['events']}事件：接触起点匹配{totals['engagement_start_matches']}，仅身体起点匹配{totals['physical_start_only']}，两者不匹配{totals['neither_start_matches']}，不可比较{totals['unavailable']}。",
              f"阶段内部不同控球队重叠{totals['phase_interior_conflicts']}帧次；共享换控边界{totals['phase_shared_boundaries']}帧次，分别报告。",
              f"现有1秒索引端点时长不符{totals['incorrect_duration_pairs_1s']}对；转换状态行数窗/时间窗不符{totals['state_row_elapsed_disagreement']}帧；跨半场活动转换{totals['state_active_transition_from_previous_period']}帧；球出界仍使用距离控球回退{totals['state_outside_pitch_distance_fallback']}帧。",
              "以上分母、每半场及0.2/0.4/1/2/3秒各时距明细见CSV；不能把全部时间对当作有效预测样本。",
              "", "![时间语义](figures/event_clock_semantics.png)", "", "### S1分母补充", "|比赛|N|V|S|S/N|V/N|S/V|", "|---|---:|---:|---:|---:|---:|---:|"]
    for r in offball:
        lines.append(f"|{r['match_id']}|{r['total_frames']}|{r['eligible_frames']}|{r['same_frames']}|{r['same_over_all']:.2%}|{r['eligible_over_all']:.2%}|{r['same_over_eligible']:.2%}|")
    lines += ["", "![分母](figures/offball_denominators.png)", "", "### S2有限网格补充",
              f"六个内层验证格最好已见收益最大{max(r['gain_percent'] for r in envelope):.6f}%，中位{pd.Series([r['gain_percent'] for r in envelope]).median():.6f}%。不据此宣称0.5%工程门必然不可达。",
              "原S2 Metrica整场留出结果保留：学习比例相对固定0.62的完整修正模型在1/2/3秒的等折平均为-0.009725%/-0.016392%/-0.021116%；本轮未重新估计。",
              "网格有限且曲线较平，不等于比例已证明等效或球门侧项独立有效。旧单因子数字不拼接为当前消融结论。",
              "## 五、本次没有做什么", *["- "+s for s in limits], "",
              "## 六、下一步", "先确定统一事件语义契约及阶段/时间异常的同样本影响范围，再另行冻结S4；审计完成不自动授权拟合。90主评价与30重复判断等待真实导师及合格存储网关。",
              "", "## 来源", "- [SkillCorner官方开源仓库](https://github.com/SkillCorner/opendata)",
              "- [Dynamic Events字段规格，第27–28页](https://26560301.fs1.hubspotusercontent-eu1.net/hubfs/26560301/Guides/Dynamic%20Events/20250216%20-%20Dynamic%20Events%20CSV%20Specifications.pdf)",
              "- [Phases of Play字段规格，第6页](https://26560301.fs1.hubspotusercontent-eu1.net/hubfs/26560301/Guides/Phases%20of%20Play/20250216%20-%20Phases%20of%20Play%20CSV%20Specifications.pdf)",
              "供应商说明用于解释不同字段；不假设官网当前文档自动适配所有原始文件版本。"]
    (out/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    manifest["result_hashes"] = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in sorted(out.rglob("*")) if p.is_file() and p.name not in ("manifest.json", "public_summary.json")}
    public["data_revision"] = hashlib.sha256(json.dumps(manifest["result_hashes"], sort_keys=True).encode()).hexdigest()
    save(out/"public_summary.json", public)
    manifest.update(status="completed", completed_at=datetime.now(timezone.utc).isoformat(), data_revision=public["data_revision"],
                    public_summary_sha256=hashlib.sha256((out/"public_summary.json").read_bytes()).hexdigest())
    save(out/"manifest.json", manifest)
