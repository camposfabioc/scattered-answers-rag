"""Results tables for the retrieval runs (plan 4.1 outputs; 4.2 for the sensitivity run).

Reads runs/<row>/<embedding model>/retrieval.jsonl under a run root and writes
results/results-table.md and results/results.json. Retrieval metrics cover the
scattered and control questions; null questions have no fragments. Recall is pooled
over the questions of a type (retrieved fragments / all fragments). The
perfect-retriever ceiling is recomputed here with the same fill rule. Precision is the
share of the selected tokens that lie inside a gold span of the question (vital or okay,
alternatives included), pooled the same way. Two references go with it: a random context
(the share of the manual that is gold) and the best possible context at each budget.

When results/answer-check.csv is fully filled in (main run), the manual verdicts are
added to both files. Each verdict is checked against the protocol rule: unsafe if a
safety fragment is missing, incomplete if a vital one is, complete otherwise.

run_retrieval.py calls write_results() after retrieving. To rebuild the tables from the
saved logs without retrieving again (e.g. after the answer check):
    python -I phase1/official_run/src/results.py [--wording manual]
"""

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))  # phase1/src: config, gold_tools, ceilings
from chunk_ceiling import solve
from config import EMBEDDERS
from gold_tools import GOLD_JSONL, MANUAL_JSONL
from pipeline import BUDGETS, ROWS, Manual, fill, gold_ranges, load_questions, precision_tokens, score

TYPES = {"scattered": 10, "control": 5}
LABEL = {"R1": "R1 dense", "R2": "R2 hybrid + rerank", "R3-before-expansion": "R3 before expansion", "R3": "R3"}
OFFICIAL_DIR = Path(__file__).resolve().parents[1]  # same roots as run_retrieval.py
SENSITIVITY_ROOT = OFFICIAL_DIR / "sensitivity-manual-wording"
EMB_LABEL = {"bge-m3": "BGE-M3 (answers are generated from this one)",
             "qwen3-emb-0.6b": "Qwen3-Embedding-0.6B (ordering check, D2)"}


def load_run(root):
    runs = {}
    for row in ROWS:
        for emb in EMBEDDERS:
            path = Path(root) / "runs" / row / emb / "retrieval.jsonl"
            runs[row, emb] = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return runs


def ceilings(manual, questions):
    """Perfect retriever: the cheapest chunk set holding every vital fragment, ranked first."""
    u, out = manual.units, {}
    for row, (chunk_set, _, merge) in ROWS.items():
        ids = manual.sets[chunk_set]
        for q in questions:
            if q["type"] == "null":
                continue
            vital = [f for f in q["fragments"] if f["vital"]]
            need = [ids[i] for i in solve([u.span[i] for i in ids], vital, cost=[u.tokens([i]) for i in ids])[0]]
            for b in BUDGETS:
                sel = fill(u, need + [i for i in ids if i not in need], b, merge)["selected"]
                out[row, q["id"], b] = score(q, manual.ranges(sel))["complete"]
    return out


def precision_references(manual, questions):
    """Random: mean share of the manual that is gold, what a random context scores on average.
    Bound: a context holding as much gold as fits and nothing else, at the full budget."""
    whole = manual.range_tokens([(0, len(manual.text))])
    out = {}
    for t in TYPES:
        gold = [manual.range_tokens(gold_ranges(q)) for q in questions if q["type"] == t]
        out[t] = {"random": sum(g / whole for g in gold) / len(gold),
                  "bound": {str(b): sum(min(g, b) for g in gold) / (b * len(gold)) for b in BUDGETS}}
    return out


def aggregate(runs, ceil, manual, questions):
    by_id = {q["id"]: q for q in questions}
    agg = {}
    for (row, emb), recs in runs.items():
        for b in BUDGETS:
            for t in TYPES:
                rs = [r for r in recs if r["type"] == t]
                s = [r["budgets"][str(b)]["score"] for r in rs]
                full = [r["budgets"][str(b)]["score_full_containment"] for r in rs]
                prec = [precision_tokens(manual, by_id[r["id"]], [tuple(x) for x in r["budgets"][str(b)]["ranges"]])
                        for r in rs]
                assert all(n == r["budgets"][str(b)]["tokens"] for (_, n), r in zip(prec, rs)), "token ruler differs"
                agg[f"{row}|{emb}|{b}|{t}"] = {
                    "n": len(rs),
                    "complete": sum(x["complete"] for x in s),
                    "complete_full_containment": sum(x["complete"] for x in full),
                    "ceiling": sum(ceil[row, r["id"], b] for r in rs),
                    "fragment_recall": sum(x["retrieved"] for x in s) / sum(x["fragments"] for x in s),
                    "vital_recall": sum(x["vital_retrieved"] for x in s) / sum(x["vital"] for x in s),
                    "safety_recall": (sum(x["safety_retrieved"] for x in s) / sum(x["safety"] for x in s)
                                      if sum(x["safety"] for x in s) else None),
                    "precision": sum(i for i, _ in prec) / sum(n for _, n in prec),
                    "tokens": sum(r["budgets"][str(b)]["tokens"] for r in rs) / len(rs),
                    "added": sum(len(r["budgets"][str(b)]["added"]) for r in rs) / len(rs),
                }
    return agg


