"""Publish compact, evidence-labelled temporal response diagnostics."""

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


def save(path: Path, data: object) -> None:
    """Write strict JSON without replacing older run directories."""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def finish(out: Path, manifest: dict) -> None:
    """Keep every fold and failure, then render two nonselective overview figures."""
    df = pd.read_csv(out/"evaluation.csv")
    summaries = []
    for (name, state, h), rows in df.groupby(["comparison", "state", "horizon_seconds"], sort=True):
        valid = rows.dropna(subset=["candidate_rmse"])
        record = {"comparison": name, "state": state, "horizon_seconds": float(h), "folds": len(valid),
                  "status": "ok" if len(valid) == 3 and rows.status.eq("ok").all() else "insufficient",
                  "sample_count": int(rows.sample_count.sum()), "source": "Metrica", "split": "held_out"}
        if len(valid):
            record.update({key: float(valid[key].mean()) for key in ("baseline_rmse", "candidate_rmse", "gain_pct", "paired_mse_gain")})
            record["positive_folds"] = int((valid.gain_pct > 0).sum())
        summaries.append(record)
    pd.DataFrame(summaries).to_csv(out/"summary.csv", index=False, encoding="utf-8-sig")
    audit = pd.read_csv(out/"offball_summary.csv")
    all_rows = pd.DataFrame(summaries).query("state == 'all'")
    fig, ax = plt.subplots(figsize=(9, 4.8), layout="constrained")
    horizons = np.array([1., 2., 3.])
    for comparison, label, color, offset in (("linear_vs_K_gs_b", "K + linear", "#2875a8", -.24),
        ("quadratic_vs_K_gs_b", "K + quadratic", "#b94c4c", 0.)):
        rows = all_rows[all_rows.comparison == comparison].sort_values("horizon_seconds")
        ax.bar(horizons+offset, rows.candidate_rmse, width=.24, color=color, label=label)
    rows = all_rows[all_rows.comparison == "linear_vs_K_gs_b"].sort_values("horizon_seconds")
    ax.bar(horizons+.24, rows.baseline_rmse, width=.24, color="#666666", label="Strong K_gs,b")
    ax.set(xticks=horizons, xlabel="Horizon (seconds)", ylabel="2D RMSE (m)", title="Metrica: three held-out games, equal-fold means")
    ax.legend(); ax.grid(axis="y", alpha=.2)
    fig.savefig(out/"figures/temporal_rmse.png", dpi=180); plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 4.8), layout="constrained")
    direct = df.query("state == 'all' and comparison == 'quadratic_vs_linear'")
    for mid, rows in direct.groupby("test_match"):
        rows = rows.sort_values("horizon_seconds")
        ax.plot(rows.horizon_seconds, rows.gain_pct, marker="o", label=mid)
    ax.axhline(0, color="#555555", linewidth=.8)
    ax.set(xticks=horizons, xlabel="Horizon (seconds)", ylabel="Quadratic vs linear RMSE gain (%)",
           title="Same held-out origins; no default-model selection")
    ax.legend(); ax.grid(alpha=.2)
    fig.savefig(out/"figures/temporal_paired.png", dpi=180); plt.close(fig)
    limitations = ["仅Metrica三场探索性整场留出；未使用SkillCorner或保留比赛。",
        "两种时间响应均在五个原空间特征上拟合，未检验物理力或真实盯防意图。",
        "修正使用训练内基线残差；本轮没有训练内部交叉拟合残差。",
        "无球资格审计限定于既有1秒起点网格，不是全比赛事件总数或独立片段数。",
        "5米邻近只是对位代理，多候选歧义已记录；没有跨比赛身份匹配。",
        "区块区间只描述比赛内配对误差；三场不足以支持职业足球总体结论。",
        "供应商平滑参数未知，未改变求导、目标、默认模型或旧门槛。"]
    exports = ["evaluation.csv", "summary.csv", "coefficients.csv", "cell_diagnostics.csv", "offball_manifest.csv", "offball_summary.csv", "sample_audit.json", "manifest.json", "report.md"]
    public = {"run_id": manifest["run_id"], "source": "Metrica", "nature": "exploratory", "baseline": "K_gs,b",
              "protocol_commit": manifest["protocol_commit"], "summary": summaries,
              "folds": json.loads(df.to_json(orient="records")), "offball": json.loads(audit.to_json(orient="records")),
              "sample_count": int(audit.common_origins.sum()), "qualified_origins": int(audit.qualified_origins.sum()),
              "default_model_changed": False, "scientific_gate_passed": False,
              "figures": ["temporal_rmse.png", "temporal_paired.png"], "downloads": exports, "limitations": limitations}
    report = ["# 时间响应与无球资格诊断", "", "## 〇、本次任务", "只比较共享系数的h与h²/2时间响应，不开发恒定推进模型。", "",
        "## 一、公式", "", r"\[\widehat{\mathbf x}_q(h)=K_{gs,b}(h)+g_q(h)\sum_k\theta_{k,g,s,q}F_k(t_0),\quad g_L(h)=h,\ g_Q(h)=h^2/2.\]",
        "基线按时距训练，修正系数跨1/2/3秒共享；两臂等比赛、等时距损失，训练RMS缩放后岭惩罚10。",
        "先拟合并固定强基线，再拟合训练内残差。零系数精确退回基线，不将系数解释为物理量。", "",
        "## 二、数据与协议", f"Metrica三场，25Hz；{public['sample_count']:,}共同起点，1秒起点网格。协议提交{manifest['protocol_commit'][:7]}早于拟合。",
        "同源整场留一；原尺度、因果特征和旧比较行哈希不变；基线预测与旧冻结模型逐元素对齐。",
        "10秒配对时间块、2000次重采样，同帧球员整体进出。不裁剪/平滑目标。", "",
        "## 三、实现与输出", "新增独立分析模块、执行入口、只读API和已有研究页中的小型诊断区。所有旧结果保留。", "",
        "## 四、实际留出结果", "全部为Metrica整场留出，等折汇总，不是训练误差。主描述为3秒quadratic对linear；并列强基线对照。",
        "|比较|时距|参照RMSE(m)|候选RMSE(m)|折均改善(%)|正折|", "|---|---:|---:|---:|---:|---:|"]
    for r in all_rows.itertuples():
        report.append(f"|{r.comparison}|{r.horizon_seconds:.0f}|{r.baseline_rmse:.6f}|{r.candidate_rmse:.6f}|{r.gain_pct:.4f}|{r.positive_folds}/3|")
    report += ["", "### 逐场主描述（quadratic对linear，3秒）", "|留出比赛|参照RMSE|候选RMSE|改善%|配对ΔRMSE区块区间(m)|", "|---|---:|---:|---:|---|"]
    for r in direct.query("horizon_seconds == 3").itertuples():
        report.append(f"|{r.test_match}|{r.baseline_rmse:.6f}|{r.candidate_rmse:.6f}|{r.gain_pct:.4f}|[{r.rmse_difference_ci_low:.6f}, {r.rmse_difference_ci_high:.6f}]|")
    report += ["", "### 无球资格审计（未拟合）", "|比赛|共同起点|合格起点|多候选起点|", "|---|---:|---:|---:|"]
    for r in audit.itertuples():
        report.append(f"|{r.match_id}|{r.common_origins}|{r.qualified_origins}|{r.ambiguous_origins}|")
    report += ["清单在新增拟合前保存并哈希；未按未来持续时间筛选，未以此筛掉主评估样本。", "",
               "## 五、本次没有做什么", *["- "+v for v in limitations], "- 未选择新的预测默认、改变旧门槛或代填导师复核。",
               "", "## 六、下一步", "先解释直接对照与强基线增量的差别，再讨论是否值得另行冻结恒定推进候选。不能以多个候选中最好一个决定科学通过。"]
    (out/"report.md").write_text("\n".join(report)+"\n", encoding="utf-8")
    manifest["result_hashes"] = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*")) if p.is_file() and p.name not in ("manifest.json", "public_summary.json")}
    public["data_revision"] = hashlib.sha256(json.dumps(manifest["result_hashes"], sort_keys=True).encode()).hexdigest()
    save(out/"public_summary.json", public)
    manifest.update(status="completed", completed_at=datetime.now(timezone.utc).isoformat(),
                    data_revision=public["data_revision"], public_summary_sha256=hashlib.sha256((out/"public_summary.json").read_bytes()).hexdigest())
    save(out/"manifest.json", manifest)
