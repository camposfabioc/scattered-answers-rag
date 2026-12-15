"""Rung 6 diagnostics (plan "Degrau 6 [B]", measures). No model run: reads runs/R-b and runs/B-a, B-b, B-c.

At 3,000, per question and variant: references / continuations / gap windows found, follow-ups inserted and
selected, first-round windows displaced, and vital fragments gained or lost against R-b. Also the B-c gap
queries at 3,000 and how often the LLM returned an empty list (any budget).

    python -I phase2/src/diag_rung6.py   # writes results/rung6-diagnostics.md
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, DECIDING, load_dev_questions  # noqa: E402

ROWS = ("B-a", "B-b", "B-c")


def load(row):
    lines = (A2_DIR / "runs" / row / "retrieval.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["id"]: r for r in map(json.loads, lines)}


def main():
    qs = {q["id"]: q for q in load_dev_questions()}
    rb, runs = load("R-b"), {r: load(r) for r in ROWS}
    vital = {f["id"] for q in qs.values() for f in q["fragments"] if f["vital"]}
    b = str(DECIDING)
    L = ["# Rung 6 diagnostics (3,000 tokens)", "", "No model run; read from `runs/`. Found = references "
         "(B-a, B-b), continuations (B-b) or gap-query windows (B-c); k = cap on follow-ups.", "",
         "| Row | Question | k | Found | Follow-ups in | Selected | Displaced | Vital gained | Vital lost |",
         "|---|---|---|---|---|---|---|---|---|"]
    totals = {}
    for row in ROWS:
        t = [0, 0, 0]
        for qid, r in runs[row].items():
            sr = r["rankings"]["second_round"][b]
            miss0 = set(rb[qid]["budgets"][b]["score"]["missing"]) & vital
            miss1 = set(r["budgets"][b]["score"]["missing"]) & vital
            t[0] += len(sr["follow_ups"]); t[1] += len(sr["follow_ups_selected"]); t[2] += bool(sr["follow_ups"])
            if not sr["follow_ups"] and miss0 == miss1:
                continue
            L.append(f"| {row} | {qid} | {sr['k']} | {len(sr['found'])} | {', '.join(sr['follow_ups']) or '–'} | "
                     f"{', '.join(sr['follow_ups_selected']) or '–'} | {', '.join(sr['displaced']) or '–'} | "
                     f"{', '.join(sorted(miss0 - miss1)) or '–'} | {', '.join(sorted(miss1 - miss0)) or '–'} |")
        totals[row] = t
    L += ["", "Questions with no follow-up and no change are left out.", "", "| Row | Follow-ups in (18 q.) | "
          "Selected | Questions with a follow-up |", "|---|---|---|---|"]
    L += [f"| {row} | {t[0]} | {t[1]} | {t[2]} |" for row, t in totals.items()]
    cache = A2_DIR / "query_cache" / "gap-v1.jsonl"
    gaps = [json.loads(x) for x in cache.read_text(encoding="utf-8").splitlines()]
    empty = sum(not g["queries"] for g in gaps)
    L += ["", f"## B-c gap queries at 3,000 (`query_cache/gap-v1.jsonl`; empty lists: {empty} of {len(gaps)} calls)", ""]
    L += [f"- **{g['id']}**: " + " · ".join(f"`{s}`" for s in g["queries"]) for g in gaps if g["budget"] == DECIDING]
    path = A2_DIR / "results" / "rung6-diagnostics.md"
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:L.index("## B-c gap queries at 3,000 (`query_cache/gap-v1.jsonl`; empty lists: "
                                f"{empty} of {len(gaps)} calls)")]))
    print(f"empty gap lists: {empty} of {len(gaps)}")


if __name__ == "__main__":
    main()
