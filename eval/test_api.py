"""Checks that do not call OpenAI.   venv/bin/python eval/test_api.py"""
import json
import os
import tempfile

os.environ["AUTH_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "auth.db")

import common  # noqa: E402,F401  (adds the project to sys.path)
from fastapi.testclient import TestClient  # noqa: E402

from backend.auth import get_current_user  # noqa: E402
from backend.core import pipeline  # noqa: E402
from backend.core.fidelity import check  # noqa: E402
from backend.core.llm_client import LLMError  # noqa: E402
from backend.core.models import HumanizeReq  # noqa: E402
from backend.core.protect import protect, unprotect  # noqa: E402
from backend.detection.segment import split_sentences  # noqa: E402
from backend.main import app  # noqa: E402

client = TestClient(app)
LONG = common.read("golden/ai.jsonl")[0]["text"]
ES = "La opinión médica señaló que el veterano tiene una lesión en la espalda y que el dolor empezó en el servicio. " * 6


def events(response):
    return [json.loads(line) for line in response.text.splitlines()]


def main():
    assert client.post("/api/detect", json={"text": LONG}).status_code == 401
    assert client.post("/api/humanize", json={"text": LONG}).status_code == 401
    app.dependency_overrides[get_current_user] = lambda: {"id": 1}

    # Detector: never a made-up number when it cannot judge.
    assert client.post("/api/detect", json={"text": LONG}).json()["score"] >= 50
    for text in ("Too short to judge.", ES):
        r = client.post("/api/detect", json={"text": text}).json()
        assert r["score"] is None and r["verdict"] == "inconclusive", r
    assert client.post("/api/detect", json={"text": ""}).status_code == 422

    # Protected fragments survive the round trip, nested or next to apostrophes.
    for s in (
        "The veteran didn't report pain at first, but it's constant now and he can't sleep.",
        'He wrote "see https://va.gov/form, ICD-10 M54.5" on 2019-03-04.',
        "It is at least as likely as not (>=50% probability) that this began in service.",
    ):
        masked, mapping = protect(s)
        assert unprotect(masked, mapping) == s and not check(masked, masked), s
    assert "didn't report pain" in protect("He didn't report pain; it's constant.")[0]
    assert split_sentences("Dr. Smith saw him at 3 p.m. on Friday. He was fine.")[0].endswith("Friday.")

    # Humanizer failures are reported, never disguised as a result.
    real = pipeline.complete

    def broken(*a, **k):
        raise LLMError("offline")

    pipeline.complete = pipeline.complete_json = broken
    last = events(client.post("/api/humanize", json={"text": LONG}))[-1]
    assert last == {"type": "error", "message": "offline"}, last
    assert client.post("/api/humanize?stream=false", json={"text": LONG}).status_code == 502
    assert events(client.post("/api/humanize", json={"text": ES}))[-1]["type"] == "error"
    assert client.post("/api/humanize", json={"text": LONG, "preset": "nope"}).status_code == 422

    # A rewrite that changes a number is thrown away and the user is told.
    pipeline.complete = lambda system, user, *a, **k: user.replace("hearing", "hearing 999")
    pipeline.complete_json = lambda *a, **k: {"differences": []}
    r = pipeline.run_humanize(HumanizeReq(text=LONG))
    assert r.output.split() == LONG.split() and r.blocks_kept == r.blocks_total and r.warnings, r
    joined = "".join(p.text for p in r.diff if p.op != "added")
    assert joined.split() == LONG.split()
    pipeline.complete = real
    print("all checks passed")


if __name__ == "__main__":
    main()
