"""Writes the golden AI texts still missing, for each provider whose key is in .env.

    venv/bin/python eval/generate_pending.py --gemini-model NAME[,NAME] --claude-model NAME[,NAME]

Several models for one provider take turns.
"""
import argparse
import datetime
import json
import os
import time
import urllib.error
import urllib.request

from common import ROOT, pmap, read
from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=True)
GOLDEN = ROOT / "eval/golden"


def post(url, headers, body):
    request = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", **headers})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=25) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 503, 529) or attempt == 2:
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}") from None
            time.sleep(4 * (attempt + 1))


def gemini(prompt, model):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    data = post(url, {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, {"contents": [{"parts": [{"text": prompt}]}]})
    return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"] if not p.get("thought"))


def claude(prompt, model):
    headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
    body = {"model": model, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]}
    data = post("https://api.anthropic.com/v1/messages", headers, body)
    return "".join(b.get("text", "") for b in data["content"] if b["type"] == "text")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gemini-model")
    ap.add_argument("--claude-model")
    args = ap.parse_args()
    providers = {"gemini": (gemini, args.gemini_model), "claude": (claude, args.claude_model)}
    pending = read("golden/ai_pending.jsonl")

    def one(job):
        write, models = providers[job["generator"]]
        if not models:
            return None
        names = models.split(",")
        # IDs of one provider are 3 apart, so this alternates between its models.
        model = names[int(job["id"][3:]) // 3 % len(names)]
        try:
            text = " ".join(write(job["prompt"], model).split())
        except (RuntimeError, KeyError, OSError) as e:
            print(job["id"], job["generator"], "failed:", str(e)[:200])
            return None
        if not text:
            return None
        return {**job, "generator": model, "words": len(text.split()), "created": str(datetime.date.today()), "text": text}

    made = [r for r in pmap(one, pending, 4) if r]
    done = {r["id"] for r in made}
    rows = sorted(read("golden/ai.jsonl") + made, key=lambda r: r["id"])
    for name, data in (("ai.jsonl", rows), ("ai_pending.jsonl", [j for j in pending if j["id"] not in done])):
        (GOLDEN / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
    print(f"written {len(made)}, still pending {len(pending) - len(made)}")


if __name__ == "__main__":
    main()
