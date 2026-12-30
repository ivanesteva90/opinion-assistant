import json
import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from statistics import pstdev
from typing import Any, Dict, List, Optional, Set, Tuple


AI_TRANSITIONS: Set[str] = {
    "furthermore",
    "moreover",
    "additionally",
    "therefore",
    "thus",
    "hence",
    "in conclusion",
    "overall",
    "ultimately",
    "notably",
    "consequently",
}

AI_TEMPLATE_PHRASES: Set[str] = {
    "it is important to note",
    "it is worth noting",
    "plays a key role",
    "is essential for",
    "in order to",
    "with regard to",
    "can be defined as",
    "in today's world",
    "comprehensive approach",
    "at the end of the day",
    # Common formulaic patterns frequently highlighted by commercial detectors.
    "characterized by",
    "such as",
    "to maximize",
    "and minimize",
    "is key for",
    "following these instructions",
    "remain upright",
    "on an empty stomach",
    "full glass of water",
    "promoting better",
}

AI_HEDGES: Set[str] = {
    "likely",
    "appears",
    "seems",
    "arguably",
    "potentially",
    "possibly",
    "suggests",
    "may",
    "could",
}

HUMAN_MARKERS: Set[str] = {
    "i",
    "we",
    "my",
    "our",
    "honestly",
    "frankly",
    "personally",
    "i think",
    "i feel",
}

CONTRACTIONS: Set[str] = {
    "can't",
    "won't",
    "don't",
    "didn't",
    "it's",
    "that's",
    "there's",
    "i'm",
    "we're",
    "they're",
    "isn't",
    "aren't",
    "wasn't",
    "weren't",
}

DISFLUENCIES: Set[str] = {"uh", "um", "kinda", "sorta", "you know", "i mean"}

MEDICAL_TERMS: Set[str] = {
    "craniotomy",
    "intracranial",
    "hematoma",
    "aneurysm",
    "neurologic",
    "diagnosis",
    "clinical",
    "nursing",
    "therapy",
    "mri",
    "x-ray",
    "dbq",
    "veteran",
    "lumbar",
    "cervical",
    "blood",
    "pressure",
    "sepsis",
    "edema",
    "hypoxia",
    "symptom",
    "patient",
}

LEGAL_TERMS: Set[str] = {
    "at least as likely as not",
    "less likely than not",
    "clear and unmistakable",
    "nexus",
    "service connection",
    "aggravation",
    "evidence",
    "opinion",
}

ACADEMIC_TERMS: Set[str] = {
    "methodology",
    "hypothesis",
    "findings",
    "analysis",
    "literature",
    "dataset",
    "conclusion",
    "objective",
    "experimental",
}

