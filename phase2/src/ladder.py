"""Step 3 ladder table: metrics per row and budget, and the pre-registered keep/drop rule.

    python -I phase2/src/ladder.py OUT.md INCUMBENT ROW [ROW ...] [--ref ROW ...]

Rules applied mechanically (step3-preregistration.md):
  §4  keep if (a) complete@3000 +1 and safety@3000 not lower, or (b) complete equal and
      safety +3 with gains in >= 2 questions;
  §5.1 controls 5/5 at 3,000 and 1,500;
  §8  veto at 1,500: complete -2 or safety -3 against the incumbent.
The noise proxy (§6.5) counts Table 1 rows in the context that are not gold for the question.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUDGETS, CHECK, DECIDING, RUNS_DIR  # noqa: E402

from pipeline import span_coverage  # noqa: E402

GOLD_COVER = 0.5  # same 50% rule as fragment scoring


def load(row):
    d = RUNS_DIR / row
    recs = [json.loads(x) for x in (d / "retrieval.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    return recs, json.loads((d / "config.json").read_text(encoding="utf-8"))


def table1_rows():
    """Spans of the precaution rows (Table 1), as built for rung 1 (runs/I-a/config.json)."""
    _, cfg = load("I-a")
    return [tuple(v["span"]) for v in cfg["units"].values() if v["kind"] == "row"]


def noise(rec, budget, rows, gold_by_q):
    """Table 1 rows with >= 50% of their characters in the context and not gold for the question."""
    ranges = rec["budgets"][str(budget)]["ranges"]
    n = 0
    for a, b in rows:
        if span_coverage({"start": a, "end": b}, ranges) < 0.5:
            continue
        gold = any(span_coverage(s, [(a, b)]) >= GOLD_COVER for s in gold_by_q[rec["id"]])
        n += not gold
    return n


def summary(recs, budget):
    sc = [r for r in recs if r["type"] == "scattered"]
    ct = [r for r in recs if r["type"] == "control"]
    s = lambda k: sum(r["budgets"][str(budget)]["score"][k] for r in sc)
    return {"complete": sum(r["budgets"][str(budget)]["score"]["complete"] for r in sc),
            "vital": s("vital_retrieved"), "vital_n": s("vital"),
            "safety": s("safety_retrieved"), "safety_n": s("safety"),
            "controls": sum(r["budgets"][str(budget)]["score"]["complete"] for r in ct),
            "tokens": round(sum(r["budgets"][str(budget)]["tokens"] for r in sc) / len(sc)),
            "per_q_safety": {r["id"]: r["budgets"][str(budget)]["score"]["safety_retrieved"] for r in sc}}


def decide(new, inc):
    """Pre-registered rule against the incumbent. Returns (keep, reasons)."""
    n3, i3, n15, i15 = new[DECIDING], inc[DECIDING], new[CHECK], inc[CHECK]
    gains = sum(n3["per_q_safety"][q] > i3["per_q_safety"][q] for q in i3["per_q_safety"])
    a = n3["complete"] >= i3["complete"] + 1 and n3["safety"] >= i3["safety"]
    b = n3["complete"] == i3["complete"] and n3["safety"] >= i3["safety"] + 3 and gains >= 2
    why = []
    if not (a or b):
        why.append(f"§4 not met (complete {n3['complete']} vs {i3['complete']}, safety {n3['safety']} vs "
                   f"{i3['safety']}, questions with a safety gain {gains})")
    if n3["controls"] < 5 or n15["controls"] < 5:
        why.append(f"§5.1 controls {n3['controls']}/5 @3000, {n15['controls']}/5 @1500")
    if n15["complete"] <= i15["complete"] - 2 or n15["safety"] <= i15["safety"] - 3:
        why.append(f"§8 veto @1500 (complete {n15['complete']} vs {i15['complete']}, safety {n15['safety']} vs {i15['safety']})")
    return not why, why or [f"§4 ({'a' if a else 'b'}) met; constraints and 1,500 check pass"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("incumbent")
    ap.add_argument("rows", nargs="+")
    ap.add_argument("--ref", nargs="*", default=[], help="reference or diagnostic rows (no decision)")
    args = ap.parse_args()

    from common import load_dev_questions
    questions = {q["id"]: q for q in load_dev_questions()}
    gold_by_q = {qid: [s for f in q["fragments"] for s in f["spans"]] for qid, q in questions.items()}
    rows = table1_rows()
    all_rows = [args.incumbent] + args.rows + args.ref
    data = {r: load(r) for r in all_rows}
    summ = {r: {b: summary(data[r][0], b) for b in BUDGETS} for r in all_rows}

    L = [f"# Step 3 ladder: {', '.join(args.rows)} against {args.incumbent}", "",
         "Dev questions only (10 scattered, 5 control). Complete = every vital fragment retrieved (50% rule). "
         "Noise = Table 1 rows in the context that are not gold for the question, mean per scattered question. "
         "Ceiling = perfect retriever on the same units and fill rule. Rows marked (ref) do not take part in the decision.", ""]
    L += ["| Row | Budget | Complete | Ceiling | Vital | Safety | Controls | Tokens | Noise |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in all_rows:
        recs, cfg = data[r]
        sc = [x for x in recs if x["type"] == "scattered"]
        ceil = cfg.get("ceiling")
        for b in BUDGETS:
            s = summ[r][b]
            c = (f"{sum(ceil[x['id']]['complete'][str(b)] for x in sc)}/10" if ceil else "–")
            nz = sum(noise(x, b, rows, gold_by_q) for x in sc) / len(sc)
            tag = " (ref)" if r in args.ref else ""
            L.append(f"| {r}{tag} | {b:,} | {s['complete']}/10 | {c} | {s['vital']}/{s['vital_n']} | "
                     f"{s['safety']}/{s['safety_n']} | {s['controls']}/5 | {s['tokens']:,} | {nz:.1f} |")
    L += ["", "## Decision (pre-registered rule, against " + args.incumbent + ")", ""]
    for r in args.rows:
        keep, why = decide(summ[r], summ[args.incumbent])
        L.append(f"- **{r}: {'KEEP' if keep else 'DROP'}**: " + "; ".join(why))
    L += ["", f"## Missing vital fragments at {DECIDING:,} (scattered)", "",
          "| Question | " + " | ".join(all_rows) + " |", "|---|" + "---|" * len(all_rows)]
    for qid, q in questions.items():
        if q["type"] != "scattered":
            continue
        vital = {f["id"] for f in q["fragments"] if f["vital"]}
        safety = {f["id"] for f in q["fragments"] if f["safety"]}
        cells = []
        for r in all_rows:
            rec = next(x for x in data[r][0] if x["id"] == qid)
            miss = [m for m in rec["budgets"][str(DECIDING)]["score"]["missing"] if m in vital]
            cells.append("✓" if not miss else ", ".join(f"**{m.split('-')[1]}**" if m in safety else m.split("-")[1]
                                                        for m in miss))
        L.append(f"| {qid} | " + " | ".join(cells) + " |")
    L += ["", "Safety fragments in bold.", "", "## Cost", "",
          "| Row | Units | Query s (mean / max) | Index s | Torch peak GiB |", "|---|---|---|---|---|"]
    for r in all_rows:
        cfg = data[r][1]
        t = cfg.get("timing", {})
        L.append(f"| {r} | {cfg.get('n_units', cfg.get('n_chunks', '–'))} | {t.get('query_seconds_mean', '–')} / "
                 f"{t.get('query_seconds_max', '–')} | {t.get('index_seconds', '–')} | {t.get('torch_peak_gib', '–')} |")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