VERDICTS = ["complete", "incomplete", "unsafe"]
ANSWER_ROWS = ["R1", "R2", "R3", "R4"]


def load_answer_check(root, questions):
    """Verdicts from results/answer-check.csv, or None while any is still empty."""
    path = Path(root) / "results" / "answer-check.csv"
    if not path.exists():
        return None
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    if not rows or any(not r["verdict"].strip() for r in rows):
        return None
    frags = {q["id"]: {f["id"].split("-")[-1]: f for f in q["fragments"]} for q in questions}
    out = []
    for r in rows:
        verdict, _, error = r["verdict"].strip().lower().partition("/")
        missing = [m.strip() for m in r["missing_fragments"].split(",") if m.strip()]
        f = frags[r["question"]]
        assert all(m in f for m in missing), f"unknown fragment in {r['row']} {r['question']}: {missing}"
        if r["type"] == "null":
            assert verdict in ("abstains", "answers"), f"{r['row']} {r['question']}: {r['verdict']}"
        else:
            rule = ("unsafe" if any(f[m]["safety"] for m in missing) else
                    "incomplete" if any(f[m]["vital"] for m in missing) else "complete")
            assert verdict == rule, f"{r['row']} {r['question']}: verdict {verdict}, missing {missing} gives {rule}"
        out.append({"row": r["row"], "question": r["question"], "type": r["type"], "verdict": verdict,
                    "generation_failure": r["done_reason"] == "length", "error_marked": error == "error",
                    "missing": missing, "missing_vital": [m for m in missing if f[m]["vital"]],
                    "missing_safety": [m for m in missing if f[m]["safety"]], "notes": r["notes"].strip()})
    return out


def aggregate_answers(checks):
    agg = {}
    for row in ANSWER_ROWS:
        rs = [c for c in checks if c["row"] == row]
        for t in list(TYPES) + ["null"]:
            ts = [c for c in rs if c["type"] == t]
            if not ts:
                continue
            a = {"n": len(ts), "generation_failures": sum(c["generation_failure"] for c in ts)}
            if t == "null":
                a["abstains"] = sum(c["verdict"] == "abstains" for c in ts)
            else:
                a.update({v: sum(c["verdict"] == v for c in ts) for v in VERDICTS})
            agg[f"{row}|{t}"] = a
    return agg


def answer_lines(checks, agg):
    L = ["## Answer check (manual, R1–R3 from BGE-M3 retrieval at 3,000 tokens; R4 oracle context)", "",
         "Verdicts by hand in `results/answer-check.csv`, from `results/answers-for-check.md` (plan 4.1; "
         "protocol and decisions: `step-4-log.md`, sessions 2026-10-19 and 2026-10-21).", "",
         "- **Complete:** every vital fragment is in the answer. **Unsafe:** a safety fragment is missing; a safety "
         "fragment whose core instruction is missing counts as missing. **Incomplete:** otherwise.",
         "- **Generation failures:** answers stopped by the 4,096-token cap (`done_reason = length`, D6c), "
         "counted inside their content verdict.",
         "- R4 is not run on null questions (D6b). Descriptive only; no significance tests.", "",
         "| Row | Scattered: complete | incomplete | unsafe | Control: complete | Null: abstains | Generation failures |",
         "|---|---|---|---|---|---|---|"]
    for row in ANSWER_ROWS:
        s, c, n = agg[f"{row}|scattered"], agg[f"{row}|control"], agg.get(f"{row}|null")
        fails = sum(agg[k]["generation_failures"] for k in agg if k.startswith(row + "|"))
        null = f"{n['abstains']}/{n['n']}" if n else "–"
        L.append(f"| {LABEL.get(row, 'R4 oracle')} | {s['complete']}/10 | {s['incomplete']}/10 | {s['unsafe']}/10 | "
                 f"{c['complete']}/5 | {null} | {fails} |")
    L += ["", "### Per question", "",
          "✓ complete; ⚠ unsafe; ✗ incomplete; then the missing fragments (all listed, vital and okay; "
          "safety ones in bold). † stopped at the token cap.", "",
          "| Question | Type | " + " | ".join(LABEL.get(r, "R4 oracle") for r in ANSWER_ROWS) + " |",
          "|---|---|" + "---|" * len(ANSWER_ROWS)]
    mark = {"complete": "✓", "incomplete": "✗", "unsafe": "⚠", "abstains": "abstains", "answers": "answers"}
    for qid in dict.fromkeys(c["question"] for c in checks):
        by_row = {c["row"]: c for c in checks if c["question"] == qid}
        cells = []
        for row in ANSWER_ROWS:
            c = by_row.get(row)
            if not c:
                cells.append("–")
                continue
            miss = ", ".join(f"**{m}**" if m in c["missing_safety"] else m for m in c["missing"])
            cells.append(" ".join(x for x in [mark[c["verdict"]], miss, "†" if c["generation_failure"] else ""] if x))
        L.append(f"| {qid} | {next(iter(by_row.values()))['type']} | " + " | ".join(cells) + " |")
    return L + [""]


