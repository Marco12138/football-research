"""Render nonselective residual diagnostics and preserve all held-out comparisons."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from summarize_temporal_response import save

MODE_LABELS = {"in_sample": "Training residuals", "leave_half_out": "Half-held-out residuals", "leave_match_out": "Match-held-out residuals"}


def grouped(frame: pd.DataFrame, keys: list[str]) -> list[dict]:
    """Average fold-level metrics, never use squared mean RMSE as mean MSE."""
    rows = []
    for values, group in frame.groupby(keys, sort=True):
        values = values if isinstance(values, tuple) else (values,)
        valid = group.dropna(subset=["candidate_rmse"])
        row = dict(zip(keys, values)) | {"source": "Metrica", "split": "held_out", "folds": len(valid),
              "status": "ok" if len(valid) == 3 and group.status.eq("ok").all() else "insufficient",
              "sample_count": int(group.sample_count.sum()), "positive_folds": int((valid.gain_pct > 0).sum())}
        if len(valid):
            row.update({key: float(valid[key].mean()) for key in ("baseline_rmse", "candidate_rmse", "gain_pct", "paired_mse_gain")})
            row.update(baseline_mse=float(np.mean(valid.baseline_rmse**2)), candidate_mse=float(np.mean(valid.candidate_rmse**2)))
        rows.append(row)
    return rows


def finish(out: Path, manifest: dict) -> None:
    """Publish shared-response, residual-distribution and correction-angle evidence together."""
    df, legacy, alignment = [pd.read_csv(out/name) for name in ("evaluation.csv", "legacy_e.csv", "correction_alignment.csv")]
    summaries = grouped(df, ["residual_mode", "model", "comparison", "state", "horizon_seconds"])
    legacy_summaries = grouped(legacy, ["residual_mode", "comparison", "state", "horizon_seconds"])
    pd.DataFrame(summaries).to_csv(out/"summary.csv", index=False, encoding="utf-8-sig")
    core = pd.DataFrame(summaries).query("state == 'all' and comparison == 'vs_K_gs_b'")
    colors = {"in_sample": "#64748b", "leave_half_out": "#087f74", "leave_match_out": "#b74343"}
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4), layout="constrained", sharey=True)
    for ax, model in zip(axes, ("linear", "quadratic", "per_horizon")):
        for mode, label in MODE_LABELS.items():
            data = core[(core.model == model) & (core.residual_mode == mode)].sort_values("horizon_seconds")
            ax.plot(data.horizon_seconds, data.gain_pct, marker="o", color=colors[mode], label=label)
        ax.axhline(0, color="#777777", linewidth=.8)
        ax.set(title=model, xticks=[1, 2, 3], xlabel="Horizon (s)")
        ax.grid(alpha=.18)
    axes[0].set_ylabel("RMSE gain vs strong K_gs,b (%)")
    fig.suptitle("Metrica | three held-out games | equal-fold means")
    axes[-1].legend(fontsize=8)
    fig.savefig(out/"figures/residual_comparison.png", dpi=170); plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 4.7), layout="constrained")
    aligned = alignment.query("state == 'all' and first_horizon == 1 and second_horizon == 3")
    for index, (mode, label) in enumerate(MODE_LABELS.items()):
        data = aligned[aligned.residual_mode == mode].sort_values("test_match")
        ax.bar(np.arange(len(data))+(index-1)*.24, data.median_angle_degrees, width=.24, color=colors[mode], label=label)
    ax.set(xticks=[0, 1, 2], xticklabels=["Game 1", "Game 2", "Game 3"], ylabel="Median correction angle (degrees)",
           title="Independent 1s vs 3s corrections | both norms >= 0.01m")
    ax.legend(); ax.grid(axis="y", alpha=.18)
    fig.savefig(out/"figures/correction_alignment.png", dpi=170); plt.close(fig)
    limitations = ["仅Metrica三场探索性整场留出；未使用SkillCorner或九场保留比赛。",
        "半场内交叉拟合不增加独立比赛数；整场内交叉拟合只剩一场训练，训练量差异是敏感性的一部分。",
        "修正模型的训练内残差不等于测试泄漏，本次检验的是残差分布与内层分组敏感性。",
        "旧E保留1秒有效样本及逐行权重；共享响应使用1/2/3秒共同样本及等比赛权重，两表不能混成同一口径。",
        "三个时距的修正向量一致性不证明恒定物理作用，也不拟合事后指数p。",
        "无球复核只代表1,886个去重审查片段池，不代表原23,949个起点或真实战术指令。",
        "没有同步视频；供应商平滑参数未知。首次复核隐藏算法答案，但编号不等同身份认证。",
        "没有真实人工评价前，支持率、区间、两人一致率和工程推进门保持待复核。"]
    exports = ["evaluation.csv", "summary.csv", "legacy_e.csv", "inner_baseline.csv", "fit_cells.csv", "correction_alignment.csv",
               "sample_audit.csv", "review_template.csv", "sampling_freeze.json", "execution_freeze.json", "manifest.json", "report.md"]
    public = {"run_id": manifest["run_id"], "source": "Metrica", "nature": "exploratory", "baseline": "K_gs,b",
              "protocol_commit": manifest["protocol_commit"], "sampling_commit": manifest["sampling_commit"],
              "sample_count": 95428, "independent_matches": 3, "pool_size": manifest["pool_size"], "case_count": manifest["case_count"],
              "sampling_shortage": manifest["sampling_shortage"], "summary": summaries, "legacy_summary": legacy_summaries,
              "folds": json.loads(df.query("state == 'all'").to_json(orient="records")),
              "alignment": json.loads(alignment.query("state == 'all'").to_json(orient="records")),
              "scientific_gate_passed": False, "default_model_changed": False, "limitations": limitations,
              "figures": ["residual_comparison.png", "correction_alignment.png"], "downloads": exports}
    lines = ["# 残差交叉拟合与无球复核", "", "## 〇、本次任务", "诊断修正增量对残差训练方式的敏感性，并交付冻结的盲评清单。", "",
             "## 一、模型与公式", r"\[\widehat{x}(h)=K_{gs,b}(h)+g(h)\sum_k\theta_kF_k(t_0),\quad g(h)\in\{h,h^2/2\}.\]",
             r"\[r_i^{\mathrm{OOF}}=y_i-K_{-b(i)}(z_i).\]", "外层基线始终用两场训练；内层仅改变用于拟合修正的残差来源。每时距参照使用相同五项特征分别拟合。",
             r"\[\cos\phi_i={c_1(i)^Tc_3(i)\over\|c_1(i)\|\|c_3(i)\|},\quad \|c_h\|\ge0.01\mathrm m.\]",
             "用实际位移而不是不同尺度的系数比较方向；排除比例与失败格全量保存。", "",
             "## 二、数据与冻结", f"协议提交 `{manifest['protocol_commit']}`；抽样提交 `{manifest['sampling_commit']}`，均早于新拟合。",
             "Metrica原生25Hz，三场整场留一；95,428共同起点。源文件、旧模型、代码及输出哈希见manifest。",
             "同帧球员按10秒配对时间块整体重采样2000次，半场分开；区间不是职业足球总体区间。",
             "原基线、旧共享线性/二次与旧E均逐元素复现检查；旧E另外恢复其原1秒有效样本。", "",
             "## 三、实现", "新增独立诊断模块与脚本，复用既有K_gs,b、因果特征及反馈存储。已有预测端点、模型默认与旧产物不变。", "",
             "## 四、留出结果", "以下全部是Metrica三场整场留出、等折均值，不是训练拟合成绩。所有逐场/状态区间见evaluation.csv。",
             "|残差方式|修正|时距s|基线RMSE m|候选RMSE m|相对K改善%|正折|", "|---|---|---:|---:|---:|---:|---:|"]
    for r in core.itertuples():
        lines.append(f"|{r.residual_mode}|{r.model}|{r.horizon_seconds:.0f}|{r.baseline_rmse:.6f}|{r.candidate_rmse:.6f}|{r.gain_pct:.4f}|{r.positive_folds}/3|")
    lines += ["", "### 预定主描述：半场交叉拟合二次对训练内二次，3秒", "|留出比赛|参照m|候选m|改善%|配对ΔRMSE区间m|", "|---|---:|---:|---:|---|"]
    primary = df.query("state == 'all' and residual_mode == 'leave_half_out' and model == 'quadratic' and comparison == 'vs_in_sample' and horizon_seconds == 3")
    for r in primary.itertuples():
        lines.append(f"|{r.test_match}|{r.baseline_rmse:.6f}|{r.candidate_rmse:.6f}|{r.gain_pct:.4f}|[{r.rmse_difference_ci_low:.6f}, {r.rmse_difference_ci_high:.6f}]|")
    lines += ["", "### 旧E单独口径", "|残差方式|相对K改善%|正折|", "|---|---:|---:|"]
    for r in legacy_summaries:
        if r["state"] == "all":
            lines.append(f"|{r['residual_mode']}|{r['gain_pct']:.4f}|{r['positive_folds']}/3|")
    lines += ["", "![残差对照](figures/residual_comparison.png)", "", "![修正方向](figures/correction_alignment.png)", "",
              "### 人工复核", f"从23,949个合格起点形成{manifest['pool_size']}个六秒去重审查池条目，冻结60例（单40、多20），无层间补样。",
              "两名复核者独立选择对手并核对控球标签，保存后才能揭示算法选择。初评不覆盖，不合并旧24例。当前没有真实人工意见，结论待复核。",
              r"\[\widehat p=\sum_s{N_s\over N}\overline Y_s,\quad Y=1[\text{clear, same opponent, possession supported}].\]",
              "完整双人复核后按分层有限总体超几何区间加总，Bonferroni控制同时覆盖；不使用60例合并Wilson区间。",
              "工程推进要求两位下界均≥70%；未达并不自动证明代理无效，不能改写科学门槛。", "",
              "## 五、本次没有做什么", *["- "+text for text in limitations],
              "- 未开发λ/β网格、恒定推进M2、改核、调默认模型；未冻结P2或完成P5严格置换。", "",
              "## 六、下一步", "先完成真实独立人工复核，再决定是否修订对位代理。交叉拟合与方向诊断只作探索性记录，不择优追认确认性结论。",
              "时距曲率g²/Σg²仅是简化设计杠杆，并不能推出3秒两种响应必然打平。"]
    (out/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    manifest["result_hashes"] = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*")) if p.is_file() and p.name not in ("manifest.json", "public_summary.json")}
    public["data_revision"] = hashlib.sha256(json.dumps(manifest["result_hashes"], sort_keys=True).encode()).hexdigest()
    save(out/"public_summary.json", public)
    manifest.update(status="completed", completed_at=datetime.now(timezone.utc).isoformat(), data_revision=public["data_revision"],
                    public_summary_sha256=hashlib.sha256((out/"public_summary.json").read_bytes()).hexdigest())
    save(out/"manifest.json", manifest)
