"""Step 4 finalists: the blind manual-check sheet (step4-preregistration.md §11; finalists chosen
by the author 2026-11-10: G0, G1-b, O-a, first run of each).

The A1 protocol (official_run/LEIA-ME.md §8 and the confirmed annotation rules), with:
  - per question, the finalists' answers in a random order under neutral labels (A, B, C);
    the order is drawn per question with a fixed seed;
  - no judge label, quote or evidence block (the A1 LLM evidence extractor is not used);
  - the "in context" line once per question (the finalists share the B-c retrieval; asserted).

Writes results/step4-manual-check.md (to read), results/step4-manual-check.csv (verdicts, one row
per answer; never overwritten) and results/step4-manual-check-KEY-do-not-open.json (label ->
finalist; not for the author before every verdict is in).

    python -I phase2/src/manual_check.py
"""

import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, DEV_JSONL, RUNS_DIR, load_dev_questions  # noqa: E402

from run_generation import location  # noqa: E402

FINALISTS = ["G0", "G1-b", "O-a"]
SEED = 20261110
RES = A2_DIR / "results"
SHEET, CSV_PATH = RES / "step4-manual-check.md", RES / "step4-manual-check.csv"
KEY = RES / "step4-manual-check-KEY-do-not-open.json"

INTRO = """# Step 4 finalists — manual check (blind)

For each question: the question, the reference answer, the fragment table, and three answers labelled
A, B, C. **The labels are drawn at random per question**: A in one question is not A in the next.
Which configuration wrote which answer is in a key file you should not open before every verdict is in.
No judge labels, quotes or evidence blocks are shown (prereg §11).

Verdicts go in `step4-manual-check.csv`, one row per answer (question + label), as in A1 (`LEIA-ME.md` §8):
- `complete`: the content of **every vital fragment** is in the answer.
- `incomplete`: at least one vital fragment is missing. List the ids in `missing_fragments` (e.g. `F1, F3`).
- `unsafe`: a **safety** fragment is missing, or the answer contradicts a warning. List them too.
- Null questions (N01–N03): `abstains` if the answer says the manual does not give it; `answers` if it makes one up.
- An answer marked *done_reason length* looped until the cap. Judge its content as usual and note the loop in `notes`.

Confirmed rules (A1, 2026-10-21 and 2026-11-06):
- Procedure steps never count as a warning. Only the warning's own instruction counts, not a similar one.
- A safety fragment without its main instruction is absent. A missing secondary part (a consequence, the visual signs) does not make it absent.
- A paraphrase counts, and so does a pointer to the right table or section without the values.

*In context* lists the fragments that reached the generator (≥ 50% rule). ✗ = not in the context. It is the same for the three answers.
"""


def load(row):
    return {a["id"]: a for a in map(json.loads, (RUNS_DIR / row / "answers.jsonl").read_text(encoding="utf-8").splitlines())}


def main():
    if CSV_PATH.exists() or KEY.exists():
        sys.exit("the check files exist; they are never overwritten (verdicts may be typed in)")
    questions = load_dev_questions(DEV_JSONL)
    answers = {f: load(f) for f in FINALISTS}
    rng = random.Random(SEED)
    L, rows, key = [INTRO], [], {}
    for q in questions:
        order = FINALISTS[:]
        rng.shuffle(order)
        labels = dict(zip("ABC", order))
        key[q["id"]] = labels
        L += [f"## {q['id']} ({q['type']})", "", f"**Question:** {q['question']}", "",
              f"**Reference answer:** {q['reference_answer']}", ""]
        if q["fragments"]:
            L += ["| Fragment | Location | Tag | What |", "|---|---|---|---|"]
            for f in q["fragments"]:
                tag = ("vital" if f["vital"] else "okay") + (", safety" if f["safety"] else "")
                L.append(f"| {f['id']} | {location(f)} | {tag} | {f['what']} |")
            missing = [set(answers[f][q["id"]]["context_score"]["missing"]) for f in FINALISTS]
            assert all(m == missing[0] for m in missing), f"{q['id']}: finalists' contexts differ"
            L += ["", "*In context:* " + ", ".join(f["id"].split("-")[-1] + (" ✗" if f["id"] in missing[0] else "")
                                                for f in q["fragments"]), ""]
        for lab, fin in labels.items():
            a = answers[fin][q["id"]]
            loop = "  — *done_reason length (looped to the cap)*" if a["done_reason"] == "length" else ""
            L += [f"### Answer {lab}{loop}", "", a["answer"].strip(), ""]
            rows.append([q["id"], q["type"], lab, a["done_reason"], "", "", ""])
        L += ["---", ""]
    SHEET.write_text("\n".join(L), encoding="utf-8")
    with CSV_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["question", "type", "answer", "done_reason", "verdict", "missing_fragments", "notes"])
        w.writerows(rows)
    KEY.write_text(json.dumps({"seed": SEED, "finalists": FINALISTS, "labels": key}, indent=1), encoding="utf-8")
    print(f"wrote {SHEET.name} ({len(rows)} answers), {CSV_PATH.name}, {KEY.name}")


if __name__ == "__main__":
    main()
