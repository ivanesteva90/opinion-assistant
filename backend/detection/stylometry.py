"""Stylistic signals. Dates, numbers and citations are left out on purpose:
an AI text with figures in it should not pass as human because of them."""
import re
from collections import Counter
from math import sqrt
from statistics import mean, pstdev
from typing import Dict, List, Tuple

from .segment import split_sentences, words

# Weighted markers of LLM prose: (pattern, weight, name shown to the user).
MARKERS: List[Tuple[re.Pattern, float, str]] = [
    (re.compile(p, re.IGNORECASE), w, n)
    for p, w, n in [
        (r"\b(?:furthermore|moreover|additionally)\b", 1.0, "formal connector"),
        (r"\b(?:in conclusion|in summary|overall|ultimately|notably|importantly)\b,?", 0.8, "summary connector"),
        (r"\bit is (?:important|worth|crucial|essential) (?:to note|noting|to)\b", 1.5, "it is important to note"),
        (r"\bplay(?:s|ed|ing)? an? (?:\w+ )?role\b", 1.0, "plays a role"),
        (r"\b(?:delve|delves|delving|tapestry|testament|realm|landscape|cornerstone|paradigm)\b", 1.5, "LLM vocabulary"),
        (r"\b(?:crucial|pivotal|paramount|multifaceted|nuanced|holistic|profound|intricate|robust|seamless)\b", 1.0, "inflated adjective"),
        (r"\b(?:underscor|highlight|foster|leverag|facilitat|enhanc|encompass|necessitat|exacerbat|mitigat)\w*\b", 0.7, "inflated verb"),
        (r"\b(?:comprehensive|significant(?:ly)?|complex interplay|interplay)\b", 0.4, "generic intensifier"),
        (r"\bnot only\b.{1,80}\bbut(?: also)?\b", 1.0, "not only... but also"),
        (r"[—–](?=\s*[a-z])", 0.5, "em dash"),
    ]
]

RE_TRIAD = re.compile(r"\b[\w'-]+(?: [\w'-]+){0,3}, [\w'-]+(?: [\w'-]+){0,3},? (?:and|or) [\w'-]+", re.IGNORECASE)
RE_PARTICIPLE_TAIL = re.compile(r", (?:\w+ly )?(?!(?:during|including|according|regarding|concerning)\b)\w{3,}ing\b", re.IGNORECASE)
RE_PASSIVE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?\w+(?:ed|en)\b", re.IGNORECASE)

SIGNALS = [
    "lexical_variety", "bigram_repeat", "sentence_cv", "sentence_len", "word_len",
    "marker_density", "triad_density", "participle_tail", "passive_density",
    "comma_rate", "semicolon_rate", "ing_rate", "ly_rate", "abstract_noun_rate",
]

# How often each everyday word appears. It says little about the topic, and it tells
# apart models that avoid the stock phrases in MARKERS.
COMMON_WORDS = (
    "the of and to a in that is was for with as by not be are were or on from this which it an at had have "
    "has his he her she they their but if no also than there been would may can could who when these such "
    "while including both each its rather whether any all more most only so"
).split()
WORD_FEATURES = [f"word:{w}" for w in COMMON_WORDS]
FEATURES = SIGNALS + WORD_FEATURES


def find_markers(text: str) -> List[Dict]:
    hits = []
    for pattern, weight, name in MARKERS:
        for m in pattern.finditer(text):
            hits.append({"text": m.group(0), "name": name, "weight": weight, "start": m.start()})
    return sorted(hits, key=lambda h: h["start"])


def _windows(items: List[str], size: int) -> List[List[str]]:
    if len(items) <= size:
        return [items]
    return [items[i : i + size] for i in range(0, len(items) - size + 1, max(1, size // 5))]


def common_word_features(ws: List[str]) -> Dict[str, float]:
    counts = Counter(w.lower() for w in ws)
    # The square root keeps very frequent words like "the" from dominating.
    return {f"word:{w}": sqrt(100.0 * counts[w] / max(1, len(ws))) for w in COMMON_WORDS}


def stylometric_features(text: str) -> Dict[str, float]:
    ws = words(text)
    sentences = split_sentences(text)
    lengths = [n for n in (len(words(s)) for s in sentences) if n]
    if not ws or not lengths:
        return {name: 0.0 for name in FEATURES}

    n = len(lengths)
    # Fixed windows keep these two independent of text length.
    variety = mean(len(set(w)) / len(w) for w in _windows(ws, 50))
    repeats = []
    for window in _windows(ws, 80):
        bigrams = list(zip(window, window[1:]))
        repeats.append(1 - len(set(bigrams)) / len(bigrams) if bigrams else 0.0)

    per_100 = 100.0 / len(ws)
    return {
        "lexical_variety": variety,
        "bigram_repeat": mean(repeats),
        "sentence_cv": pstdev(lengths) / mean(lengths) if n > 1 else 0.0,
        "sentence_len": mean(lengths),
        "word_len": mean(len(w) for w in ws),
        "marker_density": per_100 * sum(h["weight"] for h in find_markers(text)),
        "triad_density": len(RE_TRIAD.findall(text)) / n,
        "participle_tail": len(RE_PARTICIPLE_TAIL.findall(text)) / n,
        "passive_density": len(RE_PASSIVE.findall(text)) / n,
        "comma_rate": per_100 * text.count(","),
        "semicolon_rate": per_100 * text.count(";"),
        "ing_rate": per_100 * sum(w.lower().endswith("ing") for w in ws),
        "ly_rate": per_100 * sum(w.lower().endswith("ly") for w in ws),
        "abstract_noun_rate": per_100 * sum(w.lower().endswith(("tion", "ment", "ness", "ity")) for w in ws),
        **common_word_features(ws),
    }
