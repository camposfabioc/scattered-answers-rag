"""Rung 5 diagnostics (plan "Degrau 5 [R]", measures). No model run: reads runs/S-25 and runs/R-a..R-d.

  1. rank of S-25's 20 vital misses at 3,000 in each variant's own ranking (main: 15 non-safety
     fragments, rank of the first window holding >= 50% of a span; safety channel: 5 warnings);
  2. how often the general warnings W01 and W09 are in the context at 3,000 (18 questions);
  3. fragments that S-25 gets at 3,000 and a variant loses.

    python -I phase2/src/diag_rung5.py   # writes results/rung5-diagnostics.md
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, DECIDING, load_dev_questions  # noqa: E402
from run_rung2 import combined_units  # noqa: E402

from config import TOC_JSON  # noqa: E402
from pipeline import Manual, span_coverage  # noqa: E402

ROWS = ("S-25", "R-a", "R-b", "R-c", "R-d")


def load(row):
    lines = (A2_DIR / "runs" / row / "retrieval.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["id"]: r for r in map(json.loads, lines)}


def main():
    m = Manual()
    toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
    offsets = m.tok(m.text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    u, prec, _ = combined_units(m, offsets, toc)
    wid = {p: f"W{n:02d}" for n, p in enumerate(sorted(prec, key=lambda p: u.span[p][0]), 1)}
    pid = {w: p for p, w in wid.items()}
    qs = {q["id"]: q for q in load_dev_questions()}
    runs = {r: load(r) for r in ROWS}
    s25 = runs["S-25"]

    def ranks(row, qid):
        r = runs[row][qid]["rankings"]
        if row == "S-25":
            r2 = load("R2")[qid]["rankings"]
            main = [c for c, _ in r2["reranked"]] + r2["tail"]
        else:
            main = [c for c, _ in r["main"]["reranked"]] + r["main"]["tail"]
        return main, [c for c, _ in r["safety_channel"]["reranked"]]

    first = lambda order, f: next((i + 1 for i, c in enumerate(order)
                                   if any(span_coverage(s, [u.span[c]]) >= 0.5 for s in f["spans"])), None)
    L = ["# Rung 5 diagnostics", "", "No model run; read from `runs/`. Ranks are per single unit (window or warning); "
         "scoring uses the union of the selected text.", "",
         "## 1. Rank of S-25's vital misses at 3,000 in each variant's ranking", "",
         "Main channel holds 7–8 windows at 3,000; the safety channel's share holds about 14–27 units.", "",
         "| Fragment | Channel | " + " | ".join(ROWS) + " |", "|---|---|" + "---|" * len(ROWS)]
    for qid, rec in s25.items():
        if rec["type"] != "scattered":
            continue
        for f in qs[qid]["fragments"]:
            if f["id"] not in rec["budgets"][str(DECIDING)]["score"]["missing"] or not f["vital"]:
                continue
            ch = "safety" if f["safety"] else "main"
            cells = []
            for row in ROWS:
                main, chan = ranks(row, qid)
                got = f["id"] not in runs[row][qid]["budgets"][str(DECIDING)]["score"]["missing"]
                cells.append(f"{first(chan if f['safety'] else main, f)}{' ✓' if got else ''}")
            L.append(f"| {f['id']} | {ch} | " + " | ".join(cells) + " |")
    L += ["", "✓ = retrieved at 3,000 in that row.", "",
          "## 2. General warnings in the context at 3,000 (questions out of 18)", "",
          "| Row | W01 (§1.2) | W09 (§1.4 opening) |", "|---|---|---|"]
    for row in ROWS:
        n = {w: sum(span_coverage({"start": u.span[pid[w]][0], "end": u.span[pid[w]][1]},
                                  r["budgets"][str(DECIDING)]["ranges"]) >= 0.5 for r in runs[row].values())
             for w in ("W01", "W09")}
        L.append(f"| {row} | {n['W01']} | {n['W09']} |")
    L += ["", "## 3. Vital fragments S-25 gets at 3,000 and a variant loses", "",
          "| Row | Lost |", "|---|---|"]
    for row in ROWS[1:]:
        lost = [x for qid, rec in s25.items() for x in runs[row][qid]["budgets"][str(DECIDING)]["score"]["missing"]
                if x not in rec["budgets"][str(DECIDING)]["score"]["missing"]
                and next(f for f in qs[qid]["fragments"] if f["id"] == x)["vital"]]
        L.append(f"| {row} | {', '.join(lost) or '–'} |")
    path = A2_DIR / "results" / "rung5-diagnostics.md"
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
