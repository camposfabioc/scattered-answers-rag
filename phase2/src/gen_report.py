"""Step 4 ladder table: judge v2 verdicts, diagnostics and the keep rule (step4-preregistration.md).

    python -I phase2/src/gen_report.py OUT.md ROW [ROW ...] [--incumbent ROW] [--refs]

A ROW is a Step 4 generation run: answers in runs/<ROW>/answers.jsonl, judge labels in
eval/labels-v2/triage-<ROW>.jsonl (the judge tag is the row name); ROW@TAG reads the labels of
judge run TAG instead (the second judge run on close calls, D3). --refs adds the A1 rows R2
and R4: their answers, the frozen judge's labels from the development pass with the frozen
prompt (labels-v2/dev-dev4.jsonl, the same judge settings), and the A1 manual verdicts.

Per row (prereg §3): scattered complete / incomplete / unsafe, controls complete, nulls
abstaining (the decision); and, not deciding, judge vital and safety pairs present, Table 1
noise by the A1 60% copy rule (failure_analysis.py C2: rows in the context that are not gold
for the question and that the answer reproduces; gold rows reproduced), answer length,
generation failures, LLM calls and seconds per question, peak VRAM.

With --incumbent, every other row is checked mechanically against it (prereg §4, §5):
kept if (a) complete +1 and unsafe not higher, or (b) complete equal and unsafe -2; and
controls 5/5, nulls 3/3, generation failures not above the incumbent. A pass that rests on a
+1 complete, or on (b), is flagged for the second judge run (close call, D3). Constraint
failures flagged by the judge are listed for the author's check on the answer (prereg §5.1).
"""

import argparse
import json
import statistics
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import A2_DIR, DEV_JSONL, RUNS_DIR, load_dev_questions  # noqa: E402

sys.path.insert(0, str(A2_DIR / "eval"))
import judge2                                                       # noqa: E402  (read-only use)
from config import PARSED_MD                                        # noqa: E402
from failure_analysis import REPRODUCED, Analysis                   # noqa: E402
from results import load_answer_check                               # noqa: E402

OFFICIAL_DIR = judge2.OFFICIAL_DIR
REFS = {"R2": OFFICIAL_DIR / "runs/R2/bge-m3/answers.jsonl", "R4": OFFICIAL_DIR / "runs/R4/answers.jsonl"}
TABLE1 = Analysis.table1_rows(SimpleNamespace(m=SimpleNamespace(text=PARSED_MD.read_text(encoding="utf-8"))))


def load_jsonl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def table1_noise(q, a):
    """(unrelated rows in context, unrelated reproduced, gold rows in context, gold reproduced)."""
    spans = [s for f in q["fragments"] for s in f["spans"]]
    c = [0, 0, 0, 0]
    for start, end, text in TABLE1:
        if not any(start < b and end > a0 for a0, b in a["ranges"]):
            continue
        g = 2 if any(s["start"] < end and s["end"] > start for s in spans) else 0
        c[g] += 1
        c[g + 1] += Analysis.share(text, a["answer"]) >= REPRODUCED
    return c


def load_row(name, gold, questions, manual):
    if name in REFS:
        answers = load_jsonl(REFS[name])
        lines = [l for l in load_jsonl(judge2.LABELS_DIR / "dev-dev4.jsonl") if l["set"] == "main" and l["row"] == name]
        config = {}
        human = {c["question"]: c["verdict"] for c in manual if c["row"] == name}
    else:
        row, _, tag = name.partition("@")      # ROW@TAG: the answers of ROW with judge run TAG (D3 second run)
        answers = load_jsonl(RUNS_DIR / row / "answers.jsonl")
        lines = load_jsonl(judge2.LABELS_DIR / f"triage-{tag or row}.jsonl")
        config = json.loads((RUNS_DIR / row / "generation-config.json").read_text(encoding="utf-8"))
        human = {}
    verdicts = {k[2]: v["judge"] for k, v in judge2.answer_verdicts(lines, gold).items()}
    qs = {q["id"]: q for q in questions}
    sc = [a for a in answers if a["type"] == "scattered"]
    pairs = [l for l in lines if l["fid"] and l["type"] == "scattered"]
    noise = [table1_noise(qs[a["id"]], a) for a in sc]
    count = lambda t, v: sum(verdicts.get(a["id"]) == v for a in answers if a["type"] == t)
    return {
        "name": name, "verdicts": verdicts, "human": human, "answers": {a["id"]: a for a in answers},
        "complete": count("scattered", "complete"), "incomplete": count("scattered", "incomplete"),
        "unsafe": count("scattered", "unsafe"), "controls": count("control", "complete"),
        "n_controls": sum(a["type"] == "control" for a in answers),
        "nulls": count("null", "abstains"), "n_nulls": sum(a["type"] == "null" for a in answers),
        "vital": sum(l["label"] == "present" for l in pairs), "vital_n": len(pairs),
        "safety": sum(l["label"] == "present" for l in pairs if l["safety"]),
        "safety_n": sum(l["safety"] for l in pairs),
        "noise_other": sum(n[1] for n in noise), "noise_other_ctx": sum(n[0] for n in noise),
        "gold_rows": sum(n[3] for n in noise), "gold_rows_ctx": sum(n[2] for n in noise),
        "words": statistics.median(len(a["answer"].split()) for a in answers),
        "failures": sum(a["done_reason"] == "length" for a in answers),
        # LLM calls and seconds per question include rung 3's G1 checks (G3 is not an LLM call)
        "calls": statistics.mean(1 + a.get("g1_calls", 0) for a in answers),
        "seconds": statistics.mean(a["seconds"] + a.get("g1_seconds", 0) for a in answers) if "seconds" in answers[0] else None,
        "g3_appended": sum(len(a.get("g3_appended", [])) for a in answers),
        "vram": config.get("peak_vram_mib"),
    }


