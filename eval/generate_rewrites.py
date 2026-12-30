"""AI texts rewritten by AI, so the detector learns that they are still AI.

Writes eval/train/rewritten.jsonl from eval/train/ai.jsonl only. Uses the OpenAI key (a few dollars).
    venv/bin/python eval/generate_rewrites.py
"""
import json
import random

from common import ROOT, pmap, read

from backend.core.llm_client import complete
from backend.core.models import HumanizeReq
from backend.core.pipeline import run_humanize

OWN, OTHER = 45, 60  # rewrites by our humanizer, and by a single plain prompt
MODELS = ["gpt-4.1", "gpt-4.1-mini", "gpt-4o", "gpt-6.2-sol"]
PROMPTS = [
    "Paraphrase the text. Keep every fact and number. Return only the text.",
    "Rewrite the text so that it sounds like a person wrote it. Keep every fact and number. Return only the text.",
    "Rebuild every sentence of the text in a plain professional style. Keep every fact and number. Return only the text.",
]


def main():
    rows = [d for d in read("train/ai.jsonl") if 100 <= len(d["text"].split()) <= 420]
    random.Random(3).shuffle(rows)
    jobs = [(d, "humanizer") for d in rows[:OWN]]
    jobs += [(d, MODELS[i % len(MODELS)]) for i, d in enumerate(rows[OWN:OWN + OTHER])]

    def one(job):
        d, how = job
        try:
            if how == "humanizer":
                text = run_humanize(HumanizeReq(text=d["text"])).output
            else:
                text = complete(PROMPTS[len(d["text"]) % len(PROMPTS)], d["text"], how, 0.8)
        except Exception as e:  # one failed text must not lose the rest
            print(d["id"], how, e)
            return None
        return {**{k: d[k] for k in ("domain", "level")}, "id": f"rw-{d['id']}", "label": "ai",
                "pair_id": d.get("pair_id", d["id"]), "generator": f"rewrite:{how}", "text": text, "words": len(text.split())}

    out = [r for r in pmap(one, jobs, 8) if r]
    with open(ROOT / "eval/train/rewritten.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    print(f"{len(out)} rewrites written")


if __name__ == "__main__":
    main()
