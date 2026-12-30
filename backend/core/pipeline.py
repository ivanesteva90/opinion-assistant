"""Humanizer: diagnose, rewrite block by block, verify with the detector."""
import difflib
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

from ..config import prompts as P
from ..detection.ensemble import analyze, passage_score
from ..detection.segment import is_probably_english, split_paragraphs, split_sentences, words
from .fidelity import check
from .llm_client import CHECK_MODEL, REWRITE_MODEL, complete, complete_json
from .models import HumanizeReq, HumanizeRes
from .protect import RE_TOKEN, protect, unprotect

BLOCK_WORDS = 100
VERSIONS = 3  # rewrites of each block to choose from
TARGET = 35  # below this the detector reads the text as human
MAX_ITERATIONS = 2
MAX_SPANS = 8  # sentences rewritten per verification pass
ATTEMPTS = 3
WORKERS = 4

Event = Dict[str, Any]

EXAMPLES = json.loads((Path(__file__).parent.parent / "config" / "examples.json").read_text(encoding="utf-8"))
RE_LEGAL = re.compile(r"\b(?:veterans?|service[- ]connect\w*|claimant|rating decision|as likely as not|nexus opinion)\b", re.IGNORECASE)


class UnsupportedText(ValueError):
    """The text cannot be handled, for a reason the user can act on."""


def split_blocks(paragraph: str) -> List[str]:
    """Groups sentences into blocks of about BLOCK_WORDS, without a tiny leftover."""
    sentences = split_sentences(paragraph)
    total = sum(len(words(s)) for s in sentences)
    size = total / max(1, round(total / BLOCK_WORDS))
    blocks: List[List[str]] = [[]]
    count = 0
    for s in sentences:
        if blocks[-1] and count >= size - 10:
            blocks.append([])
            count = 0
        blocks[-1].append(s)
        count += len(words(s))
    return [" ".join(b) for b in blocks if b]


def _findings(block: str, report: Dict[str, Any]) -> str:
    seen = [m["text"] for m in report["markers"] if m["text"] in block]
    return ", ".join(f'"{t}"' for t in dict.fromkeys(seen))


def _meaning_problems(original: str, rewrite: str) -> List[str]:
    data = complete_json(P.CHECK_MEANING, f"ORIGINAL:\n{original}\n\nREWRITE:\n{rewrite}", CHECK_MODEL, 0)
    found = data.get("differences")
    if not isinstance(found, list):
        return ["the fact check gave no usable answer"]
    return [
        f"\"{d.get('original')}\" became \"{d.get('rewrite')}\" ({d.get('why')})"
        for d in found
        if isinstance(d, dict) and d.get("material") is True
    ][:5]


def _style(preset: str) -> Dict[str, str]:
    return {k: P.PRESETS[preset][k] for k in ("voice", "style")}


def _examples(block: str, preset: str, seed: str) -> str:
    """Human passages to imitate, only for the presets that write like professionals."""
    if P.PRESETS[preset]["style"] != P.PROFESSIONAL_STYLE:
        return ""
    pool = EXAMPLES["medical-legal" if RE_LEGAL.search(block) else "medical"]
    picked = random.Random(seed).sample(pool, 3)
    return P.EXAMPLES_NOTE.format(examples="\n\n".join(p["text"] for p in picked))


def rewrite_block(block: str, preset: str, findings: str) -> Tuple[str, bool]:
    """Returns the text and whether it was rewritten. Works on protected text."""
    if len(words(RE_TOKEN.sub("", block))) < 4:
        return block, True
    base = P.DIAGNOSIS_NOTE.format(findings=findings) if findings else ""
    notes = base
    for attempt in range(ATTEMPTS):
        systems = [
            P.REWRITE_BLOCK.format(
                **_style(preset), fact_rules=P.FACT_RULES, notes=_examples(block, preset, f"{attempt}.{i}.{block}") + notes
            )
            for i in range(VERSIONS)
        ]
        # Cooler on each retry: facts matter more than variety by then.
        with ThreadPoolExecutor(VERSIONS) as pool:
            jobs = [pool.submit(complete, system, block, REWRITE_MODEL, 0.9 - 0.3 * attempt) for system in systems]
            versions = [" ".join(j.result().split()) for j in jobs]
        problems = []
        sound = []
        for version in versions:
            found = check(block, version)
            if found:
                problems = found
            else:
                sound.append(version)
        # Best first, but only a version that keeps the meaning is accepted.
        for version in sorted(sound, key=passage_score):
            problems = _meaning_problems(block, version)
            if not problems:
                return version, True
        notes = base + P.RETRY_NOTE.format(problems="; ".join(problems))
    return block, False


