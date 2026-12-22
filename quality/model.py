"""A small reproducible alarm experiment on synthetic lots, with chronological evaluation."""

import json
from functools import lru_cache

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import average_precision_score, confusion_matrix

FEATURES = ("offset", "vibration", "cycle", "humidity", "runtime")
LABELS = ("尺寸偏差", "振动强度", "节拍偏差", "相对湿度", "累计工时")


def sample(n=1800, seed=2028):
    rng = np.random.default_rng(seed)
    # Future lots drift. Labels are deliberately noisy; time and labels are never predictors.
    age = np.arange(n) / n
    offset = rng.normal(0, 1, n) + 0.48 * age
    vib = rng.normal(0, 1, n) + 0.34 * age
    cycle = rng.normal(0, 1, n)
    humidity = rng.uniform(30, 85, n)
    runtime = rng.uniform(0, 36, n)
    x = np.column_stack([offset, vib, cycle, humidity, runtime])
    logit = (
        -4.9
        + 1.65 * np.abs(offset)
        + 1.2 * np.maximum(0, vib)
        + 0.55 * (cycle < -0.9)
        + 1.25 * ((humidity > 72) & (runtime > 25))
    )
    y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    return x, y


def score(y, p, threshold):
    tn, fp, fn, tp = map(
        int, confusion_matrix(y, np.asarray(p) >= threshold, labels=[0, 1]).ravel()
    )
    return {
        "threshold": round(float(threshold), 4),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "flagged": tp + fp,
        "precision": round(tp / max(tp + fp, 1), 4),
        "recall": round(tp / max(tp + fn, 1), 4),
        "cost": 5 * fn + fp,
    }


def select_threshold(y, p):
    # Select on validation only. The five-to-one cost ratio is an assumption for this demo.
    options = (score(y, p, i / 100) for i in range(1, 100))
    return min(options, key=lambda s: (s["cost"], s["flagged"], -s["threshold"]))["threshold"]


@lru_cache(maxsize=1)
def experiment():
    x, y = sample()
    train, val, test = slice(0, 1100), slice(1100, 1450), slice(1450, None)
    clf = RandomForestClassifier(n_estimators=120, min_samples_leaf=6, random_state=18, n_jobs=1)
    clf.fit(x[train], y[train])
    cut = select_threshold(y[val], clf.predict_proba(x[val])[:, 1])
    predicted = clf.predict_proba(x[test])[:, 1]
    imp = permutation_importance(
        clf,
        x[val],
        y[val],
        scoring="average_precision",
        n_repeats=4,
        random_state=45,
        n_jobs=1,
    )
    ranking = sorted(
        [
            {"name": LABELS[i], "drop": round(float(v), 4)}
            for i, v in enumerate(imp.importances_mean)
        ],
        key=lambda d: -d["drop"],
    )
    lots = []
    for i, value in enumerate(predicted):
        lots.append(
            {
                "id": f"L{1451 + i}",
                "probability": round(float(value), 6),
                "flag": bool(value >= cut),
                "values": dict(
                    zip(FEATURES, [round(float(v), 3) for v in x[test][i]], strict=False)
                ),
            }
        )
    return {
        "train": 1100,
        "validation": 350,
        "holdout": 350,
        "seed": 2028,
        "positive": int(y[test].sum()),
        "ap": round(float(average_precision_score(y[test], predicted)), 4),
        "baseline": score(y[test], predicted, 0.50),
        "chosen": score(y[test], predicted, cut),
        "importance": ranking,
        "lots": sorted(lots, key=lambda t: -t["probability"]),
    }


def lot(lot_id):
    found = next((r for r in experiment()["lots"] if r["id"] == lot_id), None)
    if found is None:
        raise LookupError("未知批次")
    return found


def compact():
    return {k: v for k, v in experiment().items() if k != "lots"}


if __name__ == "__main__":
    print(json.dumps(compact(), ensure_ascii=False, indent=2))
