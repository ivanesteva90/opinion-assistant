import math
import re
from collections import Counter
from typing import Dict, List

from core.boilerplate import find_hits, load_phrases
from core.embed import cosine, embed_text
from core.llm_client import rewrite_with_llm
from core.models import HumanizeReq, HumanizeRes
from core.prompts import build_instructions
from core.protect import protect, unprotect
from core.ranker import score_candidate

RE_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")


def _token_counter(text: str) -> Counter:
    return Counter(RE_WORD.findall((text or "").lower()))


def _char_ngrams(text: str, n: int = 4) -> set:
    compact = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[i : i + n] for i in range(0, len(compact) - n + 1)}


def _lexical_similarity(a: str, b: str) -> float:
    ca = _token_counter(a)
    cb = _token_counter(b)
    if not ca or not cb:
        return 0.0

    keys = set(ca) | set(cb)
    dot = sum(ca[k] * cb[k] for k in keys)
    na = math.sqrt(sum(v * v for v in ca.values()))
    nb = math.sqrt(sum(v * v for v in cb.values()))
    tok_cos = dot / max(1e-12, na * nb)

    ka = set(ca)
    kb = set(cb)
    overlap = len(ka & kb) / max(1, len(ka))

    ga = _char_ngrams(a, n=4)
    gb = _char_ngrams(b, n=4)
    gram_jacc = len(ga & gb) / max(1, len(ga | gb))

    score = (0.55 * tok_cos) + (0.30 * overlap) + (0.15 * gram_jacc)
    return max(0.0, min(1.0, score))


def _semantic_similarity(in_text: str, out_text: str, e_in, e_out) -> tuple:
    sim = cosine(e_in, e_out)
    if sim > 0.05:
        return sim, "embedding"
    return _lexical_similarity(in_text, out_text), "lexical"


def _new_boilerplate_hits(inp_raw: str, out_raw: str, phrases: List[str]) -> List[str]:
    inp_hits = set(find_hits(inp_raw, phrases))
    out_hits = find_hits(out_raw, phrases)
    return [h for h in out_hits if h not in inp_hits]


def _max_output_tokens(max_chars: int) -> int:
    est = int((max_chars / 4) * 1.25)
    return max(140, min(2200, est))


def _strategies_for_mode(mode: str) -> List[str]:
    if mode == "precise":
        return ["minimal", "evidence_preserving", "clinical_natural", "direct"]
    if mode == "creative":
        return ["balanced", "bursty", "clinical_natural", "direct"]
    if mode == "ghost":
        return ["clinical_natural", "academic_human", "balanced", "minimal"]
    return ["balanced", "direct", "clinical_natural", "minimal"]


def _temperature_for_mode(mode: str) -> float:
    temp_map = {"precise": 0.18, "balanced": 0.32, "creative": 0.48, "ghost": 0.38}
    return temp_map.get(mode, 0.32)


def _build_fix_instruction(
    min_chars: int,
    max_chars: int,
    keep_sentence: bool,
    keep_paragraphs: bool,
    best: Dict,
) -> str:
    fix_instr = build_instructions("evidence_preserving", min_chars, max_chars, keep_sentence, keep_paragraphs)
    fix_instr += "\n\nFIX INSTRUCTIONS:"
    if best.get("boilerplate_hits"):
        fix_instr += "\n- Avoid these phrases exactly: " + "; ".join(best["boilerplate_hits"]) + "."
    if best.get("violations"):
        fix_instr += "\n- Resolve these issues exactly: " + ", ".join(best["violations"]) + "."
    fix_instr += (
        "\n- Preserve every factual anchor and keep semantic meaning unchanged."
        "\n- Improve flow with minimal structural changes."
    )
    return fix_instr