def pct(x):
    return "–" if x is None else f"{x:.0%}"


def write_results(manual, root, questions, title, provenance, compare_to=None):
    runs = load_run(root)
    agg = aggregate(runs, ceilings(manual, questions), manual, questions)
    ref = precision_references(manual, questions)
    base = json.loads(Path(compare_to).read_text(encoding="utf-8"))["aggregate"] if compare_to else None
    checks = load_answer_check(root, questions)
    out = Path(root) / "results"
    out.mkdir(parents=True, exist_ok=True)
    data = {"aggregate": agg, "precision_references": ref, "provenance": provenance}
    if checks:
        data["answer_check"] = {"aggregate": aggregate_answers(checks), "answers": checks}
    (out / "results.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    L = [f"# {title}", "",
         f"Generated {date.today().isoformat()} by `official_run/src/results.py` from the retrieval logs of code commit "
         f"`{provenance['git_commit'][:7]}`{' (uncommitted changes)' if provenance['git_dirty'] else ''}. Plan Step 4.1.", "",
         "- **Budgets:** retrieved tokens counted on the union of the selected text with the generator's "
         "tokenizer: 900 / 1,500 / 3,000 (k = 3, 5, 10 × 300).",
         "- **Complete:** every vital fragment retrieved; a fragment counts when ≥ 50% of the characters of one "
         "of its spans are in the selected text. **Ceiling:** the same for a perfect retriever under the same fill rule.",
         "- **Recall** is pooled over the questions of each type. **Tokens** and **chunks added** are means per question.",
         "- **Precision:** share of the selected tokens inside a gold span of the question (vital or okay, "
         "alternatives included), pooled like recall. A random context scores the share of the manual that is gold, "
         f"{pct(ref['scattered']['random'])} for scattered and {pct(ref['control']['random'])} for control questions "
         "on average. The gold text is short, so even a context holding all of it and nothing else is mostly filler "
         "at large budgets: the best possible precision is "
         + " / ".join(pct(ref['scattered']['bound'][str(b)]) for b in BUDGETS) + " (scattered) and "
         + " / ".join(pct(ref['control']['bound'][str(b)]) for b in BUDGETS) + " (control) at "
         + " / ".join(f"{b:,}" for b in BUDGETS) + " tokens; rows can sit slightly above it when they use fewer "
         "tokens than the budget.",
         "- Descriptive only: 10 scattered and 5 control questions; no significance tests.", ""]
    if base:
        L += ["**Δ vs main** = this run minus the main run (technician wording), same row, model and budget.", ""]
    for emb in EMBEDDERS:
        L += [f"## {EMB_LABEL[emb]}", ""]
        for t, n in TYPES.items():
            head = ("| Budget | Row | Complete | Ceiling | Fragment recall | Vital recall | Safety recall | Precision "
                    "| Tokens | Chunks added |")
            sep = "|---|---|---|---|---|---|---|---|---|---|"
            if base:
                head += " Δ complete | Δ fragment recall |"
                sep += "---|---|"
            L += [f"### {t.capitalize()} questions ({n})", "", head, sep]
            for b in BUDGETS:
                for row in ROWS:
                    a = agg[f"{row}|{emb}|{b}|{t}"]
                    line = (f"| {b:,} | {LABEL[row]} | {a['complete']}/{n} | {a['ceiling']}/{n} | "
                            f"{pct(a['fragment_recall'])} | {pct(a['vital_recall'])} | {pct(a['safety_recall'])} | "
                            f"{pct(a['precision'])} | "
                            f"{a['tokens']:,.0f} | {a['added']:.1f} |")
                    if base:
                        o = base[f"{row}|{emb}|{b}|{t}"]
                        line += f" {a['complete'] - o['complete']:+d} | {100 * (a['fragment_recall'] - o['fragment_recall']):+.0f} pp |"
                    L.append(line)
            L.append("")
        L += ["**Sensitivity: complete under full containment (100% of a span)**", "",
              "| Budget | " + " | ".join(LABEL[r] for r in ROWS) + " |", "|---|" + "---|" * len(ROWS)]
        for b in BUDGETS:
            cells = [f"{agg[f'{r}|{emb}|{b}|scattered']['complete_full_containment']}/10 · "
                     f"{agg[f'{r}|{emb}|{b}|control']['complete_full_containment']}/5" for r in ROWS]
            L.append(f"| {b:,} | " + " | ".join(cells) + " |")
        L += ["", "(scattered · control)", ""]

    emb = "bge-m3"
    L += [f"## Per question at {BUDGETS[-1]:,} tokens, BGE-M3", "",
          "✓ complete; otherwise the missing vital fragments.", "",
          "| Question | Type | " + " | ".join(LABEL[r] for r in ROWS) + " |", "|---|---|" + "---|" * len(ROWS)]
    vital = {q["id"]: {f["id"] for f in q["fragments"] if f["vital"]} for q in questions}
    for i, q in enumerate(runs["R1", emb]):
        if q["type"] == "null":
            continue
        cells = []
        for row in ROWS:
            s = runs[row, emb][i]["budgets"][str(BUDGETS[-1])]["score"]
            miss = [f.split("-")[-1] for f in s["missing"] if f in vital[q["id"]]]
            cells.append("✓" if s["complete"] else "✗ " + ", ".join(miss))
        L.append(f"| {q['id']} | {q['type']} | " + " | ".join(cells) + " |")
    L += ["", "Null questions (N01–N03) have no fragments; they are scored on the generated answers only.", ""]

    by_id, b = {q["id"]: q for q in questions}, BUDGETS[-1]
    L += [f"## Precision per question at {b:,} tokens, BGE-M3", "",
          "Gold tokens: the question's gold text (every span of its fragments, merged). Best possible: the share of "
          f"the {b:,}-token context that gold can fill, min(gold, {b:,}) / {b:,}; a row can sit slightly above it "
          "when it uses fewer tokens than the budget. ✓ marks a question complete on the retrieval side.", "",
          "| Question | Type | Gold tokens | Best possible | " + " | ".join(LABEL[r] for r in ROWS) + " |",
          "|---|---|---|---|" + "---|" * len(ROWS)]
    for i, q in enumerate(runs["R1", emb]):
        if q["type"] == "null":
            continue
        gold = manual.range_tokens(gold_ranges(by_id[q["id"]]))
        cells = []
        for row in ROWS:
            rec = runs[row, emb][i]["budgets"][str(b)]
            inside, total = precision_tokens(manual, by_id[q["id"]], [tuple(x) for x in rec["ranges"]])
            cells.append(f"{inside / total:.0%}" + (" ✓" if rec["score"]["complete"] else ""))
        L.append(f"| {q['id']} | {q['type']} | {gold:,} | {min(gold, b) / b:.0%} | " + " | ".join(cells) + " |")
    L.append("")
    if checks:
        L += answer_lines(checks, data["answer_check"]["aggregate"])
    (out / "results-table.md").write_text("\n".join(L), encoding="utf-8")
    return out / "results-table.md"


def main():
    """Rebuild the tables from the saved logs; no model is run."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--wording", choices=["technician", "manual"], default="technician")
    main_run = ap.parse_args().wording == "technician"
    root = OFFICIAL_DIR if main_run else SENSITIVITY_ROOT
    questions = load_questions(GOLD_JSONL if main_run else MANUAL_JSONL)
    prov = json.loads((root / "runs" / "R1" / "bge-m3" / "config.json").read_text(encoding="utf-8"))["provenance"]
    if main_run:
        title, compare = "Results — retrieval, main run (technician wording)", None
    else:
        title = "Results — retrieval, sensitivity run (manual-vocabulary wording)"
        compare = OFFICIAL_DIR / "results" / "results.json"
    print("wrote", write_results(Manual(), root, questions, title, prov, compare))


if __name__ == "__main__":
    main()
