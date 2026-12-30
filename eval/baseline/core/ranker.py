from typing import Dict, List, Tuple

from core.metrics import (
    anchor_recall,
    content_recall,
    new_absolutes,
    paragraph_count,
    placeholders_missing,
    sentence_count,
    sentence_len_variance,
    transition_count,
)


def score_candidate(
    inp_raw: str,
    out_raw: str,
    out_masked: str,
    sim: float,
    boiler_hits: List[str],
    mapping: Dict[str, str],
    min_chars: int,
    max_chars: int,
    keep_sentence: bool,
    keep_paragraphs: bool,
    sim_mode: str = "embedding",
) -> Tuple[float, List[str], Dict[str, float]]:
    violations: List[str] = []
    out_len = len(out_raw.strip())

    if out_len < min_chars:
        violations.append("too_short")
    if out_len > max_chars:
        violations.append("too_long")

    if keep_sentence:
        s_in = sentence_count(inp_raw)
        s_out = sentence_count(out_raw)
        if abs(s_in - s_out) > max(2, s_in * 0.2):
            violations.append(f"sentence_mismatch ({s_in}->{s_out})")

    if keep_paragraphs and paragraph_count(out_raw) != paragraph_count(inp_raw):
        violations.append("paragraph_mismatch")

    missing = placeholders_missing(out_masked, mapping)
    if missing:
        violations.append("placeholder_missing:" + ",".join(missing))

    abs_new = new_absolutes(inp_raw, out_raw)
    if abs_new:
        violations.append("new_absolutes:" + ",".join(abs_new))

    anchor_keep = anchor_recall(inp_raw, out_raw)
    lexical_keep = content_recall(inp_raw, out_raw)

    if anchor_keep < 0.95:
        violations.append(f"anchor_loss:{anchor_keep:.3f}")

    # Allow stronger paraphrase flexibility when factual anchors are fully preserved
    # and global similarity is already high.
    drift_floor = 0.67
    if anchor_keep >= 0.98 and sim >= 0.95:
        drift_floor = 0.60
    elif anchor_keep >= 0.95 and sim >= 0.90:
        drift_floor = 0.63
    if sim_mode != "embedding":
        drift_floor = max(0.56, drift_floor - 0.02)

    if lexical_keep < drift_floor:
        violations.append(f"semantic_drift:{lexical_keep:.3f}")
    sim_floor = 0.84 if sim_mode == "embedding" else 0.50
    sim_weight = 95.0 if sim_mode == "embedding" else 68.0

    if sim < sim_floor:
        violations.append(f"low_similarity:{sim:.3f}")

    score = sim_weight * sim
    score += 28.0 * anchor_keep
    score += 20.0 * lexical_keep
    if anchor_keep >= 0.98 and sim >= 0.95 and lexical_keep >= 0.58:
        score += 5.0

    var = sentence_len_variance(out_raw)
    if 40 <= var <= 420:
        score += 9.0
    elif var < 20:
        score -= 11.0
    elif var > 520:
        score -= 6.0

    in_trans = transition_count(inp_raw)
    out_trans = transition_count(out_raw)
    if out_trans > in_trans + 1:
        score -= 8.0
        violations.append("over_templated_flow")

    score -= 10.0 * len(boiler_hits)
    score -= 21.0 * len(violations)

    if sim_mode == "embedding" and sim > 0.995:
        score -= 14.0
    if sim_mode != "embedding" and sim > 0.965:
        score -= 9.0

    diagnostics = {
        "anchor_recall": round(anchor_keep, 3),
        "content_recall": round(lexical_keep, 3),
        "similarity": round(sim, 3),
        "sentence_variance": round(var, 2),
        "transition_delta": float(out_trans - in_trans),
    }

    return score, violations, diagnostics
