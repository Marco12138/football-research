"""Frozen-probability diagnostics; no default model, label or test-set changes."""
from __future__ import annotations

from collections import Counter
import numpy as np
from . import event_geometry as eg

RUN = "20261019-rare-action-v1"
SEED = 20261019


def training_prior(rows: list[dict]) -> np.ndarray:
    """Equal-match class frequency, estimated on training matches only."""
    ids = sorted({r["match_id"] for r in rows})
    frequencies = []
    for mid in ids:
        labels = Counter(r["label"] for r in rows if r["match_id"] == mid)
        frequencies.append(np.array([labels[k] for k in eg.CLASSES], dtype=float)/sum(labels.values()))
    prior = np.mean(frequencies, axis=0)
    if np.any(prior <= 0):
        raise ValueError("Prior diagnostic requires all training classes")
    return prior


def adjust_prior(p: np.ndarray, prior: np.ndarray) -> np.ndarray:
    """Cost-sensitive diagnostic scores, explicitly not calibrated probabilities."""
    if np.any(prior <= 0) or not np.isfinite(prior).all():
        raise ValueError("Invalid training prior")
    scores = p/prior
    return scores/scores.sum(axis=1, keepdims=True)


def from_metadata(model: dict, rows: list[dict]) -> np.ndarray:
    """Replay the original fitted linear predictor without refitting/scaler leakage."""
    x = np.asarray([[r["features"][n] for n in model["features"]] for r in rows])
    z = (x-np.asarray(model["mean"]))/np.asarray(model["scale"])
    logits = z@np.asarray(model["coefficients"]).T+np.asarray(model["intercept"])
    p = np.exp(logits-logits.max(axis=1, keepdims=True))
    return p/p.sum(axis=1, keepdims=True)


def diagnostics(y: np.ndarray, p: np.ndarray) -> dict:
    """Retain rare-class errors, ranking and class-prior baseline, not recall alone."""
    from sklearn.metrics import average_precision_score, roc_auc_score
    result = eg.metrics(y, p); actual = y == 2; predicted = p.argmax(axis=1) == 2
    result.update(rare_n=int(actual.sum()), predicted_rare_n=int(predicted.sum()),
        rare_precision=float(actual[predicted].mean()) if predicted.any() else None,
        rare_recall=float(predicted[actual].mean()) if actual.any() else None,
        rare_false_positive_rate=float(predicted[~actual].mean()) if (~actual).any() else None,
        rare_prevalence=float(actual.mean()),
        rare_average_precision=float(average_precision_score(actual, p[:, 2])) if actual.any() else None,
        rare_auc=float(roc_auc_score(actual, p[:, 2])) if actual.any() and (~actual).any() else None,
        rare_top2_recall=float((np.argsort(-p, axis=1, kind="stable")[actual, :2] == 2).any(axis=1).mean()) if actual.any() else None,
        rare_mean_probability=float(p[actual, 2].mean()) if actual.any() else None)
    return result


def select_cases(rows: list[dict], predictions: dict[str, np.ndarray], subtypes: dict[str, str]) -> list[dict]:
    """Frozen failure-enriched random strata with match and possession quotas."""
    rng = np.random.default_rng(SEED); selected = []; matches = Counter(); used = set()
    strata = [("missed_shot", 3), ("missed_dribble", 3), ("false_positive", 2), ("true_positive", 2)]
    for group, quota in strata:
        candidates = []
        for r in sorted(rows, key=lambda v: (v["match_id"], v["seconds"], v["event_id"])):
            positive = r["label"] == "shot_or_dribble"; guess = int(predictions[r["event_id"]].argmax()) == 2
            qualifies = ((group == "missed_shot" and positive and not guess and subtypes.get(r["event_id"]) == "Shot")
                or (group == "missed_dribble" and positive and not guess and subtypes.get(r["event_id"]) == "Dribble")
                or (group == "false_positive" and not positive and guess)
                or (group == "true_positive" and positive and guess))
            if qualifies: candidates.append(r)
        n = 0
        for i in rng.permutation(len(candidates)):
            r = candidates[int(i)]; key = (r["match_id"], r["period"], r["possession_id"])
            if key in used or matches[r["match_id"]] >= 2: continue
            selected.append({"event_id": r["event_id"], "match_id": r["match_id"], "group": group})
            used.add(key); matches[r["match_id"]] += 1; n += 1
            if n == quota: break
    return selected
