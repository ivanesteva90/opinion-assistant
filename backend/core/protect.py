"""Swaps fragments that must survive word for word for tokens such as [[P0]]."""
import re
from typing import Dict, Tuple

# One pattern, one pass: a protected fragment can never end up inside another.
RE_PROTECTED = re.compile(
    r"```[\s\S]*?```"
    r"|“[^”\n]{1,400}”|\"[^\"\n]{1,400}\""  # double quotes only; an apostrophe is not a quote
    r"|https?://[^\s)>\]]+"
    r"|\b[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}\b"
    r"|\b(?:ICD|CPT)(?:-\d+)?[-\s:]*[A-Z]?\d[\w.]*"
    r"|\b\d+\s+(?:U\.S\.C\.|C\.F\.R\.)[\s§]*[\d.]+(?:\([a-z0-9]+\))*"
    # Legal standards of proof have to be quoted exactly.
    r"|\b(?:at least as likely as not|less likely than not|more likely than not|as likely as not)\b(?:\s*\([^)\n]{1,40}\))?"
    r"|\bclear and unmistakable(?: evidence| error)?\b",
    re.IGNORECASE,
)
RE_TOKEN = re.compile(r"\[\[P\d+\]\]")


def protect(text: str) -> Tuple[str, Dict[str, str]]:
    mapping: Dict[str, str] = {}

    def swap(m: re.Match) -> str:
        token = f"[[P{len(mapping)}]]"
        mapping[token] = m.group(0)
        return token

    return RE_PROTECTED.sub(swap, text), mapping


def unprotect(text: str, mapping: Dict[str, str]) -> str:
    return RE_TOKEN.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)
