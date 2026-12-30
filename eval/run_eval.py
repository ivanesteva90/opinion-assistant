"""Measures the detector on texts that training never sees: eval/golden, or eval/holdout with --holdout.

    venv/bin/python eval/run_eval.py            print the tables
    venv/bin/python eval/run_eval.py --write    also write eval/results_<set>.md (tables for the report)
"""
import importlib.util
import os
import sys

import numpy as np
from common import ROOT, auc, pmap, prf, read

from backend.detection import ensemble as E
from backend.detection import lm_features as lm
from backend.detection.stylometry import SIGNALS

os.environ["DETECTOR_ENABLE_CALIBRATION"] = "0"


def baseline():
    spec = importlib.util.spec_from_file_location("baseline_detector", ROOT / "eval/baseline/detector.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.analyze_text


def features(rows):
    stats = pmap(lambda d: lm.token_stats(d["text"]), rows)
    return [E.document_features(d["text"], s) for d, s in zip(rows, stats)]


def main():
    name = "holdout" if "--holdout" in sys.argv else "golden"
    gold = read(f"{name}/human.jsonl") + read(f"{name}/ai.jsonl")
    if not lm.available():
        raise SystemExit("Run first: python -m backend.detection.fetch_model")
    y = np.array([d["label"] == "ai" for d in gold], int)
    level = np.array([d["level"] for d in gold])
    F = features(gold)
    w = E.load_weights()

    systems = {
        "Ensemble": np.array([E.apply_model(w["full"], f) - 50 for f in F]),
        "Ensemble sin modelo local": np.array([E.apply_model(w["style"], f) - 50 for f in F]),
    }
    old = [baseline()(d["text"]) for d in gold]
    systems["solo patrones de escritura"] = np.array([E.apply_model(w["patterns"], f) - 50 for f in F])
    names = SIGNALS + lm.FEATURES
    for n in names:
        rule = w["single"][n]
        systems[f"solo {n}"] = np.array([rule["sign"] * f[n] - rule["cut"] for f in F])

    lines = []
    for lv in ("long", "short"):
        m = level == lv
        if not m.any():
            continue
        lines += [f"### Textos {'largos' if lv == 'long' else 'cortos'}", "",
                  "| Sistema | AUC | Precision | Recall | F1 | Humanos acusados |", "|---|---|---|---|---|---|"]
        rows = [(n, z[m], z[m] >= 0) for n, z in systems.items()]
        rows.insert(2, ("Detector anterior", np.array([r["score"] for r in old])[m],
                        np.array([r["label"].startswith("AI") for r in old])[m]))
        rows[3:] = sorted(rows[3:], key=lambda r: -prf(y[m], r[2])["f1"])
        for n, z, pred in rows:
            r = prf(y[m], pred)
            lines.append(f"| {n} | {auc(z[y[m] == 1], z[y[m] == 0]):.2f} | {r['precision']:.2f} | {r['recall']:.2f} | "
                         f"{r['f1']:.2f} | {r['fp']}/{r['n_human']} |")
        lines.append("")
    lines += ["### Textos de IA detectados, por modelo", "", "| Modelo | Con modelo local | Sin modelo local |", "|---|---|---|"]
    for g in sorted({d["generator"] for d in gold if d["label"] == "ai"}):
        m = np.array([d.get("generator") == g for d in gold])
        full, style = ((systems[n][m] >= 0).sum() for n in ("Ensemble", "Ensemble sin modelo local"))
        lines.append(f"| {g} | {full}/{m.sum()} | {style}/{m.sum()} |")
    lines.append("")
    print("\n".join(lines))
    wrong = [(d["id"], d["domain"], round(z + 50)) for d, z, t in zip(gold, systems["Ensemble"], y) if (z >= 0) != t]
    print("Fallos del ensemble:", wrong)
    if "--write" in sys.argv:
        (ROOT / f"eval/results_{name}.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