RE_WORD = re.compile(r"[A-Za-z0-9']+")
RE_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
RE_NUMERIC = re.compile(r"\b\d+(?:\.\d+)?%?\b")
RE_UNIT = re.compile(
    r"\b(?:mg|mcg|kg|lbs|cm|mm|ml|l|mmhg|bpm|icp|hr|min|days?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)
RE_ACRONYM = re.compile(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)?\b")
RE_PASSIVE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+\w+(?:ed|en)\b", re.IGNORECASE)
RE_CITATION = re.compile(r"\[[0-9]{1,3}\]|\bet al\.\b|doi:|pmid", re.IGNORECASE)
RE_BULLETS = re.compile(r"(?:^|\n)\s*(?:[-*]|\d+\.)\s+")

MIN_ANALYSIS_WORDS = 80
RECOMMENDED_WORDS = 80

DEFAULT_LABEL_THRESHOLDS: Dict[str, float] = {
    "ai_refined_min": 80.0,
    "ai_generated_min": 62.0,
    "human_refined_min": 40.0,
    "refined_signal_min": 0.46,
    "low_band_min": 28.0,
    "low_band_refined_min": 0.65,
    "ai_refined_signal_min": 0.52,
    "refined_style_min": 0.0,
    "refine_scale": 1.0,
    "low_style_score_cap": -1.0,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _safe_div(num: float, den: float) -> float:
    return 0.0 if den <= 0 else num / den


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _to_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _calibration_file() -> Path:
    env_path = os.getenv("DETECTOR_CALIBRATION_FILE", "").strip()
    if env_path:
        return Path(env_path)
    return Path(__file__).with_name("detector_calibration.json")


@lru_cache(maxsize=1)
def _load_calibration() -> Optional[Dict[str, Any]]:
    if os.getenv("DETECTOR_ENABLE_CALIBRATION", "0").strip() != "1":
        return None
    if os.getenv("DETECTOR_DISABLE_CALIBRATION", "0").strip() == "1":
        return None
    path = _calibration_file()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    points = data.get("score_map")
    if not isinstance(points, list) or len(points) < 2:
        return None
    return data


def _apply_score_calibration(raw_score: float, calibration: Optional[Dict[str, Any]]) -> float:
    if not calibration:
        return raw_score

    points_raw = calibration.get("score_map")
    if not isinstance(points_raw, list) or len(points_raw) < 2:
        return raw_score

    points: List[Tuple[float, float]] = []
    for row in points_raw:
        if not isinstance(row, dict):
            continue
        x = _to_float(row.get("raw"), -1.0)
        y = _to_float(row.get("cal"), -1.0)
        if x < 0.0:
            continue
        points.append((x, _clamp(y, 0.0, 100.0)))

    if len(points) < 2:
        return raw_score

    points.sort(key=lambda t: t[0])
    x = _clamp(raw_score, 0.0, 100.0)

    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]

    for i in range(len(points) - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        if x0 <= x <= x1:
            if abs(x1 - x0) < 1e-9:
                return y1
            ratio = (x - x0) / (x1 - x0)
            return y0 + ratio * (y1 - y0)

    return raw_score


def _get_label_thresholds(calibration: Optional[Dict[str, Any]]) -> Dict[str, float]:
    out = dict(DEFAULT_LABEL_THRESHOLDS)
    if not calibration:
        return out
    raw = calibration.get("label_thresholds")
    if not isinstance(raw, dict):
        return out
    for key, default in DEFAULT_LABEL_THRESHOLDS.items():
        out[key] = _to_float(raw.get(key), default)
    return out


def _words(text: str) -> List[str]:
    return [w.lower() for w in RE_WORD.findall(text)]


def _split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _count_markers(text_l: str, markers: Set[str]) -> int:
    return sum(1 for marker in markers if marker in text_l)


def _count_word_markers(text_l: str, markers: Set[str]) -> int:
    hits = 0
    for marker in markers:
        if " " in marker:
            if marker in text_l:
                hits += 1
        else:
            if re.search(rf"\b{re.escape(marker)}\b", text_l):
                hits += 1
    return hits


def _starter_repetition(sentences: List[str]) -> float:
    starters: List[str] = []
    for sentence in sentences:
        words = _words(sentence)
        if words:
            starters.append(" ".join(words[:2]))
    if len(starters) <= 1:
        return 0.0
    return _safe_div(len(starters) - len(set(starters)), len(starters) - 1)


def _ngram_repetition(words: List[str], n: int) -> float:
    if len(words) <= n:
        return 0.0
    ngrams = [tuple(words[i : i + n]) for i in range(len(words) - n + 1)]
    counts = Counter(ngrams)
    repeated = sum(c - 1 for c in counts.values() if c > 1)
    return _safe_div(repeated, len(ngrams))


def _sentence_entropy(lengths: List[int]) -> float:
    if not lengths:
        return 0.0
    bins = [0, 8, 12, 16, 22, 30, 42, 1000]
    bucket_counts = [0] * (len(bins) - 1)
    for length in lengths:
        for i in range(len(bins) - 1):
            if bins[i] <= length < bins[i + 1]:
                bucket_counts[i] += 1
                break
    total = sum(bucket_counts)
    if total <= 0:
        return 0.0
    entropy = 0.0
    for count in bucket_counts:
        if count <= 0:
            continue
        p = count / total
        entropy -= p * math.log2(p)
    return entropy


def _detect_domain(text: str, words: List[str], sentences: List[str]) -> str:
    text_l = text.lower()
    med = _count_markers(text_l, MEDICAL_TERMS)
    legal = _count_markers(text_l, LEGAL_TERMS)
    academic = _count_markers(text_l, ACADEMIC_TERMS)
    acronym_hits = len(RE_ACRONYM.findall(text))
    unit_hits = len(RE_UNIT.findall(text))
    citation_hits = len(RE_CITATION.findall(text))
    human_hits = _count_word_markers(text_l, HUMAN_MARKERS) + _count_markers(text_l, CONTRACTIONS)

    if med + legal + (1 if acronym_hits >= 2 else 0) + (1 if unit_hits >= 2 else 0) >= 3:
        return "medical-legal"
    if med + (1 if unit_hits >= 2 else 0) >= 3:
        return "medical"
    if legal >= 2:
        return "legal"
    if academic + citation_hits >= 2:
        return "academic"
    if human_hits >= 3 and len(sentences) <= 6:
        return "casual"
    if len(words) >= 120:
        return "professional"
    return "general"


def _global_features(text: str, domain: str) -> Dict[str, float]:
    words = _words(text)
    sentences = _split_sentences(text)
    if not words or not sentences:
        return {}

    lengths = [len(_words(s)) for s in sentences]
    avg_len = _safe_div(sum(lengths), len(lengths))
    burst = pstdev(lengths) if len(lengths) > 1 else 0.0
    cv = _safe_div(burst, avg_len)
    entropy = _sentence_entropy(lengths)

    wc = Counter(words)
    unique = len(wc)
    hapax = sum(1 for _, c in wc.items() if c == 1)

    text_l = text.lower()
    transition_hits = _count_markers(text_l, AI_TRANSITIONS)
    template_hits = _count_markers(text_l, AI_TEMPLATE_PHRASES)
    hedge_hits = _count_word_markers(text_l, AI_HEDGES)
    human_hits = _count_word_markers(text_l, HUMAN_MARKERS) + _count_markers(text_l, CONTRACTIONS) + _count_markers(
        text_l, DISFLUENCIES
    )
    passive_hits = len(RE_PASSIVE.findall(text))
    bullet_hits = len(RE_BULLETS.findall(text))

    year_hits = len(RE_YEAR.findall(text))
    num_hits = len(RE_NUMERIC.findall(text))
    unit_hits = len(RE_UNIT.findall(text))
    acronym_hits = len(RE_ACRONYM.findall(text))
    citation_hits = len(RE_CITATION.findall(text))

    evidence_hits = year_hits + unit_hits + acronym_hits + citation_hits + max(0, num_hits - year_hits)

    rep_word = _safe_div(len(words) - unique, len(words))
    rep_bigram = _ngram_repetition(words, 2)
    rep_trigram = _ngram_repetition(words, 3)
    opener_rep = _starter_repetition(sentences)
    punctuation_density = _safe_div(text.count(",") + text.count(";") + text.count(":"), len(sentences))

    return {
        "word_count": float(len(words)),
        "sentence_count": float(len(sentences)),
        "avg_sent_len": round(avg_len, 2),
        "burstiness": round(burst, 3),
        "sentence_cv": round(cv, 3),
        "sentence_entropy": round(entropy, 3),
        "ttr": round(_safe_div(unique, len(words)), 3),
        "hapax_ratio": round(_safe_div(hapax, len(words)), 3),
        "repetition_ratio": round(rep_word, 3),
        "bigram_repeat_ratio": round(rep_bigram, 3),
        "trigram_repeat_ratio": round(rep_trigram, 3),
        "opener_repeat_ratio": round(opener_rep, 3),
        "transition_density": round(_safe_div(transition_hits, len(sentences)), 3),
        "template_density": round(_safe_div(template_hits, len(sentences)), 3),
        "hedge_density": round(_safe_div(hedge_hits, len(sentences)), 3),
        "human_marker_density": round(_safe_div(human_hits, len(sentences)), 3),
        "evidence_density": round(_safe_div(evidence_hits, len(sentences)), 3),
        "passive_density": round(_safe_div(passive_hits, len(sentences)), 3),
        "bullet_density": round(_safe_div(bullet_hits, len(sentences)), 3),
        "punctuation_density": round(punctuation_density, 3),
        "citation_hits": float(citation_hits),
        "domain": domain,
    }


def _sentence_features(sentence: str, domain: str) -> Dict[str, float]:
    s_l = sentence.lower().strip()
    words = _words(s_l)
    wc = len(words)

    transition_start = sum(1 for marker in AI_TRANSITIONS if s_l.startswith(marker + " "))
    transition_any = _count_markers(s_l, AI_TRANSITIONS)
    template_hits = _count_markers(s_l, AI_TEMPLATE_PHRASES)
    hedge_hits = _count_word_markers(s_l, AI_HEDGES)
    human_hits = _count_word_markers(s_l, HUMAN_MARKERS) + _count_markers(s_l, CONTRACTIONS) + _count_markers(
        s_l, DISFLUENCIES
    )
    passive_hits = len(RE_PASSIVE.findall(sentence))

    evidence_hits = (
        len(RE_YEAR.findall(sentence))
        + len(RE_UNIT.findall(sentence))
        + len(RE_ACRONYM.findall(sentence))
        + len(RE_CITATION.findall(sentence))
        + max(0, len(RE_NUMERIC.findall(sentence)) - len(RE_YEAR.findall(sentence)))
    )

    signal = 0.0
    signal += 0.9 * transition_start
    signal += 0.4 * transition_any
    signal += 0.9 * template_hits
    signal += 0.28 * hedge_hits
    signal += 0.20 if 12 <= wc <= 28 else -0.08
    signal += 0.16 * passive_hits
    signal += 0.15 if sentence.count(",") >= 2 else 0.0

    signal -= 0.62 * human_hits
    signal -= 0.26 * min(4, evidence_hits)

    if domain in {"medical", "medical-legal", "academic", "legal", "professional"}:
        signal -= 0.2
        signal -= 0.06 * min(3, evidence_hits)

    prob = _clamp(_sigmoid(signal), 0.01, 0.99)
    confidence = _clamp(abs(prob - 0.5) * 2.0 + (0.05 * min(3, template_hits + transition_start)), 0.05, 0.99)
    return {
        "probability": prob,
        "confidence": confidence,
        "word_count": float(wc),
        "evidence_hits": float(evidence_hits),
        "human_hits": float(human_hits),
        "template_hits": float(template_hits),
    }


def _aggregate_probability(features: Dict[str, float], sentence_probs: List[float]) -> Tuple[float, float, float]:
    if not features:
        return 0.0, 0.0, 0.0

    domain = str(features.get("domain", "general"))
    cv = float(features["sentence_cv"])
    burst = float(features["burstiness"])
    entropy = float(features["sentence_entropy"])
    ttr = float(features["ttr"])
    rep_word = float(features["repetition_ratio"])
    rep_bigram = float(features["bigram_repeat_ratio"])
    rep_trigram = float(features["trigram_repeat_ratio"])
    opener_rep = float(features["opener_repeat_ratio"])
    transition_density = float(features["transition_density"])
    template_density = float(features["template_density"])
    hedge_density = float(features["hedge_density"])
    passive_density = float(features["passive_density"])
    human_density = float(features["human_marker_density"])
    evidence_density = float(features["evidence_density"])
    bullet_density = float(features["bullet_density"])
    word_count = float(features["word_count"])

    smoothness = _clamp((0.43 - cv) / 0.24, -1.0, 1.0)
    low_burst = _clamp((3.6 - burst) / 2.8, -1.0, 1.0)
    low_entropy = _clamp((2.15 - entropy) / 1.35, -1.0, 1.0)
    lexical_flat = _clamp((0.54 - ttr) / 0.2, -1.0, 1.0)

    ai_signal = 0.0
    ai_signal += 0.92 * smoothness
    ai_signal += 0.70 * low_burst
    ai_signal += 0.62 * low_entropy
    ai_signal += 0.58 * lexical_flat
    ai_signal += 0.98 * transition_density
    ai_signal += 1.18 * template_density
    ai_signal += 0.52 * hedge_density
    ai_signal += 0.55 * rep_word
    ai_signal += 0.70 * rep_bigram
    ai_signal += 0.78 * rep_trigram
    ai_signal += 0.68 * opener_rep
    ai_signal += 0.32 * passive_density
    ai_signal -= 0.18 * bullet_density

    human_signal = 0.0
    human_signal += 1.08 * human_density
    human_signal += 0.96 * evidence_density
    human_signal += 0.25 * bullet_density

    prior = 0.0
    if domain == "medical-legal":
        prior = -0.95
        human_signal += 0.45 * evidence_density
    elif domain == "medical":
        prior = -0.78
        human_signal += 0.35 * evidence_density
    elif domain == "academic":
        prior = -0.38
    elif domain == "legal":
        prior = -0.45
    elif domain == "professional":
        prior = -0.24
    elif domain == "casual":
        prior = -0.12

    sentence_mean = _safe_div(sum(sentence_probs), len(sentence_probs)) if sentence_probs else 0.5
    signal = prior + ai_signal - human_signal + 0.66 * (sentence_mean - 0.5)
    prob = _clamp(_sigmoid(signal), 0.0, 1.0) * 100.0

    # Short texts should stay closer to uncertainty.
    length_weight = _clamp((word_count - 25.0) / 150.0, 0.12, 1.0)
    prob = 50.0 + (prob - 50.0) * (0.45 + 0.55 * length_weight)
    prob = _clamp(prob, 0.0, 100.0)

    ai_norm = _clamp((ai_signal + 1.6) / 4.8, 0.0, 1.0)
    human_norm = _clamp((human_signal + 0.9) / 4.0, 0.0, 1.0)
    return prob, ai_norm, human_norm


def _refinement_strength(ai_prob: float, sentence_probs: List[float], ai_norm: float, human_norm: float) -> float:
    if not sentence_probs:
        return 0.0

    mix_zone = 1.0 - abs(ai_prob - 50.0) / 50.0
    disagreement = _clamp(pstdev(sentence_probs) / 0.24, 0.0, 1.0)
    dual_signal = min(ai_norm, human_norm)
    return _clamp((0.44 * mix_zone) + (0.30 * disagreement) + (0.26 * dual_signal), 0.0, 1.0)


def _label(ai_prob: float, refine_strength: float, thresholds: Optional[Dict[str, float]] = None) -> str:
    t = dict(DEFAULT_LABEL_THRESHOLDS)
    if thresholds:
        for key, value in thresholds.items():
            if key in t:
                t[key] = _to_float(value, t[key])

    if ai_prob >= t["ai_refined_min"] and refine_strength >= t["ai_refined_signal_min"]:
        return "AI-generated & AI-refined"
    if ai_prob >= t["ai_generated_min"]:
        return "AI-generated"
    if ai_prob >= t["human_refined_min"] and refine_strength >= t["refined_signal_min"]:
        return "Human-written & AI-refined"
    if ai_prob >= t["low_band_min"] and refine_strength >= t["low_band_refined_min"]:
        return "Human-written & AI-refined"
    return "Human-written"


def _class_breakdown(ai_prob: float, refine_strength: float) -> Dict[str, int]:
    mix = _clamp(1.0 - abs(ai_prob - 50.0) / 50.0, 0.0, 1.0)
    human_refined = _clamp(refine_strength * 100.0 * mix, 0.0, 100.0)
    ai_generated = _clamp(ai_prob - (0.40 * human_refined), 0.0, 100.0)
    human_written = max(0.0, 100.0 - ai_generated - human_refined)

    total = ai_generated + human_refined + human_written
    if total <= 0:
        return {"ai_generated": 0, "human_ai_refined": 0, "human_written": 100}

    ai_generated = 100.0 * ai_generated / total
    human_refined = 100.0 * human_refined / total
    human_written = 100.0 * human_written / total
    return {
        "ai_generated": int(round(ai_generated)),
        "human_ai_refined": int(round(human_refined)),
        "human_written": int(round(human_written)),
    }


def _confidence(ai_prob: float, sentence_probs: List[float], word_count: float) -> float:
    margin = abs(ai_prob - 50.0) / 50.0
    agreement = 1.0 - _clamp(pstdev(sentence_probs) / 0.28, 0.0, 1.0) if len(sentence_probs) > 1 else 0.5
    length = _clamp((word_count - 20.0) / 160.0, 0.15, 1.0)
    conf = (0.38 * margin) + (0.34 * agreement) + (0.28 * length)
    return _clamp(conf, 0.1, 0.99)


def _confidence_level(confidence: float) -> str:
    if confidence >= 0.67:
        return "high"
    if confidence >= 0.42:
        return "moderate"
    return "low"


def _reasoning(features: Dict[str, float], category: str, ai_prob: float, breakdown: Dict[str, int]) -> str:
    if not features:
        return "Insufficient text for reliable stylometric assessment."

    domain = str(features.get("domain", "general"))
    burst = features.get("burstiness")
    cv = features.get("sentence_cv")
    transition = features.get("transition_density")
    template = features.get("template_density")
    evidence = features.get("evidence_density")

    if category.startswith("AI-generated"):
        return (
            f"AI-leaning structure dominates: low variance (burstiness {burst}, CV {cv}) plus "
            f"templated flow (transition {transition}, template {template}). "
            f"Estimated AI probability is {int(round(ai_prob))}%."
        )
    if category == "Human-written & AI-refined":
        return (
            f"Mixed profile detected: domain evidence is present ({domain}, evidence density {evidence}) "
            f"but part of the style is still polished/templated. "
            f"Breakdown: AI-generated {breakdown['ai_generated']}%, AI-refined {breakdown['human_ai_refined']}%."
        )
    return (
        f"Domain-aware human signals dominate ({domain}) with evidence density {evidence} and "
        f"no strong template concentration. Estimated human-written share is {breakdown['human_written']}%."
    )


def analyze_text(text: str, use_calibration: bool = True) -> Dict:
    words = _words(text or "")
    if not text or len(words) < MIN_ANALYSIS_WORDS:
        return {
            "score": 0,
            "label": "Insufficient Text",
            "category": "Insufficient Text",
            "reasoning": (
                f"Please provide at least {MIN_ANALYSIS_WORDS} words for basic analysis. "
                f"For more stable results, use {RECOMMENDED_WORDS}+ words."
            ),
            "sentences": [],
            "contributors": [],
            "signals": {},
            "confidence": 0.0,
            "confidence_level": "low",
            "classes": {"ai_generated": 0, "human_ai_refined": 0, "human_written": 0},
            "warnings": [f"Text too short. Recommended length is {RECOMMENDED_WORDS}+ words."],
        }

    sentences = _split_sentences(text)
    domain = _detect_domain(text, words, sentences)
    sentence_rows: List[Dict] = []
    contributors: List[Dict] = []
    sentence_probs: List[float] = []

    for sentence in sentences:
        feats = _sentence_features(sentence, domain)
        prob = feats["probability"]
        conf = feats["confidence"]
        sentence_probs.append(prob)
        is_ai = prob >= 0.60

        sentence_rows.append(
            {
                "text": sentence,
                "is_ai": is_ai,
                "confidence": round(conf, 3),
                "label": "AI-leaning" if is_ai else "Human-leaning",
                "ai_probability": round(prob * 100.0, 1),
            }
        )

        if is_ai:
            impact = "High" if conf >= 0.72 else "Medium" if conf >= 0.45 else "Low"
            contributors.append({"text": sentence, "score": round(prob * 100.0, 1), "impact": impact})

    contributors.sort(key=lambda x: x["score"], reverse=True)
    contributors = contributors[:5]

    global_features = _global_features(text, domain)
    ai_prob, ai_norm, human_norm = _aggregate_probability(global_features, sentence_probs)

    # Reduce false positives for factual, instructional prose that has
    # low template/transition density but still looks stylistically uniform.
    style_density = float(global_features.get("template_density", 0.0)) + float(
        global_features.get("transition_density", 0.0)
    ) + (0.5 * float(global_features.get("opener_repeat_ratio", 0.0)))
    evidence_density = float(global_features.get("evidence_density", 0.0))
    passive_density = float(global_features.get("passive_density", 0.0))
    ttr = float(global_features.get("ttr", 0.0))
    rep_bigram = float(global_features.get("bigram_repeat_ratio", 0.0))
    rep_trigram = float(global_features.get("trigram_repeat_ratio", 0.0))

    informational_profile = (
        style_density <= 0.04
        and evidence_density >= 0.16
        and passive_density >= 0.22
        and ttr >= 0.70
        and rep_bigram <= 0.03
        and rep_trigram <= 0.015
    )
    if informational_profile:
        bonus = 12.0
        bonus += 22.0 * max(0.0, evidence_density - 0.16)
        bonus += 10.0 * max(0.0, passive_density - 0.22)
        bonus += 8.0 * max(0.0, ttr - 0.70)
        ai_prob = _clamp(ai_prob - _clamp(bonus, 10.0, 24.0), 0.0, 100.0)

    # Optional strict mode to align closer to QuillBot-like phraseology sensitivity.
    mimic_mode = os.getenv("DETECTOR_MIMIC_MODE", "balanced").strip().lower()
    if mimic_mode == "quillbot_strict":
        style_strength = style_density + (0.2 * float(global_features.get("hedge_density", 0.0)))
        if style_strength >= 0.75 and ttr >= 0.72:
            boost = 8.0
            boost += 10.0 * min(1.4, (style_strength - 0.75))
            boost += 6.0 * min(0.3, max(0.0, ttr - 0.72))
            ai_prob = _clamp(ai_prob + boost, 0.0, 100.0)

    raw_ai_prob = ai_prob
    warnings: List[str] = []
    word_count = len(words)

    calibration = _load_calibration() if use_calibration else None
    thresholds = _get_label_thresholds(calibration)
    ai_prob = _apply_score_calibration(ai_prob, calibration)

    refine_strength = _refinement_strength(ai_prob, sentence_probs, ai_norm, human_norm)

    if style_density < thresholds["refined_style_min"]:
        refine_strength *= thresholds["refine_scale"]

    if style_density < thresholds["refined_style_min"] and thresholds["low_style_score_cap"] >= 0.0:
        ai_prob = min(ai_prob, thresholds["low_style_score_cap"])

    ai_prob = _clamp(ai_prob, 0.0, 100.0)
    refine_strength = _clamp(refine_strength, 0.0, 1.0)

    category = _label(ai_prob, refine_strength, thresholds)
    classes = _class_breakdown(ai_prob, refine_strength)
    confidence = _confidence(ai_prob, sentence_probs, float(global_features.get("word_count", 0.0)))
    # Keep an ambiguity fallback, but avoid flipping obviously templated AI-like text to human.
    if (
        46.0 <= ai_prob <= 54.0
        and confidence < 0.32
        and style_density < 0.16
        and refine_strength < 0.62
    ):
        category = "Human-written"

    confidence_level = _confidence_level(confidence)
    reasoning = _reasoning(global_features, category, ai_prob, classes)

    signals = {
        **global_features,
        "raw_score": round(raw_ai_prob, 3),
        "calibrated_score": round(ai_prob, 3),
        "refinement_strength": round(refine_strength, 3),
    }

    return {
        "score": int(round(ai_prob)),
        "label": category,
        "category": category,
        "reasoning": reasoning,
        "sentences": sentence_rows,
        "contributors": contributors,
        "signals": signals,
        "confidence": round(confidence, 3),
        "confidence_level": confidence_level,
        "classes": classes,
        "warnings": warnings,
    }
