"""Run the additive clean-baseline closeout and Metrica target feasibility study."""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"analytics"), str(ROOT/"scripts")]
import evaluate_strong_kinematic_null as legacy
from football_analytics import strong_kinematic_null as skn
from football_analytics.causal_validation import paired_block_bootstrap_rmse, time_block_ids
from football_analytics.defensive_forces_phase2 import DEFENSIVE_STATES, SCALE_CANDIDATES
from football_analytics.kinematic_closeout import fit_closeout, fit_intercept_null, predict_intercept_null
from football_analytics.research_diagnostics import content_hash, row_hash, metadata_goal_sides
from football_analytics.target_dynamics import TargetDynamicsConfig, MODEL_ANCHORS, scene_anchors, fit_target_model, predict_target_model

PROTOCOL = ROOT/"docs/preregistration/2026-09-15-target-dynamics-feasibility-v1.md"
DEFINITIONS = {"A": ["K_g", "K_g+I_g"], "B": ["K_gs", "K_g+I_g"],
               "C": ["K_gs", "K_gs+I_gs"], "D": ["K_gs", "K_gs+I_g"],
               "E": ["K_gs,b", "K_gs,b+I_gs,b"]}


def sha(path: Path) -> str:
    """Hash exact bytes in bounded memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save_json(path: Path, payload: object) -> None:
    """Write strict JSON within a new run, refusing silent nonfinite numbers."""
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def save_csv(path: Path, rows: list[dict]) -> None:
    """Export reproducible spreadsheet-compatible metric rows."""
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")


def goal_signs(loaded: legacy.LoadedMatch, samples: skn.StrongKinematicSamples) -> np.ndarray:
    """Get each sample's defended goal from metadata or frozen causal calibration."""
    game, p = loaded.game, samples.phase2
    declared = metadata_goal_sides(ROOT/"data/downloads/metrica"/loaded.match_id/"Sample_Game_3_metadata.xml", game.period)
    if any(loaded.context.goal_sides.get(k) != v for k, v in declared.items()):
        raise ValueError("Metadata conflicts with archived goal direction; do not silently change protocol")
    goals = declared or loaded.context.goal_sides
    return np.array([1. if goals[(game.teams[j], int(game.period[f]))] == 105 else -1.
                     for f, j in zip(p.frame_indices, p.player_indices)])


