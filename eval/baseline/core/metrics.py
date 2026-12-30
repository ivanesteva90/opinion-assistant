import re
from typing import Dict, List, Set

ABSOLUTES = ["always", "never", "every", "all", "only", "must", "undoubtedly", "unquestionably"]

STOPWORDS: Set[str] = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "he",
    "in",
    "is",
    "it",
    "its",
    "of",
    "on",
    "that",
    "the",
    "to",
    "was",
    "were",
    "will",
    "with",
    "this",
    "these",
    "those",
    "or",
    "but",
    "if",
    "then",
    "than",
    "their",
    "there",
    "which",
    "who",
    "whom",
    "what",
    "when",
    "where",
    "why",
    "how",
    "can",
    "could",
    "may",
    "might",
    "should",
    "would",
    "do",
    "does",
    "did",
    "have",
    "had",
    "having",
    "been",
    "being",
}

RE_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")
RE_NUMBER = re.compile(r"\b(?:\$?\d{1,3}(?:,\d{3})*(?:\.\d+)?%?|\d+(?:\.\d+)?%?)\b")
RE_DATE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|(?:19|20)\d{2})\b")
RE_UNIT = re.compile(r"\b(?:mg|mcg|kg|lbs|cm|mm|ml|l|mmhg|bpm|icp|hr|min|days?|weeks?|months?|years?)\b", re.IGNORECASE)
RE_ACRONYM = re.compile(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)?\b")
RE_CODE = re.compile(r"\b(?:ICD|CPT)[-\s]?\d+[A-Za-z0-9.-]*\b", re.IGNORECASE)
RE_QUOTED = re.compile(r"“[^”]+”|\"[^\"]+\"")


def paragraph_count(s: str) -> int:
    parts = [p for p in re.split(r"\n\s*\n", s.strip()) if p.strip()]
    return max(1, len(parts))


def sentence_spans(s: str) -> List[str]:
    spans = re.findall(r"[^.!?]+[.!?]+", s.strip())
    return spans if spans else [s.strip()]


def sentence_count(s: str) -> int:
    return len(sentence_spans(s))


def sentence_len_variance(s: str) -> float:
    lens = [len(x.strip()) for x in sentence_spans(s)]
    if len(lens) <= 1:
        return 0.0
    mean = sum(lens) / len(lens)
    var = sum((x - mean) ** 2 for x in lens) / (len(lens) - 1)
    return float(var)


def new_absolutes(inp: str, out: str) -> List[str]:
    inp_l = inp.lower()
    out_l = out.lower()
    new_hits: List[str] = []
    for w in ABSOLUTES:
        pat = re.compile(rf"\b{re.escape(w)}\b")
        in_inp = bool(pat.search(inp_l))
        in_out = bool(pat.search(out_l))
        if not in_out or in_inp:
            continue

        # "not only ... but also ..." is a coordination pattern, not a certainty claim.
        if w == "only" and re.search(r"\bnot\s+only\b", out_l):
            continue

        new_hits.append(w)
    return new_hits


def placeholders_missing(out: str, mapping: Dict[str, str]) -> List[str]:
    return [tok for tok in mapping.keys() if tok not in out]


def _normalize_token(token: str) -> str:
    return token.strip().lower()


def _tokenize_words(text: str) -> List[str]:
    return [_normalize_token(t) for t in RE_WORD.findall(text)]


def content_words(text: str, min_len: int = 4) -> Set[str]:
    words = _tokenize_words(text)
    return {w for w in words if len(w) >= min_len and w not in STOPWORDS}


def extract_factual_anchors(text: str) -> Set[str]:
    anchors: Set[str] = set()

    for m in RE_NUMBER.findall(text):
        anchors.add(m.lower())
    for m in RE_DATE.findall(text):
        anchors.add(m.lower())
    for m in RE_UNIT.findall(text):
        anchors.add(m.lower())
    for m in RE_ACRONYM.findall(text):
        anchors.add(m.lower())
    for m in RE_CODE.findall(text):
        anchors.add(m.lower())
    for m in RE_QUOTED.findall(text):
        anchors.add(m.strip().lower())

    return anchors


def missing_anchors(inp: str, out: str) -> List[str]:
    in_anchors = extract_factual_anchors(inp)
    if not in_anchors:
        return []
    out_anchors = extract_factual_anchors(out)
    missing = sorted(anchor for anchor in in_anchors if anchor not in out_anchors)
    return missing


def anchor_recall(inp: str, out: str) -> float:
    in_anchors = extract_factual_anchors(inp)
    if not in_anchors:
        return 1.0
    out_anchors = extract_factual_anchors(out)
    kept = sum(1 for anchor in in_anchors if anchor in out_anchors)
    return kept / max(1, len(in_anchors))


def content_recall(inp: str, out: str) -> float:
    in_content = content_words(inp)
    if not in_content:
        return 1.0
    out_content = content_words(out)
    kept = sum(1 for token in in_content if token in out_content)
    return kept / max(1, len(in_content))


def transition_count(text: str) -> int:
    transitions = [
        "furthermore",
        "moreover",
        "additionally",
        "therefore",
        "thus",
        "in conclusion",
        "overall",
        "it is important to note",
        "it is worth noting",
    ]
    lower = text.lower()
    return sum(1 for t in transitions if t in lower)
