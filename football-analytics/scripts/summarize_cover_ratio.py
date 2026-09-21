"""Publish complete S1/S2 diagnostics without silently promoting a model."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from summarize_residual_diagnostics import grouped
from summarize_temporal_response import save


def finish(out: Path, manifest: dict, checks: list[dict], engagements: list[dict]) -> None:
    """Keep negative folds, immutable experiment evidence and pending human evidence."""
    df = pd.read_csv(out/"evaluation.csv")
    summary = grouped(df, ["residual_mode", "model", "comparison", "state", "horizon_seconds"])
    pd.DataFrame(summary).to_csv(out/"summary.csv", index=False, encoding="utf-8-sig")
    selections = pd.read_csv(out/"selected_parameters.csv").to_dict("records")
    core = df.query("state == 'all' and comparison == 'vs_fixed'")
    primary = core[core.horizon_seconds == 3]
    investment = bool(primary.gain_pct.mean() >= .5 and primary.gain_pct.gt(0).all() and core[core.horizon_seconds == 1].gain_pct.ge(-1).all())
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.3), layout="constrained")
    for mid, g in core.groupby("test_match"):
        axes[0].plot(g.horizon_seconds, g.gain_pct, marker="o", label=mid.replace("sample-game-", "Game "))
    axes[0].axhline(0, color="#777777", linewidth=.8)
    axes[0].set(xlabel="Horizon (s)", ylabel="RMSE gain vs fixed 0.62 (%)", xticks=[1, 2, 3])
    axes[0].legend(fontsize=8); axes[0].grid(alpha=.15)
    axes[1].bar([r["test_match"].replace("sample-game-", "Game ") for r in selections], [r["selected_lambda"] for r in selections], color="#237f7b")
    axes[1].axhline(.62, color="#b34242", linestyle="--", label="Fixed 0.62")
    axes[1].set(ylabel="Training-selected cover fraction", ylim=(0, 1)); axes[1].legend()
    fig.suptitle("Metrica | nested whole-game holdout | exploratory")
    fig.savefig(out/"figures/cover_ratio.png", dpi=170); plt.close(fig)
    limits = ["Metrica三场已反复使用，结果是探索性整场留出，不是确认性发现。",
              "强基线K_gs,b及半场交叉残差固定；只更换保护点比例的训练侧选择。",
              "SkillCorner仅做有球施压标签一致性，不是无球对位或真实战术意图的验证。",
              "90个案例、120次预分配判断尚待导师；旧60例和旧门槛没有被覆盖。",
              "没有同步视频或认证身份；已公开的旧案例重合和GitHub清单限制盲化保证。",
              "有限总体区间只适用于1886片段及预分配评价者规则；30个重复判断只用于一致性。",
              "未执行方向混合、时间形状跨源拟合、M2、P2/P3/P5或九场确认；默认模型与科学门槛不变。"]
    exports = ["evaluation.csv", "summary.csv", "inner_selection.csv", "selected_parameters.csv", "fit_cells.csv", "crossfit_audit.csv",
               "sample_audit.csv", "offball_checks_summary.csv", "engagement_summary.csv", "precision_budget.json",
               "review_template.csv", "sampling_freeze.json", "execution_freeze.json", "manifest.json", "report.md"]
    public = {"run_id": manifest["run_id"], "kind": "cover_ratio", "review_design": manifest["review_design"],
              "baseline": "K_gs,b", "source": "Metrica", "nature": "exploratory", "summary": summary,
              "folds": json.loads(df.query("state == 'all'").to_json(orient="records")),
              "alignment": [], "legacy_summary": [], "protocol_commit": manifest["protocol_commit"],
              "sampling_commit": manifest["sampling_commit"], "selected_parameters": selections,
              "offball_checks": [r for r in checks if "state" not in r], "engagement_checks": engagements,
              "pool_size": 1886, "case_count": 90, "old_case_overlap": manifest["old_case_overlap"],
              "investment_criterion_met": investment, "s5_authorized": False,
              "scientific_gate_passed": False, "default_model_changed": False,
              "figures": ["cover_ratio.png"], "downloads": exports, "limitations": limits}
    lines = ["# S1复核设计与S2保护点比例", "", "## 〇、本次任务", "只学习保护点比例，检验它相对固定0.62是否有额外留出价值；人工复核仍待填写。", "",
             "## 一、数学模型", r"\[p_c=g+\lambda(d-g),\quad F_c={p_c-x\over\|p_c-x\|}{1\over1+\|p_c-x\|/18}.\]",
             r"\[\hat x_h=K_{gs,b}(h)+\sum_{k=1}^5\theta_{h,k}^{gs}F_k(t_0;\lambda).\]",
             "lambda候选0.30/0.45/0.62/0.75/0.90。只变goal_side，其他四项逐元素保留；0.62特征及固定臂与旧预测复现容差1e-12/1e-9。",
             "## 二、数据与冻结", f"Metrica三场，95428共同起点，25Hz米制，整场留出；协议提交{manifest['protocol_commit']}，抽样提交{manifest['sampling_commit']}。",
             "外层训练两场，内层按整场选择lambda；任一训练集合都按半场交叉生成残差。内层训练只有一场时为两个半场，不能借用验证场。",
             "强基线和修正缩放/回退均重新拟合。3秒验证MSE等比赛权重选择，稳定同分优先0.62。供应商平滑未知。",
             "## 三、实现", "新增cover_ratio与review_srs分析模块；复用原数据读取、强基线、状态回退和人工初评存储，原模型函数未修改。",
             "## 四、判据与结果", "以下是Metrica整场留出，不是训练成绩；主比较为学习比例对固定0.62。10秒块2000次重采样区间只描述比赛内差异。",
             "事前工程建议：3秒平均改善≥0.5%、三折均正且1秒无折退化超过1%；满足也仍需S1人工门与单独S5协议，不是科学通过。",
             f"本次该工程条件：{'满足，但未授权S5' if investment else '未满足'}。", "",
             "|留出比赛|时距秒|参照RMSE米|候选RMSE米|相对固定0.62改善%|配对RMSE差区间米|", "|---|---:|---:|---:|---:|---|"]
    for r in core.itertuples():
        lines.append(f"|{r.test_match}|{r.horizon_seconds:g}|{r.baseline_rmse:.6f}|{r.candidate_rmse:.6f}|{r.gain_pct:.4f}|[{r.rmse_difference_ci_low:.6f},{r.rmse_difference_ci_high:.6f}]|")
    lines += ["", "### 训练侧所选参数", *[f"- {r['test_match']}留出时，训练比赛{r['train_matches']}选择lambda={r['selected_lambda']}。" for r in selections],
              "", "![保护点比例诊断](figures/cover_ratio.png)", "", "### S1零标注检查", "稳定性和互为最近只描述几何规则，不代替人工有效性。"]
    for r in public["offball_checks"]:
        lines.append(f"- Metrica {r['match_id']}：{r['case_count']}片段，块内保持起点对手占全部帧{r['stable_all_frames']:.2%}，互为最近{r['mutual_nearest']:.2%}。")
    lines += ["SkillCorner完整逐场/探测子集/失败原因见engagement_summary.csv，不与Metrica合并。",
              f"新90例与旧60例重合{manifest['old_case_overlap']}例；没有真实人工判断，所有人工统计为pending。",
              "主评价比例用有限总体单侧95%上下界；下界≥70%可推进，上界<70%修定义，其余证据不足。", "",
              "## 五、本次没有做什么", *["- "+s for s in limits], "",
              "## 六、下一步", "先完成真实导师复核及云端存储能力验收；依据完整负面/正面结果决定是否另行冻结S3。不能将训练选择未改善解读为0.62已被证明最优。"]
    (out/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    manifest["result_hashes"] = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob("*"))
                                  if p.is_file() and p.name not in ("manifest.json", "public_summary.json")}
    public["data_revision"] = hashlib.sha256(json.dumps(manifest["result_hashes"], sort_keys=True).encode()).hexdigest()
    save(out/"public_summary.json", public)
    manifest.update(status="completed", completed_at=datetime.now(timezone.utc).isoformat(), data_revision=public["data_revision"],
                    public_summary_sha256=hashlib.sha256((out/"public_summary.json").read_bytes()).hexdigest())
    save(out/"manifest.json", manifest)
