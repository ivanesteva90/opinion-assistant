"""Sentence and word segmentation shared by the detector and the humanizer."""
import re
from typing import List

RE_WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")

# A period after one of these does not end a sentence.
ABBREVIATIONS = {
    "dr", "mr", "mrs", "ms", "prof", "sr", "jr", "st", "vs", "etc", "e.g", "i.e", "al", "fig", "figs",
    "no", "nos", "vol", "approx", "dept", "inc", "ltd", "cf", "ca", "a.m", "p.m", "u.s", "u.k", "rev",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
}
# These may close a sentence when the next word is capitalized.
MAY_END = {"a.m", "p.m", "etc", "al", "u.s", "u.k", "inc", "ltd"}

RE_BOUNDARY = re.compile(r"[.!?]+[\"'”’)\]]*(?=\s|$)")

_ES = {"el", "la", "los", "las", "de", "del", "que", "en", "por", "con", "una", "para", "se", "su", "como", "es", "y"}
_EN = {"the", "of", "and", "to", "in", "is", "that", "for", "with", "was", "are", "as", "by", "this", "be", "it"}


def words(text: str) -> List[str]:
    return [w.lower() for w in RE_WORD.findall(text or "")]


def _is_abbreviation(before: str, after: str) -> bool:
    tail = re.search(r"([A-Za-z][A-Za-z.]*)$", before)
    if not tail:
        return False
    token = tail.group(1).lower().rstrip(".")
    starts_upper = bool(re.match(r"\s+[\"'“(]?[A-Z]", after))
    if token in MAY_END:
        return not starts_upper
    if token in ABBREVIATIONS:
        # "no" is also a plain word: only an abbreviation in front of a number.
        return token not in {"no", "nos"} or bool(re.match(r"\s+\d", after))
    # A single capital letter is an initial ("J. Smith").
    return len(token) == 1 and tail.group(1).isupper()


def split_sentences(text: str) -> List[str]:
    out: List[str] = []
    for block in re.split(r"\n+", text or ""):
        start = 0
        for m in RE_BOUNDARY.finditer(block):
            if m.group(0)[0] == "." and _is_abbreviation(block[start : m.start()], block[m.end() :]):
                continue
            piece = block[start : m.end()].strip()
            if piece:
                out.append(piece)
            start = m.end()
        rest = block[start:].strip()
        if rest:
            out.append(rest)
    return out


def split_paragraphs(text: str) -> List[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", (text or "").strip()) if p.strip()]


def is_probably_english(text: str) -> bool:
    ws = words(text)
    es = sum(w in _ES for w in ws)
    en = sum(w in _EN for w in ws)
    return en >= es