def native_endpoints(loaded: legacy.LoadedMatch, samples: skn.StrongKinematicSamples,
                     horizons: tuple[float, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Require actual timestamp differences and all common native endpoint labels."""
    game, p = loaded.game, samples.phase2
    valid = np.ones(samples.size, dtype=bool)
    truth = []
    for h in horizons:
        end = p.frame_indices+round(h*game.fps)
        inside = end < len(game.frame)
        safe = np.minimum(end, len(game.frame)-1)
        valid &= inside & (game.period[safe] == game.period[p.frame_indices])
        valid &= np.isclose(game.timestamp[safe]-game.timestamp[p.frame_indices], h, atol=1e-6, rtol=0)
        values = game.xy[safe, p.player_indices]
        valid &= np.all(np.isfinite(values), axis=1)
        truth.append(values)
    return valid, np.stack(truth, axis=1)


def compare_row(loaded: legacy.LoadedMatch, samples: skn.StrongKinematicSamples,
                baseline: np.ndarray, candidate: np.ndarray, state: str = "all") -> dict:
    """Compare identical rows, keeping failure strata and complete time blocks."""
    p = samples.phase2
    mask = np.ones(samples.size, bool) if state == "all" else p.states == state
    b, c = baseline[mask]-p.true_positions[mask], candidate[mask]-p.true_positions[mask]
    output = {"source": loaded.source, "test_match": loaded.match_id, "split": "held_out",
              "horizon_seconds": p.prediction_duration, "state": state, "sample_count": int(mask.sum()),
              "row_hash": row_hash(p.frame_indices[mask], p.player_indices[mask]),
              "status": "ok" if mask.sum() >= 200 else "insufficient"}
    if not mask.any() or not np.all(np.isfinite(b)) or not np.all(np.isfinite(c)):
        return output | {"status": "unavailable", "failed_rows": int(np.sum(~np.all(np.isfinite(c), axis=1)))}
    blocks = time_block_ids(loaded.game.timestamp, p.frame_indices[mask], 10., loaded.game.period)
    stats = paired_block_bootstrap_rmse(np.linalg.norm(b, axis=1), np.linalg.norm(c, axis=1), blocks, seed=20260915)
    return output | stats | {"gain_pct": 100*stats["relative_improvement"],
        "absolute_gain_metres": stats["rmse_difference"], "paired_mse_gain": float(np.mean(np.sum(b*b-c*c, axis=1)))}


def choose_examples(loaded: legacy.LoadedMatch, samples: skn.StrongKinematicSamples) -> list[dict]:
    """Select one scene per state before model fitting; no outcome-dependent ranking."""
    game, p = loaded.game, samples.phase2
    chosen = []
    for state in DEFENSIVE_STATES:
        pool = np.flatnonzero(p.states == state)
        pool = sorted(pool, key=lambda i: content_hash([20260915, loaded.match_id, int(p.frame_indices[i]), str(p.player_ids[i])]))
        candidate = None
        for i in pool:
            frame, player = int(p.frame_indices[i]), int(p.player_indices[i])
            end = frame+round(3*game.fps)
            if not np.all(np.isfinite(game.xy[frame:end+1, player])) or np.any(np.diff(game.timestamp[frame:end+1]) > 1.5/game.fps):
                continue
            t, period = float(game.timestamp[frame]), int(game.period[frame])
            if any(r["period"] == period and abs(r["timestamp"]-t) < 6 for r in chosen):
                continue
            candidate = {"case_id": content_hash([20260915, loaded.match_id, frame, player])[:20], "source": loaded.source,
                         "match_id": loaded.match_id, "player_id": str(game.player_ids[player]), "player_index": player,
                         "period": period, "timestamp": t, "state": state, "row": int(i), "frame": frame, "status": "pending_review"}
            break
        if candidate is not None:
            chosen.append(candidate)
    return chosen


def run_targets(matches: dict, original: dict, destination: Path) -> tuple[list[dict], list[dict]]:
    """Evaluate the predefined target ladder on three Metrica whole-match holdouts."""
    config = TargetDynamicsConfig()
    data, cases, audits = {}, [], []
    for match_id, loaded in matches.items():
        base = original[match_id]
        valid, truth = native_endpoints(loaded, base, config.horizons)
        sample = skn.subset_strong_samples(base, valid)
        p, game = sample.phase2, loaded.game
        anchors = []
        for f, j, group in zip(p.frame_indices, p.player_indices, p.groups):
            team = game.team_mask(game.teams[j])
            goal = loaded.context.goal_sides[(game.teams[j], int(game.period[f]))]
            anchors.append(scene_anchors(game.xy[f, j], loaded.velocity[f, j], group, game.xy[f, team], game.xy[f, ~team], game.ball[f], goal, SCALE_CANDIDATES[2]))
        data[match_id] = {"sample": sample, "anchors": np.array(anchors), "truth": truth[valid], "signs": goal_signs(loaded, sample)}
        cases.extend(choose_examples(loaded, sample))
        audits.append({"match_id": match_id, "source": "Metrica", "candidate_rows": base.size, "common_rows": sample.size,
                       "excluded_for_common_endpoints": base.size-sample.size, "native_fps": game.fps,
                       "row_hash": row_hash(p.frame_indices, p.player_indices)})
    save_json(destination/"case_manifest.json", cases)
    save_csv(destination/"case_manifest.csv", cases)
    save_json(destination/"target_sample_audit.json", audits)
    all_rows, all_parameters = [], []
    for test_id, loaded in matches.items():
        train_ids = sorted(set(matches)-{test_id})
        print(f"TARGET Metrica holdout={test_id}", flush=True)
        train = skn.concatenate_strong_samples([data[k]["sample"] for k in train_ids])
        test = data[test_id]["sample"]
        train_anchors = np.concatenate([data[k]["anchors"] for k in train_ids])
        train_truth = np.concatenate([data[k]["truth"] for k in train_ids])
        train_signs = np.concatenate([data[k]["signs"] for k in train_ids])
        train_matches = np.concatenate([np.full(data[k]["sample"].size, k, dtype=object) for k in train_ids])
        p = test.phase2
        predictions = {"cv": p.positions[:, None]+np.array(config.horizons)[None, :, None]*p.velocities[:, None]}
        models = {}
        for name in MODEL_ANCHORS:
            tp = train.phase2
            fit = fit_target_model(tp.positions, tp.velocities, train_anchors, train_truth, tp.groups, tp.states, train_matches, name, config)
            pred, status = predict_target_model(p.positions, p.velocities, data[test_id]["anchors"], p.groups, p.states, fit)
            predictions[name], models[name] = pred, fit
            for key, cell in fit["cells"].items():
                all_parameters.append({"test_match": test_id, "train_matches": "+".join(train_ids), "model": name, "cell": key,
                                       **{k: cell.get(k) for k in ("status", "sample_count", "gamma", "kappa", "weights", "training_mse", "anchor_rank", "anchor_condition_number")}})
            fit["heldout_prediction_status"] = {str(k): int(v) for k, v in zip(*np.unique(status, return_counts=True))}
            save_json(destination/"models"/f"target_{test_id}_{name}.json", fit)
        null_predictions = []
        for j, h in enumerate(config.horizons):
            train_h = replace(train, phase2=replace(train.phase2, true_positions=train_truth[:, j], duration_seconds=h, horizon_frames=round(h*25)))
            test_h = replace(test, phase2=replace(p, true_positions=data[test_id]["truth"][:, j], duration_seconds=h, horizon_frames=round(h*25)))
            null = fit_intercept_null(train_h, train_signs)
            null_predictions.append(predict_intercept_null(test_h, data[test_id]["signs"], null))
            save_json(destination/"models"/f"target_{test_id}_kinematic_h{h}.json", null)
        predictions["strong_intercept"] = np.stack(null_predictions, axis=1)
        for j, h in enumerate(config.horizons):
            test_h = replace(test, phase2=replace(p, true_positions=data[test_id]["truth"][:, j], duration_seconds=h, horizon_frames=round(h*25)))
            for state in ("all", *DEFENSIVE_STATES):
                for name, pred in predictions.items():
                    row = compare_row(loaded, test_h, predictions["strong_intercept"][:, j], pred[:, j], state)
                    all_rows.append(row | {"model": name, "baseline": "strong_intercept", "train_matches": "+".join(train_ids)})
                row = compare_row(loaded, test_h, predictions["region"][:, j], predictions["multi_anchor"][:, j], state)
                all_rows.append(row | {"model": "multi_anchor", "baseline": "region", "train_matches": "+".join(train_ids)})
        for case in [r for r in cases if r["match_id"] == test_id]:
            i, f, player = case["row"], case["frame"], case["player_index"]
            t = np.arange(round(3*loaded.game.fps)+1)/loaded.game.fps
            observed = loaded.game.xy[f:f+len(t), player]
            trajectories = {"observed": observed.tolist(), "cv": (p.positions[i]+t[:, None]*p.velocities[i]).tolist()}
            for name, model in models.items():
                pred, _ = predict_target_model(p.positions[i:i+1], p.velocities[i:i+1], data[test_id]["anchors"][i:i+1], p.groups[i:i+1], p.states[i:i+1], model, t)
                trajectories[name] = pred[0].tolist() if np.all(np.isfinite(pred)) else None
            payload = case | {"run_id": destination.name, "revision": 1, "horizons": list(config.horizons),
                 "times": t.tolist(), "trajectories": trajectories, "strong_endpoints": predictions["strong_intercept"][i].tolist(),
                 "anchors": data[test_id]["anchors"][i].tolist(), "frame_mode": "native_tracking",
                 "visible_player_count": int(np.all(np.isfinite(loaded.game.xy[f]), axis=1).sum()),
                 "provider_smoothing": "unknown", "human_review": "pending", "target_mode": "frozen_at_prediction_origin"}
            save_json(destination/"cases"/(case["case_id"]+".json"), payload)
    save_csv(destination/"target_evaluation.csv", all_rows)
    save_csv(destination/"target_parameters.csv", all_parameters)
    return all_rows, cases


def summarize(rows: list[dict], group_columns: list[str]) -> list[dict]:
    """Compute source-isolated equal-match summaries and descriptive fold intervals."""
    df = pd.DataFrame(rows)
    result = []
    for key, group in df.groupby(group_columns, sort=True, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        record = dict(zip(group_columns, key))
        valid = group[group.status == "ok"]
        record.update({"folds": len(valid), "expected_folds": len(group), "status": "ok" if len(valid) == len(group) else "insufficient"})
        if len(valid):
            values = valid.absolute_gain_metres.to_numpy()
            draw = np.random.default_rng(20260915).integers(0, len(values), (2000, len(values)))
            record.update({"baseline_rmse": float(valid.baseline_rmse.mean()), "candidate_rmse": float(valid.candidate_rmse.mean()),
                           "absolute_gain_metres": float(values.mean()), "mean_fold_gain_pct": float(valid.gain_pct.mean()),
                           "positive_folds": int((values > 0).sum()), "sample_count": int(valid.sample_count.sum()),
                           "match_resampling_interval": np.quantile(values[draw].mean(axis=1), [.025, .975]).tolist()})
        result.append(record)
    return result


def finish(destination: Path, manifest: dict, closeout: list[dict], targets: list[dict], cases: list[dict]) -> None:
    """Build small public results, honest decision gates, figures and a Markdown report."""
    close_summary = summarize(closeout, ["source", "comparison", "state"])
    target_summary = summarize(targets, ["source", "baseline", "model", "horizon_seconds", "state"])
    region = next(r for r in target_summary if r["baseline"] == "region" and r["state"] == "all" and r["horizon_seconds"] == 3.)
    strong = next(r for r in target_summary if r["baseline"] == "strong_intercept" and r["model"] == "multi_anchor" and r["state"] == "all" and r["horizon_seconds"] == 3.)
    invest = region["status"] == strong["status"] == "ok" and region["mean_fold_gain_pct"] >= 10 and region["positive_folds"] == 3 and strong["mean_fold_gain_pct"] > 0
    limits = ["新增结果均为已使用样例上的探索性留出分析，不解除P5或其他科学发布门槛。",
              "A/B/C/D/E之间差值不是成分分解；E在本折训练数据中联合拟合截距并重新拟合交互残差。",
              "目标、场景在起点冻结；不输入未来球或对手位置，不声称联合模拟22人。",
              "Metrica只有三场匿名比赛，供应商平滑未知；SkillCorner仅用于旧线分源收尾，重建坐标不是探测真值。",
              "比赛重采样未重新拟合，外折训练集重叠；区间是描述性结果，不是总体泛化保证。",
              "权重是几何组合，不是注意力；预测目标不是正确站位，案例全部待人工复核。",
              "10%只是追加投入门槛；未达标结果完整保留，不据此否定一切目标模型。"]
    public = {"run_id": destination.name, "revision": 1, "status": "completed", "nature": "exploratory",
              "protocol_commit": manifest["protocol_commit"], "protocol_sha256": manifest["protocol_sha256"],
              "comparison_definitions": DEFINITIONS, "default_model_changed": False, "scientific_gate_passed": False,
              "investment_gate_passed": bool(invest), "closeout_summary": close_summary,
              "closeout_rows": closeout, "target_summary": target_summary, "target_rows": targets,
              "cases": cases, "limitations": limits, "created_at": manifest["created_at"],
              "evidence_label": "探索性 · 真实比赛整场留出 · 默认模型未更换"}
    public["data_revision"] = content_hash(public)
    save_json(destination/"public_summary.json", public)
    from plot_target_dynamics import plot_results
    plot_results(destination, public)
    lines = ["# 强基线收尾与目标点可行性实验", "", public["evidence_label"], "",
             "## 一、问题与数学模型", "", "比较 E 联合拟合状态条件化运动学与球门坐标系截距，随后仅在训练折残差上拟合交互项。",
             "", "目标系统：dx/dt=v；dv/dt=-gamma*v+kappa*(target(t0)-x)。三个时距共享动力参数与非负单位和权重。",
             "", "## 二、数据与口径", "", "旧线Metrica三场与SkillCorner十场独立整场留出；新线仅Metrica三场。原生米制坐标与时间戳，预测及真值不裁剪。",
             "", "## 三、架构与产物", "", "新增独立目标动力学与截距比较模块；研究页面只读追加结果，不改默认回放或预测模型。", "",
             "## 四、实际留出结果", "", "| 来源/比较 | 基线RMSE(m) | 候选RMSE(m) | 绝对改善(m) | 折均改善 | 正折 |", "|---|---:|---:|---:|---:|---:|"]
    for r in close_summary:
        if r["state"] == "all":
            lines.append(f"| {r['source']} / {r['comparison']} | {r['baseline_rmse']:.6f} | {r['candidate_rmse']:.6f} | {r['absolute_gain_metres']:.6f} | {r['mean_fold_gain_pct']:.3f}% | {r['positive_folds']}/{r['folds']} |")
    lines += ["", "### Metrica目标点实验", "", "| 时距 | 模型 / 基线 | 基线RMSE(m) | 候选RMSE(m) | 折均改善 |", "|---|---|---:|---:|---:|"]
    for r in target_summary:
        if r["state"] == "all":
            lines.append(f"| {r['horizon_seconds']}s | {r['model']} / {r['baseline']} | {r['baseline_rmse']:.4f} | {r['candidate_rmse']:.4f} | {r['mean_fold_gain_pct']:.3f}% |")
    lines += ["", f"投资门槛：{'通过，仍需独立验证' if invest else '未通过，暂停扩大目标模型'}。科学门槛仍未通过。",
              "", "![目标预测误差](figures/target_rmse.png)", "", "![基线收尾](figures/closeout_gain.png)", "",
              "## 五、本次没有做什么", "", *[f"- {s}" for s in limits], "",
              "## 六、下一步", "", "复核预先抽样案例、检查权重识别与失败状态；不自动启用新模型。旧线严格置换尚未完成，九场和青训数据未动。"]
    (destination/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    manifest.update({"status": "completed", "completed_at": datetime.now(timezone.utc).isoformat(), "case_count": len(cases),
                     "investment_gate_passed": bool(invest), "files": {str(p.relative_to(destination)): sha(p) for p in sorted(destination.rglob("*")) if p.is_file() and p.name != "manifest.json"}})
    save_json(destination/"manifest.json", manifest)


def run(run_id: str) -> None:
    """Freeze execution inputs, run honest comparisons, and never overwrite a prior run."""
    if not run_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in run_id):
        raise ValueError("Invalid run identifier")
    destination = ROOT/"outputs/target_dynamics"/run_id
    destination.mkdir(parents=True, exist_ok=False)
    for name in ("models", "cases", "figures"):
        (destination/name).mkdir()
    commit = subprocess.check_output(["git", "log", "-1", "--format=%H", "--", str(PROTOCOL)], cwd=ROOT, text=True).strip()
    committed = subprocess.check_output(["git", "show", f"{commit}:football-analytics/{PROTOCOL.relative_to(ROOT)}"], cwd=ROOT)
    if hashlib.sha256(committed).hexdigest() != sha(PROTOCOL):
        raise ValueError("Protocol must be committed unchanged before evaluation")
    code = [Path(__file__), ROOT/"scripts/plot_target_dynamics.py", ROOT/"scripts/evaluate_strong_kinematic_null.py", *sorted((ROOT/"analytics/football_analytics").glob("*.py"))]
    manifest = {"run_id": run_id, "status": "running", "created_at": datetime.now(timezone.utc).isoformat(), "nature": "exploratory",
                "protocol_commit": commit, "protocol_sha256": sha(PROTOCOL), "config": asdict(TargetDynamicsConfig()),
                "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in code}, "input_hashes": {}, "source_audits": [],
                "old_protocol_status": "P2_pending_not_replaced", "default_model_changed": False, "scientific_gate_passed": False}
    save_json(destination/"manifest.json", manifest)
    save_json(destination/"execution_freeze.json", manifest)
    close_rows, targets, cases = [], [], []
    parameters = pd.read_csv(ROOT/"outputs/strong_kinematic_null/fold_parameters.csv").query("parameter_type == 'selected_distance_scales'")
    try:
        for source in ("Metrica", "SkillCorner"):
            print(f"LOAD {source}", flush=True)
            config = legacy.StrongKinematicNullConfig()
            matches = legacy._load_source(source, config)
            scales = parameters[parameters.source == source]
            if len(scales) != len(matches) or set(scales.scale_index.astype(int)) != {2}:
                raise ValueError("Archived training scales disagree with preregistered fixed scale")
            for _, row in scales.iterrows():
                if str(row.outer_test_seen).lower() != "false" or set(str(row.selection_matches).split("+")) != set(matches)-{row.test_match}:
                    raise ValueError("Scale selection saw a held-out match")
            cache = legacy.SampleCache(matches, config)
            original, signs = {}, {}
            for match_id, loaded in matches.items():
                print(f"PREPARE {source} {match_id}", flush=True)
                base = cache.get(match_id, 1., 2)
                valid, _ = native_endpoints(loaded, base, (1.,))
                original[match_id] = skn.subset_strong_samples(base, valid)
                signs[match_id] = goal_signs(loaded, original[match_id])
                for p in sorted((ROOT/"data/downloads"/source.lower()/match_id).rglob("*")):
                    if p.is_file():
                        manifest["input_hashes"][str(p.relative_to(ROOT))] = sha(p)
                observed = loaded.game.observed_mask
                sp = original[match_id].phase2
                manifest["source_audits"].append({"source": source, "match_id": match_id, "fps": loaded.game.fps,
                    "rows": original[match_id].size, "row_hash": row_hash(sp.frame_indices, sp.player_indices),
                    "target_detected_share": float(sp.target_observed.mean()) if observed is not None else None,
                    "provider_smoothing": "unknown", "causal_context": loaded.context.provenance})
            save_json(destination/f"input_freeze_{source}.json", manifest["input_hashes"])
            for test_id, loaded in matches.items():
                train_ids = sorted(set(matches)-{test_id})
                print(f"CLOSEOUT {source} holdout={test_id}", flush=True)
                train = skn.concatenate_strong_samples([original[k] for k in train_ids])
                fit = fit_closeout(train, np.concatenate([signs[k] for k in train_ids]), original[test_id], signs[test_id])
                save_json(destination/"models"/f"closeout_{source}_{test_id}.json", fit["fits"])
                for label, (baseline, candidate) in fit["comparisons"].items():
                    for state in ("all", *DEFENSIVE_STATES):
                        row = compare_row(loaded, original[test_id], baseline, candidate, state)
                        close_rows.append(row | {"comparison": label, "baseline": DEFINITIONS[label][0],
                                                 "candidate": DEFINITIONS[label][1], "train_matches": "+".join(train_ids)})
            save_csv(destination/"closeout_evaluation.csv", close_rows)
            if source == "Metrica":
                targets, cases = run_targets(matches, original, destination)
            save_json(destination/"manifest.json", manifest)
        finish(destination, manifest, close_rows, targets, cases)
        print(f"COMPLETED {destination}", flush=True)
    except Exception as exc:
        manifest.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        save_json(destination/"manifest.json", manifest)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    run(parser.parse_args().run_id)
