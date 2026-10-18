"""Whole-match nested validation; the optional sklearn dependency stays offline."""
from __future__ import annotations

import warnings
import math
import numpy as np

from . import event_geometry as eg


def fit(train: list[dict], names: tuple[str, ...], c: float) -> tuple[object, dict]:
    """Fit scaling and penalized multinomial logits exclusively on training matches."""
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    x = np.asarray([[r["features"][name] for name in names] for r in train])
    y = np.asarray([eg.CLASSES.index(r["label"]) for r in train])
    if len(np.unique(y)) != len(eg.CLASSES):
        raise ValueError("Training split lacks a preregistered class")
    matches = np.asarray([r["match_id"] for r in train]); unique, counts = np.unique(matches, return_counts=True)
    count = dict(zip(unique, counts)); weight = np.asarray([len(train)/len(unique)/count[m] for m in matches])
    model = make_pipeline(StandardScaler(), LogisticRegression(C=c, solver="lbfgs", max_iter=1000, tol=1e-6))
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        model.fit(x, y, standardscaler__sample_weight=weight, logisticregression__sample_weight=weight)
    scaler, estimator = model.steps[0][1], model.steps[1][1]
    return model, {"features": list(names), "C": c, "mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
                   "coefficients": estimator.coef_.tolist(), "intercept": estimator.intercept_.tolist(),
                   "iterations": estimator.n_iter_.tolist(), "training_matches": [int(m) for m in unique]}


def probabilities(model: object, rows: list[dict], names: tuple[str, ...]) -> np.ndarray:
    """Transform held-out inputs using the fitted training scaler only."""
    x = np.asarray([[r["features"][name] for name in names] for r in rows])
    return model.predict_proba(x)


def mean_match_loss(rows: list[dict], p: np.ndarray) -> float:
    """Prevent high-event-count matches dominating hyperparameter selection."""
    ids = np.asarray([r["match_id"] for r in rows]); y = np.asarray([eg.CLASSES.index(r["label"]) for r in rows])
    return float(np.mean([eg.metrics(y[ids == m], p[ids == m])["log_loss"] for m in np.unique(ids)]))


def choose(train: list[dict], names: tuple[str, ...], config: eg.BridgeConfig) -> tuple[float, list[dict]]:
    """Use three deterministic, disjoint match groups inside the outer training set."""
    ordered = sorted({(r["date"], r["match_id"]) for r in train})
    groups = [[mid for _, mid in ordered[i::3]] for i in range(3)]
    results = []
    for c in config.c_grid:
        losses = []
        for i, validation_ids in enumerate(groups):
            fitting = [r for r in train if r["match_id"] not in validation_ids]
            validation = [r for r in train if r["match_id"] in validation_ids]
            model, _ = fit(fitting, names, c)
            loss = mean_match_loss(validation, probabilities(model, validation, names)); losses.append(loss)
            results.append({"C": c, "inner_group": i, "training_matches": sorted({r["match_id"] for r in fitting}),
                            "validation_matches": validation_ids, "mean_match_log_loss": loss})
        results.append({"C": c, "inner_group": "mean", "mean_match_log_loss": float(np.average(losses, weights=[len(g) for g in groups]))})
    best = min((r for r in results if r["inner_group"] == "mean"), key=lambda r: (r["mean_match_log_loss"], r["C"]))
    return best["C"], results


