"""Learns the detector weights from eval/train only. eval/golden is never read here.

    venv/bin/python eval/train.py
"""
import datetime
import json
from collections import Counter

import numpy as np
from common import auc, pmap, prf, read

from backend.detection import ensemble as E
from backend.detection import lm_features as lm
from backend.detection.patterns import PREFIX
from backend.detection.segment import words
from backend.detection.stylometry import FEATURES as STYLE
from backend.detection.stylometry import SIGNALS, WORD_FEATURES

MAX_FALSE_ALARM = 0.03
MIN_TEXTS = 25  # a pattern must appear in this many training texts to be used
MIN_SENTENCES = 100
rng = np.random.default_rng(0)


def fit(X, y, l2, w=None):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = np.c_[np.clip((X - mu) / sd, -3, 3), np.ones(len(X))]
    w = np.ones(len(X)) if w is None else w
    beta, reg = np.zeros(Z.shape[1]), np.r_[np.full(X.shape[1], l2), 1e-6]
    for _ in range(40):
        p = 1 / (1 + np.exp(-Z @ beta))
        step = np.linalg.solve((Z * (w * p * (1 - p))[:, None]).T @ Z + np.diag(reg), Z.T @ (w * (p - y)) + reg * beta)
        beta -= step
        if np.abs(step).max() < 1e-7:
            break
    return mu, sd, beta


def predict(m, X):
    mu, sd, beta = m
    return np.clip((X - mu) / sd, -3, 3) @ beta[:-1] + beta[-1]


def cv(X, y, groups, l2, w=None, k=7):
    """Out-of-fold scores. A human text and its AI twin always share a fold."""
    ids = rng.permutation(np.unique(groups))
    out = np.zeros(len(y))
    for fold in np.array_split(ids, k):
        test = np.isin(groups, fold)
        out[test] = predict(fit(X[~test], y[~test], l2, None if w is None else w[~test]), X[test])
    return out


def threshold(z, y):
    best = (-1.0, 0.0)
    for t in np.unique(z):
        r = prf(y, z >= t)
        if r["fp"] / r["n_human"] <= MAX_FALSE_ALARM and r["f1"] > best[0]:
            best = (r["f1"], float(t))
    return best[1]


def common_patterns(rows, minimum):
    seen = Counter(k for r in rows for k in r if k.startswith(PREFIX))
    return sorted(k for k, n in seen.items() if n >= minimum)


def build(name, rows, y, groups, features, w=None, strengths=(30, 100, 300)):
    X = np.array([[r.get(f, 0.0) for f in features] for r in rows])
    l2 = max(strengths, key=lambda v: auc(*(lambda z: (z[y == 1], z[y == 0]))(cv(X, y, groups, v, w))))
    z = cv(X, y, groups, l2, w)
    t = threshold(z, y)
    r = prf(y, z >= t)
    print(f"{name:15s} l2={l2:<4} CV AUC={auc(z[y == 1], z[y == 0]):.3f} P={r['precision']:.2f} R={r['recall']:.2f} F1={r['f1']:.2f}")
    mu, sd, beta = fit(X, y, l2, w)
    return {
        "features": features, "mean": mu.tolist(), "std": sd.tolist(), "coef": beta[:-1].tolist(),
        "intercept": float(beta[-1] - t),  # shifted so that score 50 is the decision threshold
        "cv_auc": round(auc(z[y == 1], z[y == 0]), 3), "cv_f1": round(r["f1"], 3),
    }


def single_cut(v, y):
    """Best cut for one signal alone, so run_eval can compare it with the ensemble."""
    sign = 1 if auc(v[y == 1], v[y == 0]) >= 0.5 else -1
    return {"sign": sign, "cut": float(max(np.unique(sign * v), key=lambda t: prf(y, sign * v >= t)["f1"]))}


def main():
    # rewritten.jsonl (generate_rewrites.py): AI texts rewritten by AI, which are still AI.
    data = read("train/human.jsonl") + read("train/ai.jsonl") + read("train/rewritten.jsonl")
    y = np.array([d["label"] == "ai" for d in data], int)
    groups = np.array([d.get("pair_id", d["id"]) for d in data])
    stats = pmap(lambda d: lm.token_stats(d["text"]), data)
    if stats[0] is None:
        raise SystemExit("Run first: python -m backend.detection.fetch_model")
    docs = [E.document_features(d["text"], s) for d, s in zip(data, stats)]

    patterns = common_patterns(docs, MIN_TEXTS)
    # Claude is a small part of the training texts and the hardest to spot, so it counts double.
    weight = np.array([2.0 if d.get("generator", "").startswith("claude") else 1.0 for d in data])

    sent, sy, sg = [], [], []
    for d, s, label, g in zip(data, stats, y, groups):
        for a, b, text in E.sentence_spans(d["text"]):
            if len(words(text)) >= 6:
                sent.append(E.sentence_features(text, s.slice(a, b)))
                sy.append(label)
                sg.append(g)
    sy, sg = np.array(sy), np.array(sg)
    s_style = ["word_len", "marker_density", "triad_density", "participle_tail", "passive_density", "sentence_len"] + WORD_FEATURES
    s_patterns = common_patterns(sent, MIN_SENTENCES)
    s_lm = ["surprise", "entropy", "discrepancy", "top1", "top20"]

    out = {
        "created": str(datetime.date.today()), "n_train": len(data),
        "full": build("full", docs, y, groups, STYLE + lm.FEATURES + patterns, weight),
        "style": build("style", docs, y, groups, STYLE + patterns, weight),
        "patterns": build("patterns", docs, y, groups, patterns, weight),  # only for run_eval
        "sentence_full": build("sentence_full", sent, sy, sg, s_style + s_lm + s_patterns, None, (100, 300)),
        "sentence_style": build("sentence_style", sent, sy, sg, s_style + s_patterns, None, (100, 300)),
    }
    out["single"] = {}
    for name in SIGNALS + lm.FEATURES:
        v = np.array([d[name] for d in docs])
        out["single"][name] = single_cut(v, y)
        print(f"  {name:22s} AUC {auc(v[y == 1], v[y == 0]):.2f}")
    E.WEIGHTS_FILE.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