def run_humanize(req: HumanizeReq) -> HumanizeRes:
    inp_raw = req.text.strip()
    in_chars = len(inp_raw)

    min_chars = int(in_chars * (1 - req.length_ratio))
    max_chars = int(in_chars * (1 + req.length_ratio))

    masked, mapping = protect(inp_raw)
    phrases = load_phrases()
    e_in = embed_text("text-embedding-3-small", masked)

    strategies = _strategies_for_mode(req.mode)
    model = req.model or "gpt-4o-mini"
    max_out_tok = _max_output_tokens(max_chars)
    temperature = _temperature_for_mode(req.mode)

    candidates: List[Dict] = []
    for strat in strategies:
        instr = build_instructions(strat, min_chars, max_chars, req.keep_sentence_count, req.keep_paragraph_count)
        out_masked = rewrite_with_llm(model, instr, masked, temperature, max_out_tok) or masked
        out_masked = out_masked.strip() or masked
        out_raw = unprotect(out_masked, mapping)

        hits = _new_boilerplate_hits(inp_raw, out_raw, phrases)
        e_out = embed_text("text-embedding-3-small", out_masked)
        sim, sim_mode = _semantic_similarity(masked, out_masked, e_in, e_out)
        score, violations, diagnostics = score_candidate(
            inp_raw,
            out_raw,
            out_masked,
            sim,
            hits,
            mapping,
            min_chars,
            max_chars,
            req.keep_sentence_count,
            req.keep_paragraph_count,
            sim_mode=sim_mode,
        )

        candidates.append(
            {
                "strategy": strat,
                "text_masked": out_masked,
                "text_raw": out_raw,
                "sim": sim,
                "boilerplate_hits": hits,
                "violations": violations,
                "diagnostics": diagnostics,
                "score": score,
                "sim_mode": sim_mode,
            }
        )

    if not candidates:
        return HumanizeRes(
            output=inp_raw,
            fidelity_ok=False,
            retries=0,
            input_chars=in_chars,
            output_chars=in_chars,
            violations=["no_candidates"],
            boilerplate_hits=[],
            selected_strategy="none",
            similarity=1.0,
            anchor_recall=1.0,
            content_recall=1.0,
        )

    candidates.sort(key=lambda x: x["score"], reverse=True)
    best = candidates[0]

    retries = 0
    while retries < req.max_retries and (best["violations"] or best["boilerplate_hits"]):
        retries += 1
        fix_instr = _build_fix_instruction(
            min_chars, max_chars, req.keep_sentence_count, req.keep_paragraph_count, best
        )
        out2_masked = rewrite_with_llm(model, fix_instr, masked, max(0.15, temperature - 0.12), max_out_tok)
        if not out2_masked or not out2_masked.strip():
            break

        out2_masked = out2_masked.strip()
        out2_raw = unprotect(out2_masked, mapping)
        hits2 = _new_boilerplate_hits(inp_raw, out2_raw, phrases)
        e_out2 = embed_text("text-embedding-3-small", out2_masked)
        sim2, sim_mode2 = _semantic_similarity(masked, out2_masked, e_in, e_out2)
        score2, violations2, diagnostics2 = score_candidate(
            inp_raw,
            out2_raw,
            out2_masked,
            sim2,
            hits2,
            mapping,
            min_chars,
            max_chars,
            req.keep_sentence_count,
            req.keep_paragraph_count,
            sim_mode=sim_mode2,
        )

        if score2 > best["score"]:
            best = {
                "strategy": "retry_fix",
                "text_masked": out2_masked,
                "text_raw": out2_raw,
                "sim": sim2,
                "boilerplate_hits": hits2,
                "violations": violations2,
                "diagnostics": diagnostics2,
                "score": score2,
                "sim_mode": sim_mode2,
            }
        else:
            break

    final_output = best["text_raw"]
    d = best["diagnostics"]
    similarity_gate = 0.84 if best.get("sim_mode") == "embedding" else 0.52
    fidelity_ok = (
        len(best["violations"]) == 0
        and d.get("anchor_recall", 0.0) >= 0.95
        and d.get("similarity", 0.0) >= similarity_gate
    )

    if not fidelity_ok:
        return HumanizeRes(
            output=inp_raw,
            fidelity_ok=False,
            retries=retries,
            input_chars=in_chars,
            output_chars=in_chars,
            violations=best["violations"] + ["fallback_original"],
            boilerplate_hits=best["boilerplate_hits"],
            selected_strategy="fallback_original",
            similarity=float(d.get("similarity", 0.0)),
            anchor_recall=float(d.get("anchor_recall", 0.0)),
            content_recall=float(d.get("content_recall", 0.0)),
        )

    return HumanizeRes(
        output=final_output,
        fidelity_ok=True,
        retries=retries,
        input_chars=in_chars,
        output_chars=len(final_output),
        violations=best["violations"],
        boilerplate_hits=best["boilerplate_hits"],
        selected_strategy=best["strategy"],
        similarity=float(d.get("similarity", 0.0)),
        anchor_recall=float(d.get("anchor_recall", 0.0)),
        content_recall=float(d.get("content_recall", 0.0)),
    )
