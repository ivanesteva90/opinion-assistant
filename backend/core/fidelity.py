"""Fact checks. A rewrite either passes or is rejected; being similar earns no points."""
import re
from collections import Counter
from typing import List

from .protect import RE_TOKEN

RE_NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
RE_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]+(?:-[A-Z0-9]+)*\b")
RE_NEGATION = re.compile(
    r"\b(?:no|not|never|none|nor|neither|without|cannot|absent|absence|den(?:y|ies|ied)|negative|lacks?|lacked|fail(?:s|ed)?|unlikely)\b|n['’]t\b",
    re.IGNORECASE,
)
RE_TENTATIVE = re.compile(
    r"\b(?:may|might|could|can|likely|possibl[ey]|probabl[ey]|suggest\w*|appear\w*|seem\w*|potential\w*|perhaps|tend\w*|often|sometimes|usually|unclear)\b",
    re.IGNORECASE,
)
RE_ABSOLUTE = re.compile(r"\b(?:always|never|proven|certainly|definitely|guarantee\w*|undoubtedly)\b", re.IGNORECASE)
# Words that can decide a claim or a diagnosis: none may be lost or added.
RE_CRITICAL = re.compile(
    r"\b(?:(?:dis)?honorabl[ey]|left|right|bilateral(?:ly)?|unilateral(?:ly)?|mild(?:ly)?|moderate(?:ly)?|severe(?:ly)?|acute(?:ly)?|chronic(?:ally)?"
    r"|permanent(?:ly)?|temporar(?:y|ily)|total(?:ly)?|partial(?:ly)?|at least as likely as not|(?:more|less) likely than not|service[- ]connected|nonservice[- ]connected"
    r"|preponderance|more (?:nearly|closely) approximates?|reasonable doubt|equipoise|significant(?:ly)?|marked(?:ly)?|generally|consistently|substantial(?:ly)?)\b",
    re.IGNORECASE,
)
RE_NAME = re.compile(r"(?<=[a-z,;] )[A-Z][a-z]{2,}\b")


def _set(pattern: re.Pattern, text: str) -> set:
    return set(pattern.findall(text))


def _critical(text: str) -> set:
    """Lower-cased, with "severely" counted as "severe" and hyphens ignored."""
    irregular = {"honorably": "honorable", "dishonorably": "dishonorable", "chronically": "chronic", "temporarily": "temporary",
                 "more nearly approximates": "more nearly approximate", "more closely approximates": "more closely approximate"}
    found = (" ".join(re.split(r"[-\s]+", w.lower())) for w in _set(RE_CRITICAL, text))
    return {irregular.get(w) or (w[:-2] if w.endswith("ly") and " " not in w else w) for w in found}


def check(original: str, rewrite: str, min_ratio: float = 0.6, max_ratio: float = 1.45) -> List[str]:
    """Both texts still carry their [[P0]] tokens. Returns the problems found."""
    problems: List[str] = []
    if Counter(RE_TOKEN.findall(original)) != Counter(RE_TOKEN.findall(rewrite)):
        problems.append("a protected token such as [[P0]] was lost, repeated or altered")

    a, b = RE_TOKEN.sub("", original), RE_TOKEN.sub("", rewrite)
    ratio = len(b.split()) / max(1, len(a.split()))
    if ratio < min_ratio:
        problems.append("the rewrite is too short and probably dropped content")
    if ratio > max_ratio:
        problems.append("the rewrite is too long")

    numbers_a, numbers_b = _set(RE_NUMBER, a), _set(RE_NUMBER, b)
    if numbers_a - numbers_b:
        problems.append("missing numbers: " + ", ".join(sorted(numbers_a - numbers_b)))
    if numbers_b - numbers_a:
        problems.append("numbers that are not in the original: " + ", ".join(sorted(numbers_b - numbers_a)))

    acronyms = _set(RE_ACRONYM, a) - _set(RE_ACRONYM, b)
    if acronyms:
        problems.append("missing acronyms: " + ", ".join(sorted(acronyms)))
    names = {n for n in _set(RE_NAME, a) if n.lower() not in b.lower()}
    if names:
        problems.append("missing names: " + ", ".join(sorted(names)))

    if RE_NEGATION.search(a) and not RE_NEGATION.search(b):
        problems.append("a negative statement was lost")
    if RE_TENTATIVE.search(a) and not RE_TENTATIVE.search(b):
        problems.append("tentative wording (may, likely, suggests) was lost")
    critical_a, critical_b = _critical(a), _critical(b)
    if critical_a - critical_b:
        problems.append("missing words that must stay: " + ", ".join(sorted(critical_a - critical_b)))
    if critical_b - critical_a:
        problems.append("words that are not in the original: " + ", ".join(sorted(critical_b - critical_a)))
    absolutes = {w.lower() for w in _set(RE_ABSOLUTE, b)} - {w.lower() for w in _set(RE_ABSOLUTE, a)}
    if absolutes:
        problems.append("new absolute claims: " + ", ".join(sorted(absolutes)))
    return problems