def _refine(text: str, preset: str, report: Dict[str, Any]) -> str:
    """Rewrites only the sentences the detector marks. `text` is protected text."""
    ranked = sorted((s for s in report["sentences"] if (s["score"] or 0) >= 50), key=lambda s: -s["score"])[:MAX_SPANS]
    if not ranked:
        return text
    numbered = {str(i + 1): s["text"] for i, s in enumerate(ranked)}
    system = P.REWRITE_SENTENCES.format(**_style(preset), fact_rules=P.FACT_RULES, context=text)
    user = "\n".join(f"{k}. {v}" for k, v in numbered.items())
    with ThreadPoolExecutor(VERSIONS) as pool:
        jobs = [pool.submit(complete_json, system, user, REWRITE_MODEL, 0.8) for _ in range(VERSIONS)]
        answers = [j.result() for j in jobs]

    # For each sentence keep the first sound rewrite, trying the least AI-like first.
    def best(item: Tuple[str, str]) -> Tuple[str, str]:
        key, old = item
        options = {" ".join(a[key].split()) for a in answers if isinstance(a.get(key), str) and a[key].strip()}
        sound = [new for new in options if not check(old, new, 0.5, 1.8)]
        for new in sorted(sound, key=lambda n: passage_score(text.replace(old, n, 1), fast=True)):
            if not _meaning_problems(old, new):
                return old, new
        return old, old

    with ThreadPoolExecutor(WORKERS) as pool:
        pairs = list(pool.map(best, numbered.items()))
    for old, new in pairs:
        text = text.replace(old, new, 1)
    return text


def word_diff(before: str, after: str) -> List[Dict[str, str]]:
    """Word-level changes, grouped into phrases so they can be read."""
    # Each token keeps its trailing space, so the parts join back into the full text.
    a, b = re.findall(r"\S+\s*", before), re.findall(r"\S+\s*", after)
    matcher = difflib.SequenceMatcher(None, [t.strip() for t in a], [t.strip() for t in b], autojunk=False)
    parts: List[Dict[str, str]] = []
    removed, added = "", ""

    def flush() -> None:
        nonlocal removed, added
        for op, text in (("removed", removed), ("added", added)):
            if text:
                parts.append({"op": op, "text": text if text[-1].isspace() else text + " "})
        removed, added = "", ""

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        # One or two equal words between two changes are noise: fold them in.
        if op == "equal" and (i2 - i1 > 2 or i1 == 0 or i2 == len(a)):
            flush()
            parts.append({"op": "same", "text": "".join(b[j1:j2])})
        else:
            removed += "".join(a[i1:i2])
            added += "".join(b[j1:j2])
    flush()
    return parts


def humanize_events(req: HumanizeReq) -> Iterator[Event]:
    """Yields progress as it happens; the last event carries the full result."""
    original = req.text.strip()
    if not is_probably_english(original):
        raise UnsupportedText("Only English is supported for now.")

    masked, mapping = protect(original)
    before = analyze(original)
    blocks = [(i, b) for i, p in enumerate(split_paragraphs(masked)) for b in split_blocks(p)]
    yield {"type": "diagnosis", "score": before["score"], "markers": len(before["markers"]), "blocks": len(blocks)}

    done: List[Tuple[int, str]] = []
    kept = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = [pool.submit(rewrite_block, b, req.preset, _findings(b, before)) for _, b in blocks]
        for (paragraph, _), job in zip(blocks, jobs):
            text, ok = job.result()
            kept += not ok
            done.append((paragraph, text))
            yield {"type": "block", "paragraph": paragraph, "text": unprotect(text, mapping), "rewritten": ok}

    paragraphs: Dict[int, List[str]] = {}
    for paragraph, text in done:
        paragraphs.setdefault(paragraph, []).append(text)
    current = "\n\n".join(" ".join(paragraphs[i]) for i in sorted(paragraphs))

    # The detector reads the protected text here so its sentences can be replaced in place.
    after = analyze(current)
    iterations = 0
    while after["score"] is not None and after["score"] >= TARGET and iterations < MAX_ITERATIONS:
        iterations += 1
        yield {"type": "verify", "iteration": iterations, "score": after["score"]}
        candidate = _refine(current, req.preset, after)
        if candidate == current:
            break
        report = analyze(candidate)
        if report["score"] is not None and report["score"] <= after["score"]:
            current, after = candidate, report

    output = unprotect(current, mapping)
    final = analyze(output)
    warnings = []
    if before["score"] is None or final["score"] is None:
        warnings.append("Under 80 words the detector is inconclusive, so there is no before and after score.")
    if kept:
        warnings.append(f"{kept} of {len(blocks)} blocks were left unchanged because no rewrite kept every fact.")
    result = HumanizeRes(
        output=output,
        score_before=before["score"],
        score_after=final["score"],
        iterations=iterations,
        blocks_total=len(blocks),
        blocks_kept=kept,
        diff=word_diff(original, output),
        warnings=warnings,
    )
    yield {"type": "done", "result": result.model_dump()}


def run_humanize(req: HumanizeReq) -> HumanizeRes:
    for event in humanize_events(req):
        if event["type"] == "done":
            return HumanizeRes(**event["result"])
    raise RuntimeError("The humanizer finished without a result")
