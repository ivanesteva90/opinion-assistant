"""Runs the humanizer on AI texts from eval/golden. Costs a few cents of OpenAI usage.

    venv/bin/python eval/run_humanizer_eval.py [--preset natural] [--limit 10]
"""
import argparse
import json
import time

from common import ROOT, pmap, read

from backend.core.fidelity import RE_NUMBER
from backend.core.models import HumanizeReq
from backend.core.pipeline import run_humanize


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="natural")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--generator", default="", help="only texts whose model name contains this")
    ap.add_argument("--set", default="golden", choices=["golden", "holdout"])
    args = ap.parse_args()
    rows = [r for r in read(f"{args.set}/ai.jsonl") if args.generator in r["generator"]]
    rows = rows[:: max(1, len(rows) // args.limit)][: args.limit]

    def one(d):
        start = time.time()
        r = run_humanize(HumanizeReq(text=d["text"], preset=args.preset))
        return {"id": d["id"], "level": d["level"], "seconds": round(time.time() - start, 1),
                "numbers_ok": set(RE_NUMBER.findall(d["text"])) == set(RE_NUMBER.findall(r.output)), **r.model_dump()}

    out = pmap(one, rows, 5)
    for r in out:
        print(r["id"], r["level"], f"{r['score_before']} -> {r['score_after']}", f"iter={r['iterations']}",
              f"kept={r['blocks_kept']}/{r['blocks_total']}", f"{r['seconds']}s", "" if r["numbers_ok"] else "NUMBERS CHANGED")
    if not out:
        raise SystemExit("no texts match")
    # A rewrite under 80 words gets no score, so it cannot be compared.
    done, out = out, [r for r in out if r["score_after"] is not None]
    if len(done) > len(out):
        print(f"not scored after rewriting: {len(done) - len(out)}")
    down = sum(r["score_after"] < r["score_before"] for r in out)
    print(f"\npreset={args.preset}: score went down in {down}/{len(out)}, "
          f"now under 50: {sum(r['score_after'] < 50 for r in out)}/{len(out)}, "
          f"mean {sum(r['score_before'] for r in out) / len(out):.0f} -> {sum(r['score_after'] for r in out) / len(out):.0f}, "
          f"numbers intact {sum(r['numbers_ok'] for r in out)}/{len(out)}, "
          f"median time {sorted(r['seconds'] for r in out)[len(out) // 2]}s")
    name = "_".join(filter(None, ("humanizer", args.set, args.preset, args.generator)))
    (ROOT / f"eval/{name}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
