"""Rung 4 diagnostics (plan "Degrau 4 [Q]", measures): sub-queries, per-facet reach, kept gold.

No model is run: reads runs/R2, runs/S-25 and runs/Q-a, Q-b, Q-c.
  1. the sub-queries of every dev question (Q-a/Q-b facets, Q-c free);
  2. for each vital non-safety fragment S-25 misses at 3,000 (results/rung4-diag-main.md): its rank in R2
     and its best rank in any sub-query list (top 30 reranked), for the facet and the free sub-queries;
  3. the questions complete in S-25 at 3,000 (scattered and controls) that a variant loses, per budget.

    python -I phase2/src/diag_rung4_reach.py   # writes results/rung4-diagnostics.md
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, BUDGETS, DECIDING, load_dev_questions  # noqa: E402

from pipeline import Manual, span_coverage  # noqa: E402

ROWS = {"Q-a": "facets", "Q-c": "free"}  # Q-b has Q-a's sub-queries


def load(row):
    lines = (A2_DIR / "runs" / row / "retrieval.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["id"]: r for r in map(json.loads, lines)}


def first_rank(ranked, frag, m):
    return next((i + 1 for i, c in enumerate(ranked)
                 if any(span_coverage(s, [m.units.span[c]]) >= 0.5 for s in frag["spans"])), None)


def main():
    m = Manual()
    qs = {q["id"]: q for q in load_dev_questions()}
    r2, s25 = load("R2"), load("S-25")
    runs = {r: load(r) for r in ("Q-a", "Q-b", "Q-c")}
    L = ["# Rung 4 diagnostics", "", "No model run; read from `runs/`. Ranks: position of the first window holding "
         "≥ 50% of one of the fragment's spans.", "", "## 1. Sub-queries (qwen3.5:9b, `query_cache/decomp-v1.jsonl`)", ""]
    for qid, q in qs.items():
        L.append(f"**{qid}** ({q['type']}): *{q['question']}*")
        for row, kind in ROWS.items():
            L.append(f"- {kind} ({row}{', Q-b' if row == 'Q-a' else ''}): "
                     + " · ".join(f"`{s}`" for s in runs[row][qid]["rankings"]["subqueries"]))
        L.append("")
    L += ["## 2. Reach of the sub-queries for S-25's main-channel misses at 3,000", "",
          "Best rank over the question's sub-query lists (each list = top 30 reranked against the sub-query); "
          "– = not in any top 30. Main channel at 3,000 holds 7–8 windows. The ranks are per single window; "
          "scoring uses the union of the selected text, so a fragment split across two windows can be got with "
          "no single window at a low rank (S09-F8 in Q-a: Table 3 completed by window F46 next to F45/F47).", "",
          "| Fragment | R2 rank | Best facet rank (Q-a/Q-b) | Best free rank (Q-c) | Got at 3,000: Q-a / Q-b / Q-c |",
          "|---|---|---|---|---|"]
    top7 = {k: 0 for k in ROWS}
    n = 0
    for qid, rec in s25.items():
        if rec["type"] != "scattered":
            continue
        missing = rec["budgets"][str(DECIDING)]["score"]["missing"]
        for f in qs[qid]["fragments"]:
            if f["id"] not in missing or not f["vital"] or f["safety"]:
                continue
            n += 1
            orig = [c for c, _ in r2[qid]["rankings"]["reranked"]] + r2[qid]["rankings"]["tail"]
            best = {}
            for row in ROWS:
                ranks = [first_rank([c for c, _ in lst], f, m) for lst in runs[row][qid]["rankings"]["per_query"].values()]
                ranks = [r for r in ranks if r]
                best[row] = min(ranks) if ranks else None
                top7[row] += bool(best[row] and best[row] <= 7)
            got = " / ".join("✓" if f["id"] not in runs[r][qid]["budgets"][str(DECIDING)]["score"]["missing"] else "✗"
                             for r in ("Q-a", "Q-b", "Q-c"))
            L.append(f"| {f['id']} | {first_rank(orig, f, m)} | {best['Q-a'] or '–'} | {best['Q-c'] or '–'} | {got} |")
    L += ["", f"In a sub-query's top 7: facets {top7['Q-a']}/{n}, free {top7['Q-c']}/{n}.", "",
          "## 3. Questions complete in S-25 that a variant loses", "", "| Row | Budget | Lost (missing fragments) |",
          "|---|---|---|"]
    for row, d in runs.items():
        for b in BUDGETS:
            lost = [f"{qid} ({', '.join(x.split('-')[1] for x in d[qid]['budgets'][str(b)]['score']['missing'])})"
                    for qid, rec in s25.items() if rec["type"] in ("scattered", "control")
                    and rec["budgets"][str(b)]["score"]["complete"] and not d[qid]["budgets"][str(b)]["score"]["complete"]]
            if lost:
                L.append(f"| {row} | {b:,} | {'; '.join(lost)} |")
    path = A2_DIR / "results" / "rung4-diagnostics.md"
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[L.index("## 2. Reach of the sub-queries for S-25's main-channel misses at 3,000"):]))


if __name__ == "__main__":
    main()
