"""Rung 4 design diagnostic (prereg §10.5): where the main channel loses S-25's non-safety misses.

Reads runs/R2 (main ranking) and runs/S-25 (incumbent selection at 3,000); runs no model.
For each vital non-safety fragment S-25 misses at 3,000: the R2 rank of the first window that
holds >= 50% of one of its spans. For the same questions: the main windows S-25 selected, their
section and how many gold characters they hold.

    python -I phase2/src/diag_rung4_main.py   # writes results/rung4-diag-main.md
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, DECIDING, load_dev_questions   # noqa: E402

from pipeline import Manual, gold_ranges, span_coverage    # noqa: E402

HEADING = re.compile(r"^#+ \*\*(\d+(?:\.\d+)*)\b", re.M)


def load(row):
    lines = (A2_DIR / "runs" / row / "retrieval.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["id"]: r for r in map(json.loads, lines)}


def main():
    m = Manual()
    heads = [(h.start(), h.group(1)) for h in HEADING.finditer(m.text)]
    section = lambda pos: next((s for p, s in reversed(heads) if p <= pos), "–")
    qs = {q["id"]: q for q in load_dev_questions()}
    r2, s25 = load("R2"), load("S-25")
    out = ["# Rung 4 design diagnostic: main-channel misses of S-25 at 3,000", "",
           "Prereg §10.5 diagnosis, made before rung 4's variants are written. No model is run: "
           "R2's main ranking (`runs/R2`) and S-25's selection (`runs/S-25`). "
           "Rank = R2 rank of the first window holding ≥ 50% of one of the fragment's spans.", ""]
    rows, windows = [], []
    for qid, rec in s25.items():
        if rec["type"] != "scattered":
            continue
        b, q = rec["budgets"][str(DECIDING)], qs[qid]
        miss = [f for f in q["fragments"] if f["id"] in b["score"]["missing"] and f["vital"] and not f["safety"]]
        if not miss:
            continue
        rk = r2[qid]["rankings"]
        ranked = [c for c, _ in rk["reranked"]] + rk["tail"]
        mains = [c for c, s in zip(b["selected"], b["source"]) if s == "main"]
        for f in miss:
            rank = next((i + 1 for i, c in enumerate(ranked)
                         if any(span_coverage(s, [m.units.span[c]]) >= 0.5 for s in f["spans"])), None)
            rows.append(f"| {f['id']} | {rank} | §{f['spans'][0]['section']} | {f['what']} |")
        g = gold_ranges(q)
        windows.append(f"\n**{qid}** ({len(mains)} main windows, {b['main_tokens']} tokens of {b['main_limit']}): "
                       f"*{q['question']}*\n\n| R2 rank | Window | Section | Gold chars |\n|---|---|---|---|")
        for c in mains:
            a, e = m.units.span[c]
            gold = sum(max(0, min(e, y) - max(a, x)) for x, y in g)
            windows.append(f"| {ranked.index(c) + 1} | {c} | §{section(a)} | {gold} |")
    out += ["## Vital non-safety fragments missed at 3,000", "",
            "| Fragment | R2 rank | Section | What |", "|---|---|---|---|", *rows, "",
            "## Main windows S-25 selects at 3,000 in those questions", *windows, ""]
    path = A2_DIR / "results" / "rung4-diag-main.md"
    path.write_text("\n".join(out), encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main()
