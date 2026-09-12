#!/usr/bin/env python3
"""Publish an additive, exploratory comparison ledger without refitting models."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFINITIONS = {
    "A": {"label": "原规格口径", "baseline": "K_g", "candidate": "K_g + I_g"},
    "B": {"label": "换基线诊断", "baseline": "K_gs", "candidate": "K_g + I_g"},
    "C": {"label": "对齐重拟合 · 探索性", "baseline": "K_gs", "candidate": "K_gs + I_gs"},
    "D": {"label": "旧系数迁移诊断 · 未执行", "baseline": "K_gs", "candidate": "K_gs + I_g"},
}


def sha256(path: Path) -> str:
    """Hash exact input bytes for immutable provenance."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_correction(root: Path, repeats: int = 2000, seed: int = 20260912) -> dict:
    """Summarize already-seen held-out rows, keeping sources and comparisons apart."""
    rows, inputs, summaries = [], [], []
    for source, slug, expected in [("Metrica", "metrica", 3), ("SkillCorner", "skillcorner", 10)]:
        path = root / "outputs/frozen_state_stratification" / f"folds_{slug}_h1.csv"
        inputs.append({"path": str(path.relative_to(root)), "sha256": sha256(path)})
        seen = set()
        with path.open(encoding="utf-8", newline="") as stream:
            for raw in csv.DictReader(stream):
                code = raw["comparison"].split("_", 1)[0]
                key = (raw["test_match"], raw["state"], code)
                if raw["source"] != source or code not in ("A", "B", "C") or key in seen:
                    raise ValueError(f"Invalid or duplicated comparison row: {key}")
                seen.add(key)
                row = {"source": source, "test_match": raw["test_match"], "state": raw["state"],
                       "comparison": code, "status": raw["status"], "rows": int(raw["rows"]),
                       "coverage": float(raw["coverage"]), "time_blocks": int(raw["time_blocks"])}
                for field in ("baseline_rmse", "candidate_rmse", "absolute_gain_metres", "gain_pct"):
                    row[field] = float(raw[field]) if raw.get(field) else None
                if row["status"] == "ok":
                    base, candidate = row["baseline_rmse"], row["candidate_rmse"]
                    if not all(np.isfinite(row[f]) for f in ("baseline_rmse", "candidate_rmse", "absolute_gain_metres", "gain_pct")) or base <= 0:
                        raise ValueError(f"Invalid RMSE: {key}")
                    if abs((base - candidate) - row["absolute_gain_metres"]) > 2e-6:
                        raise ValueError(f"Absolute gain mismatch: {key}")
                    if abs(100 * (base - candidate) / base - row["gain_pct"]) > .001:
                        raise ValueError(f"Percentage mismatch: {key}")
                # Exclude legacy detection columns: missing masks were once counted as true.
                rows.append(row)
        source_rows = [row for row in rows if row["source"] == source]
        for state in sorted({row["state"] for row in source_rows}):
            group = [row for row in source_rows if row["state"] == state]
            counts = [{row["test_match"]: row["rows"] for row in group if row["comparison"] == code} for code in "ABC"]
            if not counts[0] == counts[1] == counts[2] or len(counts[0]) != expected:
                raise ValueError(f"Fold/count mismatch: {source}/{state}")
            for code in "ABC":
                valid = [row for row in group if row["comparison"] == code and row["status"] == "ok"]
                summary = {"source": source, "state": state, "comparison": code,
                           "folds": len(valid), "expected_folds": expected, "status": "ok" if len(valid) == expected else "insufficient"}
                if valid:
                    gains = np.array([row["absolute_gain_metres"] for row in valid])
                    indices = np.random.default_rng(seed).integers(0, len(valid), (repeats, len(valid)))
                    ci = np.quantile(gains[indices].mean(axis=1), [.025, .975]).tolist()
                    summary.update({"baseline_rmse": float(np.mean([r["baseline_rmse"] for r in valid])),
                                    "candidate_rmse": float(np.mean([r["candidate_rmse"] for r in valid])),
                                    "absolute_gain_metres": float(gains.mean()),
                                    "mean_fold_gain_pct": float(np.mean([r["gain_pct"] for r in valid])),
                                    "positive_folds": int((gains > 0).sum()), "match_bootstrap_gain_ci": ci})
                summaries.append(summary)
    historical = root / "outputs/strong_kinematic_null/public_summary.json"
    inputs.append({"path": str(historical.relative_to(root)), "sha256": sha256(historical)})
    return {"correction_id": "2026-09-12-comparison-labels-v1", "status": "exploratory_correction",
            "model_default_changed": False, "p3_completed": False, "definitions": DEFINITIONS,
            "horizon_seconds": 1.0, "evaluation_split": "existing whole-match held-out rows",
            "rows": rows, "summaries": summaries, "inputs": inputs,
            "bootstrap": {"unit": "match", "repeats": repeats, "seed": seed, "refit": False,
                          "statistic": "mean absolute RMSE gain", "interval": "percentile 95%"},
            "notice": "历史主结果属于 A 原规格口径；B/C 为已看过数据上的探索性诊断。C 不是已完成的 P3 发布，默认预测模型未切换。",
            "limitations": ["A/B/C 不互换，任何增益差值都不是成分分解。",
                            "比赛层区间仅重采样既有折，不重新拟合；LOMO 训练集重叠，Metrica 仅三场，不是总体确定性证据。",
                            "折内区间本次未重算；逐场表保留绝对误差，不为 B/C 借用 A 的区间。",
                            "旧文件探测列存在缺标记按全真处理的问题，本更正不发布这些列；Metrica 探测状态未知。",
                            "CSV 只支持行数一致性核验，不包含逐锚点行身份；未声称完成 P2 的行哈希审计。",
                            "D 未执行；B 为负不证明重复计数或交互项有害。",
                            "严格原始环境置换未完成，九场未接入，本次不解除研究证据门槛。"]}


def main() -> None:
    """Write a new correction artifact, refusing to overwrite any previous version."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/publication_corrections/comparison_labels_v1.json")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    payload = build_correction(ROOT)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
    print(args.output)


if __name__ == "__main__":
    main()
