"""Same texts through the previous humanizer (eval/baseline/core), scored with the new detector."""
import json
import sys

from common import ROOT, pmap, read

from backend.detection.ensemble import analyze

sys.path.insert(0, str(ROOT / "eval/baseline"))
from core.models import HumanizeReq  # noqa: E402
from core.pipeline import run_humanize  # noqa: E402


def one(d):
    out = run_humanize(HumanizeReq(text=d["text"], mode="balanced", max_retries=2)).output
    return {"id": d["id"], "score_before": analyze(d["text"])["score"], "score_after": analyze(out)["score"], "unchanged": out == d["text"], "output": out}


rows = pmap(one, read("golden/ai.jsonl")[::2], 5)
print("anterior:", [(r["score_before"], r["score_after"]) for r in rows], "| baja en", sum(r["score_after"] < r["score_before"] for r in rows),
      "| media", sum(r["score_before"] for r in rows) / len(rows), "->", sum(r["score_after"] for r in rows) / len(rows))
(ROOT / "eval/humanizer_baseline.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