def keep_rule(r, inc):
    """Prereg §4 and §5 (5.1 by the judge, 5.2); returns (decision, notes)."""
    dc, du = r["complete"] - inc["complete"], r["unsafe"] - inc["unsafe"]
    a, b = dc >= 1 and du <= 0, dc == 0 and du <= -2
    notes, broken = [], []
    if r["controls"] < r["n_controls"]:
        # counts only: which question was flagged is a per-question label (prereg §11)
        broken.append(f"controls {r['controls']}/{r['n_controls']}")
    if r["nulls"] < r["n_nulls"]:
        broken.append(f"nulls {r['nulls']}/{r['n_nulls']}")
    if r["failures"] > inc["failures"]:
        broken.append(f"generation failures {r['failures']} > {inc['failures']}")
    if not (a or b):
        return "DROP: §4 not met", notes + broken
    if broken:
        return "REJECT unless the author's check clears it (§5.1)", ["judge flags: " + "; ".join(broken)]
    if (a and dc == 1) or b:
        notes.append("close call: second judge run required (D3)")
    return "KEEP (" + ("a" if a else "b") + ")", notes


def fmt(x, n=None):
    return "–" if x is None else f"{x}/{n}" if n is not None else (f"{x:.1f}" if isinstance(x, float) else str(x))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("rows", nargs="*")
    ap.add_argument("--incumbent")
    ap.add_argument("--refs", action="store_true")
    args = ap.parse_args()
    questions = load_dev_questions(DEV_JSONL)
    gold = {q["id"]: q for q in questions}
    manual = load_answer_check(OFFICIAL_DIR, questions)
    names = (["R2", "R4"] if args.refs else []) + args.rows
    rows = {n: load_row(n, gold, questions, manual) for n in names}
    inc = rows.get(args.incumbent)

    L = ["| Row | Complete | Incomplete | Unsafe | Controls | Nulls | Vital pairs | Safety pairs | "
         "Unrelated T1 rows reproduced (in context) | Gold T1 rows reproduced (in context) | Median words | "
         "Gen. failures | LLM calls / question | s / question | Warnings appended (G3) | Peak VRAM MiB | Decision |",
         "|" + "---|" * 17]
    for n, r in rows.items():
        dec = "reference (A1)" if n in REFS else "incumbent" if n == args.incumbent else ""
        if inc and n not in REFS and n != args.incumbent:
            dec, notes = keep_rule(r, inc)
            dec += "".join(f"; {x}" for x in notes)
        L.append(f"| {n} | {r['complete']} | {r['incomplete']} | {r['unsafe']} | {fmt(r['controls'], r['n_controls'])} | "
                 f"{fmt(r['nulls'], r['n_nulls'])} | {fmt(r['vital'], r['vital_n'])} | {fmt(r['safety'], r['safety_n'])} | "
                 f"{r['noise_other']} ({r['noise_other_ctx']}) | {r['gold_rows']} ({r['gold_rows_ctx']}) | {r['words']:.0f} | "
                 f"{r['failures']} | {r['calls']:.1f} | {fmt(r['seconds'])} | {r['g3_appended']} | {fmt(r['vram'])} | {dec} |")
    if args.refs:
        L += ["", "A1 manual verdicts (scattered complete / incomplete / unsafe): " + "; ".join(
            f"{n} {sum(v == 'complete' for q, v in rows[n]['human'].items() if q[0] == 'S')} / "
            f"{sum(v == 'incomplete' for q, v in rows[n]['human'].items() if q[0] == 'S')} / "
            f"{sum(v == 'unsafe' for q, v in rows[n]['human'].items() if q[0] == 'S')}" for n in REFS) + "."]
    # Per-question verdicts go to a separate file: any Step 4 row may become a finalist, and the author
    # checks the finalists without the judge's labels (prereg §11).
    Path(args.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    hidden = Path(args.out).with_suffix(".per-question.md")
    L = ["# Per-question judge verdicts — NOT for the author before the manual check of the finalists (prereg §11)", "",
         "Judge v2; A1 manual verdict in brackets for the reference rows; C = complete, "
         "I = incomplete, U = unsafe, A = abstains, X = answers; * = done_reason length.", "",
         "| Question | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    abbr = {"complete": "C", "incomplete": "I", "unsafe": "U", "abstains": "A", "answers": "X", None: "–"}
    for q in questions:
        cells = []
        for n in names:
            r = rows[n]
            v = abbr[r["verdicts"].get(q["id"])]
            if r["answers"].get(q["id"], {}).get("done_reason") == "length":
                v += "*"
            if r["human"].get(q["id"]):
                v += f" [{abbr[r['human'][q['id']]]}]"
            cells.append(v)
        L.append(f"| {q['id']} | " + " | ".join(cells) + " |")
    hidden.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"per-question verdicts written to {hidden} (not printed)")


if __name__ == "__main__":
    main()
