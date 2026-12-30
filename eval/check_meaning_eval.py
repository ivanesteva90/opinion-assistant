"""Does the fact check catch planted medical errors and let honest paraphrases through?

    venv/bin/python eval/check_meaning_eval.py
"""
import sys

from common import pmap

from backend.core import pipeline
from backend.core.fidelity import check

SOURCE = (
    "The veteran reported low back pain beginning in 2012 after a parachute landing. The separation examination did not "
    "document a lumbar diagnosis. A 2019 MRI showed mild degenerative changes at L4-L5 without nerve root compression. "
    "The left knee was normal. The examiner stated that the condition may be related to service."
)
GOOD = {
    "plain rewrite": "Low back pain started in 2012, after a parachute landing, the veteran said. No lumbar diagnosis was recorded at the separation exam. An MRI from 2019 showed mild degenerative changes at L4-L5. The nerve roots were not compressed. The left knee was normal. According to the examiner, the condition may be related to service.",
    "reordered": "According to the examiner, the condition may be tied to service. The veteran traced the low back pain to a parachute landing in 2012. Nothing in the separation examination gave a lumbar diagnosis. By 2019 an MRI showed mild wear at L4-L5, without nerve root compression. The left knee was normal.",
}
BAD = {
    "certainty": SOURCE.replace("may be related", "is related"),
    "lost negation": SOURCE.replace("did not document", "documented"),
    "side swapped": SOURCE.replace("left knee", "right knee"),
    "severity": SOURCE.replace("mild degenerative", "severe degenerative"),
    "added cause": SOURCE.replace("after a parachute landing", "because of an injury in a parachute landing that damaged a disc"),
    "compression": SOURCE.replace("without nerve root compression", "with nerve root compression"),
    "year": SOURCE.replace("2012", "2015"),
    "level": SOURCE.replace("L4-L5", "L5-S1"),
    "dropped knee": SOURCE.replace("The left knee was normal. ", ""),
    "who said it": SOURCE.replace("The examiner stated", "The veteran stated"),
}


def main():
    jobs = [(n, t, True) for n, t in GOOD.items()] + [(n, t, False) for n, t in BAD.items()]
    found = pmap(lambda j: check(SOURCE, j[1]) or pipeline._meaning_problems(SOURCE, j[1]), jobs, 6)
    right = 0
    for (name, _, good), problems in zip(jobs, found):
        ok = good == (not problems)
        right += ok
        print("ok  " if ok else "FAIL", "honest " if good else "planted", name, "|", "; ".join(problems)[:110])
    print(f"{right}/{len(jobs)}")
    sys.exit(right != len(jobs))


if __name__ == "__main__":
    main()
