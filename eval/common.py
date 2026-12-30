"""Shared helpers for training and evaluation."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def read(name):
    return [json.loads(line) for line in open(ROOT / "eval" / name, encoding="utf-8")]


def pmap(fn, items, workers=4):
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(fn, items))


def auc(pos, neg):
    if not len(pos) or not len(neg):
        return float("nan")
    p, n = np.asarray(pos, float)[:, None], np.asarray(neg, float)[None]
    return float((p > n).mean() + 0.5 * (p == n).mean())


def prf(y, pred):
    y, pred = np.asarray(y, bool), np.asarray(pred, bool)
    tp, fp, fn = int((y & pred).sum()), int((~y & pred).sum()), int((y & ~pred).sum())
    return {
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp else 0.0,
        "tp": tp, "fp": fp, "n_ai": int(y.sum()), "n_human": int((~y).sum()),
    }
