"""Combines style and predictability signals into one score, plus a per-sentence view."""
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import lm_features as lm
from .patterns import PREFIX, pattern_features
from .segment import is_probably_english, split_sentences, words
from .stylometry import WORD_FEATURES, find_markers, stylometric_features

MIN_WORDS = 80
AI_FROM = 65  # score bands shown to the user; 50 is the decision threshold
HUMAN_BELOW = 35
SENTENCE_FLAG = 65
WEIGHTS_FILE = Path(__file__).with_name("weights.json")

LABELS = {
    "ai": "Likely AI-generated",
    "human": "Likely human-written",
    "mixed": "Uncertain or mixed",
    "inconclusive": "Inconclusive",
}


@lru_cache(maxsize=1)
def load_weights() -> Dict[str, Any]:
    return json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))


def sentence_spans(text: str) -> List[Tuple[int, int, str]]:
    spans, cursor = [], 0
    for sentence in split_sentences(text):
        start = text.find(sentence, cursor)
        start = cursor if start < 0 else start
        cursor = start + len(sentence)
        spans.append((start, cursor, sentence))
    return spans


def document_features(text: str, stats: Optional[lm.TokenStats]) -> Dict[str, float]:
    feats = {**stylometric_features(text), **pattern_features(text)}
    if stats is not None:
        feats.update(lm.lm_features(stats, [(a, b) for a, b, _ in sentence_spans(text)]))
    return feats


def sentence_features(sentence: str, stats: Optional[lm.TokenStats]) -> Dict[str, float]:
    ws = words(sentence)
    style = stylometric_features(sentence)
    feats = {k: style[k] for k in ("word_len", "marker_density", "triad_density", "participle_tail", "passive_density", *WORD_FEATURES)}
    feats.update(pattern_features(sentence))
    feats["sentence_len"] = float(len(ws))
    if stats is not None and len(stats.nll):
        feats.update(
            surprise=float(stats.nll.mean()),
            entropy=float(stats.entropy.mean()),
            discrepancy=lm.discrepancy(stats),
            top1=float((stats.rank < 1).mean()),
            top20=float((stats.rank < 20).mean()),
        )
    return feats


def apply_model(model: Dict[str, Any], feats: Dict[str, float]) -> float:
    z = model["intercept"]
    for name, mu, sd, coef in zip(model["features"], model["mean"], model["std"], model["coef"]):
        # Clipping stops one extreme value from deciding the result alone.
        value = feats.get(name, 0.0 if name.startswith(PREFIX) else mu)
        z += coef * max(-3.0, min(3.0, (value - mu) / sd))
    return 100.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def passage_score(text: str, fast: bool = False) -> float:
    """Score with no minimum length. Only for ranking versions of one passage, never shown to the user.

    `fast` skips the language model, for ranking many versions of a long text."""
    stats = None if fast else lm.token_stats(text)
    return apply_model(load_weights()["full" if stats is not None else "style"], document_features(text, stats))


def _inconclusive(reason: str, word_count: int) -> Dict[str, Any]:
    return {
        "score": None,
        "verdict": "inconclusive",
        "label": LABELS["inconclusive"],
        "reasoning": reason,
        "word_count": word_count,
        "sentences": [],
        "markers": [],
        "signals": {},
        "method": None,
        "warnings": [reason],
    }


def analyze(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    n = len(words(text))
    if n < MIN_WORDS:
        return _inconclusive(f"Inconclusive: {n} words is too short to judge. Use at least {MIN_WORDS}.", n)
    if not is_probably_english(text):
        return _inconclusive("Inconclusive: this detector only supports English for now.", n)

    weights = load_weights()
    stats = lm.token_stats(text)
    kind = "full" if stats is not None else "style"
    feats = document_features(text, stats)
    score = round(apply_model(weights[kind], feats))

    rows = []
    for begin, end, sentence in sentence_spans(text):
        size = len(words(sentence))
        value: Optional[int] = None
        if size >= 6:
            part = stats.slice(begin, end) if stats is not None else None
            value = round(apply_model(weights["sentence_" + kind], sentence_features(sentence, part)))
        rows.append(
            {"text": sentence, "start": begin, "end": end, "score": value, "flagged": value is not None and value >= SENTENCE_FLAG}
        )

    verdict = "ai" if score >= AI_FROM else "human" if score < HUMAN_BELOW else "mixed"
    markers = find_markers(text)
    warnings = []
    flagged = sum(r["flagged"] for r in rows)
    reasoning = f"{flagged} of {len(rows)} sentences read as AI-like"
    if markers:
        names = list(dict.fromkeys(m["name"] for m in markers))[:3]
        reasoning += f"; common AI phrasing found: {', '.join(names)}"
    return {
        "score": score,
        "verdict": verdict,
        "label": LABELS[verdict],
        "reasoning": reasoning + ".",
        "word_count": n,
        "sentences": rows,
        "markers": markers,
        "signals": {k: round(v, 4) for k, v in feats.items() if k not in WORD_FEATURES and not k.startswith(PREFIX)},
        "method": kind,
        "warnings": warnings,
    }
