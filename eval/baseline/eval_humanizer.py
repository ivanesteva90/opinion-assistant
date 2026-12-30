import json
import os
from typing import Dict, List

from core.models import HumanizeReq
from core.pipeline import run_humanize
from core.ranker import score_candidate


BASE_INPUT = (
    "The veteran reports cervical pain since 2019 after training injury. MRI in 2021 showed mild C5-C6 degeneration "
    "without cord compression. Symptoms include intermittent numbness in the right arm, worse after prolonged standing."
)

STATIC_CANDIDATES = [
    {
        "id": "good_rewrite",
        "text": (
            "The veteran has reported neck pain since a 2019 training injury. A 2021 MRI showed mild C5-C6 degenerative "
            "changes without cord compression. The symptoms include intermittent right-arm numbness that worsens with "
            "prolonged standing."
        ),
    },
    {
        "id": "drifted_facts",
        "text": (
            "The veteran developed severe cervical pain in 2016 after civilian work. MRI in 2024 showed major C4-C5 "
            "deterioration and likely cord compression, with constant bilateral numbness."
        ),
    },
    {
        "id": "templated_style",
        "text": (
            "In conclusion, it is important to note that the veteran presents with cervical concerns. Furthermore, MRI "
            "results play a key role in understanding progression, and a comprehensive approach is essential for outcomes."
        ),
    },
]


def score_static_cases() -> List[Dict]:
    mapping = {}
    inp_tokens = set(BASE_INPUT.lower().split())
    rows: List[Dict] = []

    for case in STATIC_CANDIDATES:
        out_raw = case["text"]
        out_masked = out_raw
        out_tokens = set(out_raw.lower().split())
        overlap = len(inp_tokens & out_tokens)
        union = max(1, len(inp_tokens | out_tokens))
        sim = overlap / union
        score, violations, diagnostics = score_candidate(
            inp_raw=BASE_INPUT,
            out_raw=out_raw,
            out_masked=out_masked,
            sim=sim,
            boiler_hits=[],
            mapping=mapping,
            min_chars=int(len(BASE_INPUT) * 0.85),
            max_chars=int(len(BASE_INPUT) * 1.15),
            keep_sentence=True,
            keep_paragraphs=True,
            sim_mode="lexical",
        )
        rows.append(
            {
                "id": case["id"],
                "score": round(score, 2),
                "violations": violations,
                "diagnostics": diagnostics,
            }
        )
    return rows


def live_sample() -> Dict:
    req = HumanizeReq(
        text=BASE_INPUT,
        mode="balanced",
        length_ratio=0.15,
        keep_sentence_count=True,
        keep_paragraph_count=True,
        max_retries=2,
    )
    res = run_humanize(req)
    return {
        "output_preview": res.output[:220] + ("..." if len(res.output) > 220 else ""),
        "fidelity_ok": res.fidelity_ok,
        "violations": res.violations,
        "strategy": res.selected_strategy,
        "similarity": res.similarity,
        "anchor_recall": res.anchor_recall,
        "content_recall": res.content_recall,
    }


def main() -> None:
    out: Dict = {"static_ranker_eval": score_static_cases()}
    if os.getenv("RUN_LIVE_HUMANIZER") == "1":
        out["live_humanizer_eval"] = live_sample()
    else:
        out["live_humanizer_eval"] = "Set RUN_LIVE_HUMANIZER=1 to execute LLM pipeline."
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
