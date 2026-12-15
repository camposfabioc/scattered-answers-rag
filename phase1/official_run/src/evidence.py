"""Answer-check evidence (option D, 2026-10-19): quotes, not verdicts.

For every generated answer and every gold fragment, results/answer-evidence.json holds
the passages of the answer that express the fragment's content, quoted verbatim, and a
neutral note on any part of the fragment that no passage expresses or that the answer
states differently. Null questions get the passage where the answer abstains or gives a
value. The verdicts (complete / incomplete / unsafe) stay with the human checker.

The evidence was written by an LLM assistant reading the answers and
the gold fragments; verify() checks that every quote occurs in its answer, ignoring
markdown emphasis and whitespace, so no quote can be invented.

File layout:
{"S01": {"R1": {"fragments": {"F1": {"quotes": [...], "note": "..."}, ...},
                "observations": "..."}, ...}, ...}
For null questions the only key under "fragments" is "abstention".

Run:  python -I phase1/official_run/src/evidence.py
      (checks that every quote is in its answer and that every answer x fragment pair has an entry)
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))

OFFICIAL_DIR = Path(__file__).resolve().parents[1]
EVIDENCE_JSON = OFFICIAL_DIR / "results" / "answer-evidence.json"
ANSWER_FILES = {"R1": "runs/R1/bge-m3", "R2": "runs/R2/bge-m3", "R3": "runs/R3/bge-m3", "R4": "runs/R4"}
SAME = {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "°": "°"}


def norm(s):
    s = re.sub(r"[*_`#]", "", s)
    for a, b in SAME.items():
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip().lower()


def load_answers():
    out = {}
    for row, d in ANSWER_FILES.items():
        for line in (OFFICIAL_DIR / d / "answers.jsonl").read_text(encoding="utf-8").splitlines():
            a = json.loads(line)
            out[row, a["id"]] = a["answer"]
    return out


def load():
    return json.loads(EVIDENCE_JSON.read_text(encoding="utf-8")) if EVIDENCE_JSON.exists() else {}


def verify(evidence=None, answers=None):
    """List of problems: quotes not found in their answer."""
    evidence = load() if evidence is None else evidence
    answers = load_answers() if answers is None else answers
    problems = []
    for qid, rows in evidence.items():
        for row, ev in rows.items():
            text = norm(answers[row, qid])
            for fid, e in ev["fragments"].items():
                for quote in e["quotes"]:
                    if norm(quote) not in text:
                        problems.append(f"{qid} {row} {fid}: quote not in answer: {quote[:80]!r}")
    return problems


def coverage(evidence=None, answers=None):
    """List of (question, row, fragment) pairs that have an answer but no evidence entry."""
    from gold_tools import GOLD_JSONL
    evidence = load() if evidence is None else evidence
    answers = load_answers() if answers is None else answers
    gold = {json.loads(l)["id"]: json.loads(l) for l in GOLD_JSONL.read_text(encoding="utf-8").splitlines()}
    missing = []
    for (row, qid) in answers:
        q = gold[qid]
        wanted = [f["id"].split("-")[1] for f in q["fragments"]] or ["abstention"]
        got = evidence.get(qid, {}).get(row, {}).get("fragments", {})
        missing += [f"{qid} {row} {w}" for w in wanted if w not in got]
    return missing


if __name__ == "__main__":
    ev = load()
    probs = verify(ev) + [f"no evidence for {m}" for m in coverage(ev)]
    n = sum(len(e["quotes"]) for rows in ev.values() for r in rows.values() for e in r["fragments"].values())
    print(f"{len(ev)} questions, {n} quotes checked, {len(probs)} problem(s)")
    for p in probs:
        print("  ", p)
    sys.exit(1 if probs else 0)
