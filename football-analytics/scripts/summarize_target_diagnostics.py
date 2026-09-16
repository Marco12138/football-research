"""Render immutable diagnostic results without model selection or gate upgrades."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def records(frame: pd.DataFrame) -> list[dict]:
    """Encode unavailable table cells as JSON null, never NaN."""
    return json.loads(frame.to_json(orient="records", force_ascii=False))


def finish(out: Path, manifest: dict) -> None:
    """Build three diagnostic figures, bounded public tables and an honest report."""
    from run_target_dynamics import save_json, sha
    training = pd.read_csv(out/"training_comparison.csv")
    env = pd.read_csv(out/"environment_comparison.csv")
    synth = pd.read_csv(out/"synthetic_recovery.csv")
    profiles = pd.read_csv(out/"profile_loss.csv")
    scenarios = pd.read_csv(out/"scenario_summary.csv")
    aggregate = training.query("state == 'all'").groupby(["model", "branch", "horizon_seconds"], sort=True).agg(
        baseline_rmse=("baseline_rmse", "mean"), candidate_rmse=("candidate_rmse", "mean"),
        gain_pct=("gain_pct", "mean"), folds=("test_match", "nunique")).reset_index()
    environment = env.query("environment_bin == -1").groupby(["mode", "baseline", "horizon_seconds"], sort=True).agg(
        baseline_rmse=("baseline_rmse", "mean"), candidate_rmse=("candidate_rmse", "mean"),
        gain_pct=("gain_pct", "mean"), sample_count=("sample_count", "sum"), folds=("test_match", "nunique")).reset_index()
    recovery = synth.groupby(["kappa_true", "weights_true", "noise_sigma_m"], sort=True).agg(
        runs=("status", "size"), completed=("weight_l1_error", "count"), weight_l1_mean=("weight_l1_error", "mean"),
        vertex_rate=("vertex_solution", "mean"), clean_rmse_m=("clean_endpoint_rmse_m", "mean")).reset_index()
    profile_range = profiles.groupby(["test_match", "cell", "horizon_seconds"], sort=True).agg(
        min_rmse=("heldout_rmse_m", "min"), max_rmse=("heldout_rmse_m", "max"), grid_points=("status", "size")).reset_index()
    profile_range["range_m"] = profile_range.max_rmse-profile_range.min_rmse
    profile_range.to_csv(out/"profile_ranges.csv", index=False, encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(8.4, 4.6), layout="constrained")
    for branch, color in [("shared_raw", "#555555"), ("shared_normalized", "#007c78"), ("independent_raw", "#b33b55")]:
        d = aggregate.query("model == 'multi_anchor' and branch == @branch")
        ax.plot(d.horizon_seconds, d.candidate_rmse, "o-", label=branch, color=color)
    d = aggregate.query("model == 'multi_anchor' and branch == 'shared_raw'")
    ax.plot(d.horizon_seconds, d.baseline_rmse, "s--", color="#111111", label="Strong kinematics + intercept")
    ax.set(xlabel="Forecast horizon (s)", ylabel="Held-out 2D RMSE (m)", xticks=[1, 2, 3], title="Metrica: equal-match mean / exploratory")
    ax.legend(fontsize=9)
    fig.savefig(out/"figures/training_comparison.png", dpi=180)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8.4, 4.6), layout="constrained")
    d = environment.query("mode == 'offline_future_environment' and baseline == 'matched_frozen_excluding_self'")
    ax.plot(d.horizon_seconds, d.baseline_rmse, "o-", color="#555555", label="Matched frozen environment")
    ax.plot(d.horizon_seconds, d.candidate_rmse, "s-", color="#007c78", label="Future-assisted (not a forecast)")
    ax.set(xlabel="Horizon (s)", ylabel="Held-out 2D RMSE (m)", xticks=[1, 2, 3], title="External environment update: same parameters and rows")
    ax.legend(fontsize=9)
    fig.savefig(out/"figures/environment_comparison.png", dpi=180)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8.4, 4.6), layout="constrained")
    for mid, d in profile_range.query("horizon_seconds == 3").groupby("test_match"):
        ax.plot(np.arange(len(d))+1, np.sort(d.range_m), "o-", label=mid)
    ax.set(xlabel="Training group/state cells (sorted within match)", ylabel="Held-out RMSE profile range (m)", title="3s simplex profile: descriptive, not an identifiability test")
    ax.legend(fontsize=9)
    fig.savefig(out/"figures/profile_ranges.png", dpi=180)
    plt.close(fig)
    limits = ["Metrica三场已反复使用；本轮为探索性整场留出，不是确认性证据。",
              "强基线含历史加速度和状态条件化截距；目标模型仅用位置、速度、锚点。",
              "剖面留出误差仅展示，不用于选权重；低敏感或顶点解不是心理注意力证据。",
              "未来环境辅助读取未来外部位置，仅为离线参照，不是预测能力或数学上界。",
              "合成噪声为预先指定压力测试，非供应商误差标定；Metrica预处理未知。",
              "时间块区间为比赛内部描述，三场外折训练集重叠；场景不进行显著性筛选。",
              "原投入门槛和P5未解除，不自动启用新模型；未使用SkillCorner或九场保留数据。"]
    public = {"run_id": out.name, "status": "completed", "nature": "exploratory", "source": "Metrica",
              "protocol_commit": manifest["protocol_commit"], "default_model_changed": False, "scientific_gate_passed": False,
              "training": records(aggregate), "environment": records(environment), "recovery": records(recovery),
              "profile_summary": {"cells": int(profiles[["test_match", "cell"]].drop_duplicates().shape[0]),
                  "fit_failures": int((profiles.status != "ok").sum()), "median_3s_range_m": float(profile_range.query("horizon_seconds == 3").range_m.median())},
              "scenario_summary": {"rows": len(scenarios), "insufficient_rows": int((scenarios.status != "ok").sum()),
                                   "positive_rows": int((scenarios.gain_pct > 0).sum()), "interpretation": "descriptive_no_significance_selection"},
              "limitations": limits, "downloads": [p.name for p in sorted(out.glob("*.csv"))]+["report.md", "manifest.json"],
              "figures": ["training_comparison.png", "environment_comparison.png", "profile_ranges.png"]}
    lines = ["# 目标动力学诊断：探索性结果", "", "## 〇、任务", "识别训练取舍、弱参数信息与环境冻结对当前负面结果的影响，不替换旧结论。", "",
             "## 一、数学与可识别性", "L_norm = mean_h(MSE_h / s_h²)，s_h²仅来自外折训练比赛的内部整场留出。",
             "权重位移敏感性为 [1-c(h)](p_j-p_ref)，不能仅由κ²判断可识别性；剖面固定合法单纯形权重后重新拟合γ、κ。",
             "未来环境每0.04秒零阶保持，解析推进位置与速度；同一参数，起点身份固定，绝不使用未来被预测者位置重置状态。", "",
             "## 二、数据", "仅Metrica三场原生25Hz，旧运行共同起点哈希核对通过；原始目标不平滑、不裁剪。",
             "合成恢复属于训练几何上的人工噪声压力测试，不是留出真实比赛精度。", "",
             "## 三、架构", "新增独立诊断模块、运行器、只读API与研究页折叠区，不改变目标动力学原实现或数据库。", "",
             "## 四、协议与实际结果", f"协议提交：{manifest['protocol_commit']}；运行：{out.name}。以下全部真实结果为Metrica整场留出、等折平均。",
             "|模型|训练分支|时距(s)|强基线RMSE(m)|候选RMSE(m)|相对强基线改善(%)|", "|---|---|---:|---:|---:|---:|"]
    for r in records(aggregate):
        lines.append(f"|{r['model']}|{r['branch']}|{r['horizon_seconds']}|{r['baseline_rmse']:.4f}|{r['candidate_rmse']:.4f}|{r['gain_pct']:.3f}|")
    lines += ["", "### 离线未来环境辅助（不是预测上界）", "|参照|时距(s)|参照RMSE(m)|未来辅助RMSE(m)|相对参照改善(%)|", "|---|---:|---:|---:|---:|"]
    for r in records(environment.query("mode == 'offline_future_environment'")):
        lines.append(f"|{r['baseline']}|{r['horizon_seconds']}|{r['baseline_rmse']:.4f}|{r['candidate_rmse']:.4f}|{r['gain_pct']:.3f}|")
    lines += ["", "### 恢复、场景与不足", f"合成恢复{len(synth)}次，其中成功{int((synth.status == 'ok').sum())}次。",
              f"场景表{len(scenarios)}行，不足/不可用{int((scenarios.status != 'ok').sum())}行，全部保留。",
              "留出剖面范围不是参数置信区间，顶点解比例也不是行为权重验证。逐场结果、配对块区间、内层归一化来源均在CSV。", "",
              "## 五、本次没有做什么", *["- "+x for x in limits],
              "- 没有高容量新基线、衰减核横评或重新定义锚点行为意义。", "- 没有人工代评、球员评分或新的科学通过结论。", "",
              "## 六、下一步", "先检查逐场训练分支变化、合成恢复与实际剖面是否一致；复核未来辅助定义控制，再决定是否值得新实验。旧失败结果不撤销。"]
    for name in public["figures"]:
        lines += ["", f"![{name}](figures/{name})"]
    (out/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    manifest.update({"status": "completed", "completed_at": datetime.now(timezone.utc).isoformat(),
                     "result_hashes": {p.name: sha(p) for p in sorted(out.glob("*.csv"))}})
    public["data_revision"] = sha(out/"training_comparison.csv")[:16]+sha(out/"environment_comparison.csv")[:16]
    save_json(out/"manifest.json", manifest)
    save_json(out/"public_summary.json", public)
