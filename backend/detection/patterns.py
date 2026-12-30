"""Writing patterns: how small words, endings and punctuation follow each other.

Topic words are reduced to their ending ("vaccination" becomes "~tion") and numbers and
parentheses are dropped, so the detector learns how a text is written, not what it is about.
"""
import re
from collections import Counter
from math import sqrt
from typing import Dict, List

PREFIX = "pat:"

SMALL_WORDS = frozenset(
    """the of and to a an in that is was for with as by not be are were or on from this which it at had have has his he
    him her she they them their its but if no nor also than then there would may might can could should will shall must
    who whom whose what when where while these those such including both each either neither rather whether any all more
    most less least only so very too just even still yet however although though because since until unless after before
    during between among within without through over under above below about against into onto upon per via do does did
    been being i we our us you your my me own same other another some many much few several one two first second here now
    ever never always often sometimes generally further furthermore moreover additionally thus therefore hence indeed
    again once out up down off""".split()
)
ENDINGS = ("tion", "sion", "ment", "ness", "ity", "ing", "ed", "ly", "al", "ive", "ic", "ous", "ence", "ance", "s")
RE_TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?|[.,;:!?]")


def _shape(token: str) -> str:
    if token in ".!?":
        return "."
    if token in ",;:" or token in SMALL_WORDS:
        return token
    return "~" + next((e for e in ENDINGS if len(token) > len(e) + 2 and token.endswith(e)), "")


def pattern_features(text: str) -> Dict[str, float]:
    """Rate of every run of one to three tokens. Patterns that do not appear are left out (they count as 0)."""
    # Digits go first: "38.5" would otherwise leave a stray full stop behind.
    clean = re.sub(r"\d[\d.,]*\d|\d", " ", (text or "").lower().replace("’", "'"))
    tokens: List[str] = [_shape(t) for t in RE_TOKEN.findall(clean)]
    if not tokens:
        return {}
    counts = Counter(" ".join(tokens[i : i + n]) for n in (1, 2, 3) for i in range(len(tokens) - n + 1))
    return {PREFIX + k: sqrt(100.0 * v / len(tokens)) for k, v in counts.items()}