def evaluate(rows: list[dict], config: eg.BridgeConfig, progress: object | None = None,
             chronological_matches: list[int] | None = None) -> dict:
    """Retain every whole-match fold, temporal check, failure and paired prediction."""
    ordered = sorted({(r["date"], r["match_id"]) for r in rows})
    splits = [("leave_match_out", str(mid), [mid]) for _, mid in ordered]
    chronology = chronological_matches or [mid for _, mid in ordered]
    usable = {mid for _, mid in ordered}
    splits.append(("forward_time", "first22_to_last12", [mid for mid in chronology[22:] if mid in usable]))
    evaluations, predictions, selection, models, failures = [], [], [], [], []
    for scheme, fold, test_ids in splits:
        train = [r for r in rows if r["match_id"] not in test_ids]
        test = [r for r in rows if r["match_id"] in test_ids]
        if progress:
            progress(f"{scheme} {fold}: train={len(train)} test={len(test)}")
        expected_hash = eg.row_hash(test)
        ytrain = np.asarray([eg.CLASSES.index(r["label"]) for r in train])
        train_ids = np.asarray([r["match_id"] for r in train])
        counts = sum(np.bincount(ytrain[train_ids == m], minlength=len(eg.CLASSES))/(train_ids == m).sum()
                     for m in np.unique(train_ids))*len(train)/len(np.unique(train_ids))+1
        freq = counts/counts.sum()
        arms = {"frequency": np.tile(freq, (len(test), 1))}
        try:
            for arm, names in eg.ARMS.items():
                c, inner = choose(train, names, config)
                selection.extend({"scheme": scheme, "fold": fold, "arm": arm, **r} for r in inner)
                model, metadata = fit(train, names, c)
                models.append({"scheme": scheme, "fold": fold, "arm": arm, "scoring_row_hash": expected_hash,
                               "test_matches": test_ids, **metadata})
                arms[arm] = probabilities(model, test, names)
                if eg.row_hash(test) != expected_hash:
                    raise AssertionError("Paired scoring rows changed")
            y = np.asarray([eg.CLASSES.index(r["label"]) for r in test]); ids = np.asarray([r["match_id"] for r in test])
            for arm, p in arms.items():
                for mid in test_ids:
                    ix = ids == mid
                    evaluations.append({"scheme": scheme, "fold": fold, "match_id": mid, "arm": arm, "status": "completed",
                                        "scoring_row_hash": eg.row_hash([r for r in test if r["match_id"] == mid]), **eg.metrics(y[ix], p[ix])})
            for i, r in enumerate(test):
                value = {k: r.get(k) for k in ("match_id", "event_id", "label", "team", "player", "period", "seconds", "possession_id")}
                value.update(scheme=scheme, fold=fold, input_sha256=r["input_sha256"])
                for arm, p in arms.items():
                    value[arm] = p[i].tolist()
                    value[arm+"_loss"] = float(-np.log(max(p[i, y[i]], 1e-15)))
                value["paired_improvement"] = value["events_loss"]-value["events_geometry_loss"]
                predictions.append(value)
        except (ValueError, RuntimeError, Warning) as exc:
            failure = {"scheme": scheme, "fold": fold, "test_matches": test_ids, "status": "failed", "error": str(exc)}
            failures.append(failure)
            if progress:
                progress("FAILED: " + str(failure))
    return {"evaluation": evaluations, "predictions": predictions, "inner_selection": selection, "models": models, "failures": failures}


def summarize(result: dict, config: eg.BridgeConfig) -> dict:
    """Report all arms and diagnostic contrasts without erasing failed folds."""
    summary, contrasts = [], []
    for scheme in ("leave_match_out", "forward_time"):
        for arm in ("frequency", *eg.ARMS):
            rr = [r for r in result["evaluation"] if r["scheme"] == scheme and r["arm"] == arm]
            if not rr:
                continue
            summary.append({"scheme": scheme, "arm": arm, "matches": len(rr), "n": sum(r["n"] for r in rr),
                            **{k: float(np.mean([r[k] for r in rr])) for k in ("log_loss", "brier", "macro_f1", "accuracy")}})
        for baseline in ("events", "events_visibility"):
            a = {r["match_id"]: r["log_loss"] for r in result["evaluation"] if r["scheme"] == scheme and r["arm"] == baseline}
            b = {r["match_id"]: r["log_loss"] for r in result["evaluation"] if r["scheme"] == scheme and r["arm"] == "events_geometry"}
            if a and a.keys() == b.keys():
                contrasts.append({"scheme": scheme, "baseline": baseline, "model": "events_geometry",
                                  **eg.bootstrap_difference([a[m]-b[m] for m in sorted(a)], config)})
    main = next((c for c in contrasts if c["scheme"] == "leave_match_out" and c["baseline"] == "events"), None)
    temporal = next((c for c in contrasts if c["scheme"] == "forward_time" and c["baseline"] == "events"), None)
    support = bool(main and temporal and not result["failures"] and main["interval"][0] > 0
                   and main["positive_matches"] >= math.ceil(2*main["matches"]/3) and temporal["difference"] > 0)
    return {"scores": summary, "contrasts": contrasts, "exploratory_support": support, "failures": result["failures"]}
