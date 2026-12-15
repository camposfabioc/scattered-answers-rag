"""Step 5 failure analysis: the automatic tables (plan Step 5, questions A, B and D, and
the raw data for C). No model is run; everything comes from the saved logs and the
answer check.

A  Where each vital fragment is lost. Retrieval stages, for every row and budget:
     R1: ranked below the budget by the dense ranking;
     R2, R3 before expansion, R3:
       not in the fused top 30            the first stage never offered it;
       reranker drop                      the fused order alone, filled the same way,
                                          would have kept it;
       below the budget in both orders    neither order fits it in the budget;
       lost in Auto-Merge (R3 only)       R3 before expansion had it at that budget.
   The reverse is counted too: fragments only the reranker kept (reranker rescue) and
   fragments only Auto-Merge added. At 3,000 tokens (BGE-M3) the answer check adds
   "in the context, left out of the answer".
B  What is lost: vital recall by kind of fragment (row of Table 1, the general
   precautions in §1.4; row of another table; running text).
C  Every vital fragment that was in the context and left out of the answer, with its
   position in the context, its length, the answer's length and the other rows.
   C2: for every row of Table 1 that reached the generator, whether the answer
   reproduces it, split into rows that belong to the question's gold fragments and rows
   that do not. "Reproduces" is lexical: at least REPRODUCED of the row's content words
   occur in the answer; the threshold is checked against the manual verdicts.
D  Random-ranking floor (shuffled chunks, same fill rule) next to the actual result and
   the perfect-retriever ceiling.

A fragment is "in" a text when >= 50% of the characters of one of its spans are in it
(ANNOTATION-PROTOCOL.md §5), as in the results tables. The first rank of a fragment in
a list is the shortest prefix whose union covers it.

    python -I phase1/official_run/src/failure_analysis.py
Writes results/failure-analysis-tables.md and results/failure-analysis.json.
"""

import json
import random
import re
import statistics
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))  # phase1/src: config, gold_tools, ceilings
from config import TOC_JSON
from gold_tools import GOLD_JSONL
from pipeline import BUDGETS, ROWS, Manual, fill, load_questions, score, span_coverage
from results import LABEL, OFFICIAL_DIR, load_answer_check

EMB = "bge-m3"                    # answers are generated from this one (D2)
ANSWER_BUDGET = BUDGETS[-1]       # 3,000 tokens (D1)
SHUFFLES = 500                    # random-ranking floor
STAGES = ["dense ranked below the budget", "not in the fused top 30", "reranker drop",
          "below the budget in both orders", "lost in Auto-Merge"]
KINDS = ["Table 1 row (§1.4)", "Table 3 or 4", "running text"]
REPRODUCED = 0.6                  # share of a row's content words found in the answer (C2)
STOPWORDS = set("the a an of to and or in on for with be is are by at as not this that from all any must "
                "should may can it when if".split())


class Analysis:
    def __init__(self):
        self.m = Manual()
        self.questions = {q["id"]: q for q in load_questions(GOLD_JSONL)}
        self.runs = {row: {r["id"]: r for r in map(json.loads, (OFFICIAL_DIR / "runs" / row / EMB / "retrieval.jsonl")
                                                   .read_text(encoding="utf-8").splitlines())} for row in ROWS}
        self.answers = {}
        for row in ["R1", "R2", "R3", "R4"]:
            d = OFFICIAL_DIR / "runs" / row / (EMB if row != "R4" else "")
            for a in map(json.loads, (d / "answers.jsonl").read_text(encoding="utf-8").splitlines()):
                self.answers[row, a["id"]] = a
        self.checks = {(c["row"], c["question"]): c for c in load_answer_check(OFFICIAL_DIR, list(self.questions.values()))}

    # --- helpers -----------------------------------------------------------------

    def frag(self, fid):
        return next(f for f in self.questions[fid.rsplit("-", 1)[0]]["fragments"] if f["id"] == fid)

    def covered(self, f, ranges):
        return any(span_coverage(s, ranges) >= 0.5 for s in f["spans"])

    def first_rank(self, ids, f):
        for k in range(1, len(ids) + 1):
            if self.covered(f, self.m.ranges(ids[:k])):
                return k
        return None

    def kind(self, f):
        s = f["spans"][0]
        line_start = self.m.text.rfind("\n", 0, s["start"]) + 1
        in_table = self.m.text[line_start:s["start"] + 1].lstrip().startswith("|") or "\n|" in s["text"]
        if not in_table:                 # a table row, or a table with its caption (Tables 3 and 4)
            return KINDS[2]
        return KINDS[0] if s["section"] == "1.4" else KINDS[1]

    def vital(self, qid):
        return [f for f in self.questions[qid]["fragments"] if f["vital"]]

    # --- A: retrieval stage ---------------------------------------------------------

    def retrieval_stage(self, row, qid, budget, f):
        """Stage at which a vital fragment missing from the selected text was lost."""
        rec = self.runs[row][qid]
        _, retrieval, merge = ROWS[row]
        if retrieval == "dense":
            return STAGES[0], {"dense_rank": self.first_rank(rec["rankings"]["dense"], f)}
        rk = rec["rankings"]
        info = {"fused_rank": self.first_rank(rk["fused_top"], f),
                "reranked_rank": self.first_rank([c for c, _ in rk["reranked"]], f)}
        if row == "R3" and self.covered(f, self.runs["R3-before-expansion"][qid]["budgets"][str(budget)]["ranges"]):
            return STAGES[4], info
        if info["fused_rank"] is None:
            return STAGES[1], info
        if self.covered(f, self.m.ranges(fill(self.m.units, rk["fused_top"], budget, merge)["selected"])):
            return STAGES[2], info
        return STAGES[3], info

    def stage_table(self):
        """Missing vital fragments by stage, and the reverse effects, per row × budget × type."""
        out, rescues = {}, {}
        for row in ROWS:
            _, retrieval, merge = ROWS[row]
            for b in BUDGETS:
                for t in ["scattered", "control"]:
                    c, items, resc = Counter(), [], Counter()
                    for qid, rec in self.runs[row].items():
                        if rec["type"] != t:
                            continue
                        ranges = rec["budgets"][str(b)]["ranges"]
                        logged = rec["budgets"][str(b)]["score"]["missing"]
                        for f in self.vital(qid):
                            got = self.covered(f, ranges)
                            assert got == (f["id"] not in logged), (row, b, f["id"])   # same rule as the logs
                            if retrieval == "hybrid":
                                fused = self.m.ranges(fill(self.m.units, rec["rankings"]["fused_top"], b, merge)["selected"])
                                if got and not self.covered(f, fused):
                                    resc["reranker rescue"] += 1
                                    resc["reranker rescue, safety"] += f["safety"]
                            if row == "R3" and got and not self.covered(
                                    f, self.runs["R3-before-expansion"][qid]["budgets"][str(b)]["ranges"]):
                                resc["Auto-Merge gain"] += 1
                                resc["Auto-Merge gain, safety"] += f["safety"]
                            if got:
                                continue
                            stage, info = self.retrieval_stage(row, qid, b, f)
                            c[stage] += 1
                            c[stage + ", safety"] += f["safety"]
                            items.append({"fragment": f["id"], "stage": stage, "safety": f["safety"],
                                          "kind": self.kind(f), **info})
                    out[f"{row}|{b}|{t}"] = {"counts": dict(c), "missing": items}
                    rescues[f"{row}|{b}|{t}"] = dict(resc)
        return out, rescues

    def answer_stages(self):
        """At 3,000 tokens: every vital fragment missing from an answer, with its stage."""
        rows = {"R1": "R1", "R2": "R2", "R3": "R3", "R4": None}
        out = []
        for (row, qid), c in self.checks.items():
            if c["type"] != "scattered":
                continue
            ranges = self.answers[row, qid]["ranges"]
            for fid in c["missing_vital"]:
                f = self.frag(f"{qid}-{fid}")
                if self.covered(f, ranges):
                    stage, info = "in the context, left out of the answer", {}
                else:
                    stage, info = self.retrieval_stage(rows[row], qid, ANSWER_BUDGET, f)
                out.append({"row": row, "fragment": f["id"], "stage": stage, "safety": f["safety"],
                            "kind": self.kind(f), **info})
        return out

    # --- B: kinds -------------------------------------------------------------------

    def kind_table(self):
        """Vital recall by kind of fragment, per row × budget (scattered questions)."""
        out = {}
        for row in ROWS:
            for b in BUDGETS:
                tot, got = Counter(), Counter()
                for qid, rec in self.runs[row].items():
                    if rec["type"] != "scattered":
                        continue
                    for f in self.vital(qid):
                        k = self.kind(f)
                        tot[k] += 1
                        got[k] += self.covered(f, rec["budgets"][str(b)]["ranges"])
                out[f"{row}|{b}"] = {k: [got[k], tot[k]] for k in KINDS}
        return out

    # --- C: left out with the fragment in the context ------------------------------------

    def position(self, f, ranges):
        """Relative position (0 = start, 1 = end) of the fragment in the context, and its piece."""
        s = max(f["spans"], key=lambda s: span_coverage(s, ranges))
        total = sum(b - a for a, b in ranges)
        before = 0
        for i, (a, b) in enumerate(ranges):
            if a < s["end"] and s["start"] < b:     # first piece holding part of the span
                return round((before + max(a, s["start"]) - a) / total, 3), i + 1, len(ranges)
            before += b - a
        return None, None, len(ranges)

    def left_out(self):
        out, kept = [], []
        for (row, qid), c in self.checks.items():
            if c["type"] != "scattered":
                continue
            a = self.answers[row, qid]
            for f in self.vital(qid):
                if not self.covered(f, a["ranges"]):
                    continue
                pos, piece, pieces = self.position(f, a["ranges"])
                item = {"row": row, "fragment": f["id"], "safety": f["safety"], "kind": self.kind(f),
                        "position": pos, "piece": piece, "pieces": pieces,
                        "fragment_tokens": self.m.range_tokens([(s["start"], s["end"]) for s in f["spans"][:1]]),
                        "context_tokens": a["context_tokens"], "answer_tokens": a["eval_count"],
                        "done_reason": a["done_reason"]}
                (out if f["id"].split("-")[-1] in c["missing_vital"] else kept).append(item)
        for item in out:
            qid, fid = item["fragment"].rsplit("-", 1)
            item["other_rows"] = {r: ("left out" if fid in self.checks[r, qid]["missing_vital"] and
                                      self.covered(self.frag(item["fragment"]), self.answers[r, qid]["ranges"])
                                      else "not in context" if fid in self.checks[r, qid]["missing_vital"] else "in answer")
                                  for r in ["R1", "R2", "R3", "R4"] if r != item["row"]}
        return out, kept

    # --- C2: Table 1 rows in the context vs in the answer -------------------------------

    def table1_rows(self):
        """(start, end, text) of each precaution in Table 1 (§1.4): 42 rows.

        Category labels ("Shutdown, Disassembly, and Reassembly:") are skipped, and the
        "Receiving" row, which the page break cuts mid-sentence into two lines (the second
        with an empty first cell), is joined back into one. Other rows with an empty first
        cell are rows of their own.
        """
        toc = json.loads(TOC_JSON.read_text(encoding="utf-8"))
        sec = next(c for c in toc if c["title"].startswith("1.4"))
        rows, pos = [], sec["start"]
        for line in self.m.text[sec["start"]:sec["end"]].splitlines(keepends=True):
            cell = line.strip().strip("|").split("|")[-1].strip()
            if line.startswith("|") and not line.startswith("|---") and len(cell) > 20 and not cell.endswith(":"):
                if line.startswith("||") and rows and not rows[-1][2].rstrip().endswith((".", "!")):
                    # continuation of a row cut mid-sentence by the page break ("Receiving")
                    start, _, text = rows.pop()
                    rows.append((start, pos + len(line), text + " " + cell))
                else:
                    rows.append((pos, pos + len(line), cell))
            pos += len(line)
        assert len(rows) == 42, len(rows)
        return rows

    @staticmethod
    def share(row, answer):
        words = lambda x: {w for w in re.findall(r"[a-z]+", x.lower()) if w not in STOPWORDS and len(w) > 2}
        w = words(row)
        return len(w & words(answer)) / len(w) if w else 0.0

    def table1_copying(self):
        """Per row: Table 1 rows in the context, and how many the answer reproduces, gold vs not."""
        rows = self.table1_rows()
        out = {}
        for th in (REPRODUCED, 0.7, 0.8):
            for r in ["R1", "R2", "R3", "R4"]:
                c = Counter()
                for (row, qid), a in self.answers.items():
                    if row != r or a["type"] != "scattered":
                        continue
                    spans = [s for f in self.questions[qid]["fragments"] for s in f["spans"]]
                    for start, end, text in rows:
                        if not any(start < b and end > a0 for a0, b in a["ranges"]):
                            continue
                        g = "gold" if any(s["start"] < end and s["end"] > start for s in spans) else "other"
                        c[g] += 1
                        c[g + " reproduced"] += self.share(text, a["answer"]) >= th
                out[f"{r}|{th}"] = dict(c)
        # check the threshold against the manual verdicts: vital Table 1 fragments in the context
        agree, n, disagree = 0, 0, []
        for (row, qid), a in self.answers.items():
            if a["type"] != "scattered":
                continue
            for f in self.vital(qid):
                if self.kind(f) != KINDS[0]:
                    continue
                spans = [s for s in f["spans"] if span_coverage(s, a["ranges"]) >= 0.5]
                if not spans:
                    continue
                lexical = max(self.share(s["text"], a["answer"]) for s in spans) >= REPRODUCED
                manual = f["id"].split("-")[-1] not in self.checks[row, qid]["missing_vital"]
                n += 1
                agree += lexical == manual
                if lexical != manual:
                    disagree.append(f"{row} {f['id']}")
        return out, {"agree": agree, "n": n, "disagree": disagree}

    # --- D: random floor -------------------------------------------------------------

    def random_floor(self):
        rng = random.Random(0)
        out = {}
        for row, (chunk_set, _, merge) in ROWS.items():
            if row == "R2":       # same chunks and fill as R1: same floor
                continue
            ids = self.m.sets[chunk_set]
            for b in BUDGETS:
                for t in ["scattered", "control"]:
                    qs = [q for q in self.questions.values() if q["type"] == t]
                    complete = vital = vital_got = safety = safety_got = 0
                    for _ in range(SHUFFLES):
                        for q in qs:
                            order = ids[:]
                            rng.shuffle(order)
                            s = score(q, self.m.ranges(fill(self.m.units, order, b, merge)["selected"]))
                            complete += s["complete"]
                            vital += s["vital"]; vital_got += s["vital_retrieved"]
                            safety += s["safety"]; safety_got += s["safety_retrieved"]
                    out[f"{row}|{b}|{t}"] = {"complete": complete / SHUFFLES, "n": len(qs),
                                             "vital_recall": vital_got / vital,
                                             "safety_recall": safety_got / safety if safety else None}
        return out


# --- report ----------------------------------------------------------------------------

def pct(x):
    return "–" if x is None else f"{x:.0%}"


def write(an):
    stages, rescues = an.stage_table()
    answers = an.answer_stages()
    kinds = an.kind_table()
    out_c, kept_c = an.left_out()
    copying, copying_check = an.table1_copying()
    floor = an.random_floor()
    agg = json.loads((OFFICIAL_DIR / "results" / "results.json").read_text(encoding="utf-8"))["aggregate"]
    data = {"stages": stages, "reverse": rescues, "answer_stages": answers, "kinds": kinds,
            "left_out": out_c, "kept_in_context": kept_c, "table1_copying": copying,
            "table1_copying_check": copying_check, "random_floor": floor}
    res = OFFICIAL_DIR / "results"
    (res / "failure-analysis.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    L = ["# Failure analysis — automatic tables (Step 5)", "",
         f"Generated {date.today().isoformat()} by `official_run/src/failure_analysis.py` from the saved retrieval logs, "
         "answers and answer check (no model is run). The written analysis is `failure-analysis.md`.", "",
         "- BGE-M3 retrieval; scattered questions unless stated. A fragment is in a text when ≥ 50% of the characters "
         "of one of its spans are in it. Counts are vital fragments (question × fragment), safety ones in brackets.",
         "- Descriptive only: 10 scattered questions; no significance tests.", ""]

    # A at the answer budget, end to end
    L += ["## A. Where each vital fragment is lost, end to end (3,000 tokens, answers)", "",
          "Every vital fragment missing from an answer, by the stage where it was lost. 76 vital fragments per row "
          "(26 safety).", ""]
    order_ = STAGES + ["in the context, left out of the answer"]
    rows = ["R1", "R2", "R3", "R4"]
    L += ["| Stage | " + " | ".join(LABEL.get(r, "R4 oracle") for r in rows) + " |", "|---|" + "---|" * len(rows)]
    for st in order_:
        cells = []
        for r in rows:
            xs = [x for x in answers if x["row"] == r and x["stage"] == st]
            cells.append(f"{len(xs)} ({sum(x['safety'] for x in xs)})" if xs else "–")
        if any(c != "–" for c in cells):
            L.append(f"| {st} | " + " | ".join(cells) + " |")
    cells = [f"{sum(x['row'] == r for x in answers)} ({sum(x['row'] == r and x['safety'] for x in answers)})" for r in rows]
    L += ["| **total missing from the answer** | " + " | ".join(cells) + " |", ""]

    # A, retrieval only, every budget
    L += ["## A. Retrieval stages at every budget (retrieval only)", "",
          "Vital fragments missing from the selected text, by stage. Reverse effects: **reranker rescue** = kept by the "
          "reranked order but not by the fused order alone; **Auto-Merge gain** = in R3 but not in R3 before expansion.", ""]
    for t in ["scattered", "control"]:
        L += [f"### {t.capitalize()} questions", "",
              "| Budget | Row | " + " | ".join(STAGES) + " | total | reranker rescue | Auto-Merge gain |",
              "|---|---|" + "---|" * (len(STAGES) + 3)]
        for b in BUDGETS:
            for row in ROWS:
                c = stages[f"{row}|{b}|{t}"]["counts"]
                rv = rescues[f"{row}|{b}|{t}"]
                cell = lambda k: f"{c[k]} ({c.get(k + ', safety', 0)})" if c.get(k) else "–"
                tot = sum(v for k, v in c.items() if not k.endswith("safety"))
                tot_s = sum(v for k, v in c.items() if k.endswith("safety"))
                rr = f"{rv['reranker rescue']} ({rv.get('reranker rescue, safety', 0)})" if rv.get("reranker rescue") else "–"
                am = f"{rv['Auto-Merge gain']} ({rv.get('Auto-Merge gain, safety', 0)})" if rv.get("Auto-Merge gain") else "–"
                L.append(f"| {b:,} | {LABEL[row]} | " + " | ".join(cell(s) for s in STAGES) +
                         f" | {tot} ({tot_s}) | {rr} | {am} |")
        L.append("")

    # B
    L += ["## B. Vital recall by kind of fragment (retrieval, scattered questions)", "",
          "Retrieved / all vital fragments of that kind. Table 1 is the general-precautions table in §1.4; "
          "every §1.4 safety fragment is one of its rows.", "",
          "| Budget | Row | " + " | ".join(KINDS) + " |", "|---|---|" + "---|" * len(KINDS)]
    for b in BUDGETS:
        for row in ROWS:
            k = kinds[f"{row}|{b}"]
            L.append(f"| {b:,} | {LABEL[row]} | " + " | ".join(f"{g}/{n} ({g / n:.0%})" for g, n in (k[x] for x in KINDS)) + " |")
    L.append("")
    hard = Counter(x["fragment"] for x in answers if x["row"] in ("R1", "R2", "R3"))
    L += ["**Missing from the answers of all three retrieving rows (3,000 tokens):** " +
          ", ".join(f"{fid} ({an.kind(an.frag(fid))}{', safety' if an.frag(fid)['safety'] else ''})"
                    for fid, n in sorted(hard.items()) if n == 3) + ".", ""]

    # C
    L += ["## C. Vital fragments in the context but left out of the answer (3,000 tokens)", "",
          "Position: where the fragment starts in the context, 0 = start, 1 = end (characters). "
          "Other rows: what happened to the same fragment there.", "",
          "| Row | Fragment | Kind | Safety | Position | Piece | Fragment tokens | Context tokens | Answer tokens | Other rows |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for x in sorted(out_c, key=lambda x: (x["fragment"], x["row"])):
        other = "; ".join(f"{r} {v}" for r, v in x["other_rows"].items())
        L.append(f"| {x['row']} | {x['fragment']} | {x['kind']} | {'yes' if x['safety'] else ''} | {x['position']} | "
                 f"{x['piece']}/{x['pieces']} | {x['fragment_tokens']} | {x['context_tokens']:,} | {x['answer_tokens']:,} | {other} |")
    med = lambda xs, k: statistics.median(x[k] for x in xs) if xs else None
    L += ["", "| Vital fragments in the context | n | median position | median fragment tokens | safety | Table 1 rows |",
          "|---|---|---|---|---|---|"]
    for name, xs in [("left out of the answer", out_c), ("in the answer", kept_c)]:
        L.append(f"| {name} | {len(xs)} | {med(xs, 'position'):.2f} | {med(xs, 'fragment_tokens'):.0f} | "
                 f"{sum(x['safety'] for x in xs)} | {sum(x['kind'] == KINDS[0] for x in xs)} |")
    L.append("")

    L += ["### C2. Rows of Table 1 in the context: how many the answer reproduces", "",
          "Every row of Table 1 (42 precautions) that was in the context of a scattered answer. **Gold**: the row holds "
          "one of the question's fragments (vital or okay); **other**: it does not. A row counts as reproduced when "
          f"≥ {REPRODUCED:.0%} of its content words occur in the answer (lexical, not a verdict).", "",
          "| Row | Gold rows in context | reproduced | Other rows in context | reproduced | Other, reproduced at 70% / 80% |",
          "|---|---|---|---|---|---|"]
    for r in ["R1", "R2", "R3", "R4"]:
        c = copying[f"{r}|{REPRODUCED}"]
        hi = [copying[f"{r}|{t}"].get("other reproduced", 0) for t in (0.7, 0.8)]
        fr = lambda k: f"{c.get(k + ' reproduced', 0)} ({c.get(k + ' reproduced', 0) / c[k]:.0%})" if c.get(k) else "–"
        L.append(f"| {LABEL.get(r, 'R4 oracle')} | {c.get('gold', 0)} | {fr('gold')} | {c.get('other', 0)} | {fr('other')} | "
                 f"{' / '.join(map(str, hi)) if c.get('other') else '–'} |")
    ck = copying_check
    L += ["", f"Check of the {REPRODUCED:.0%} threshold against the manual verdicts, on the vital Table 1 fragments that were "
          f"in the context: same decision in {ck['agree']} of {ck['n']}"
          + (f" (different: {', '.join(ck['disagree'])})." if ck["disagree"] else "."), ""]

    # D
    L += ["## D. Random-ranking floor, actual result and ceiling", "",
          f"Floor: chunks in random order, same fill rule, {SHUFFLES} shuffles (seed 0); R2 has R1's chunks, so the same "
          "floor. Complete = questions with every vital fragment in the selected text (mean over shuffles for the floor).", "",
          "| Budget | Row | Floor: complete | Actual | Ceiling | Floor: vital recall | Actual | Floor: safety recall | Actual |",
          "|---|---|---|---|---|---|---|---|---|"]
    for b in BUDGETS:
        for row in ROWS:
            fl = floor[f"{'R1' if row == 'R2' else row}|{b}|scattered"]
            a = agg[f"{row}|{EMB}|{b}|scattered"]
            L.append(f"| {b:,} | {LABEL[row]} | {fl['complete']:.2f}/10 | {a['complete']}/10 | {a['ceiling']}/10 | "
                     f"{pct(fl['vital_recall'])} | {pct(a['vital_recall'])} | {pct(fl['safety_recall'])} | {pct(a['safety_recall'])} |")
    L += ["", "Control questions, floor (complete of 5): " + "; ".join(
        f"{b:,}: " + ", ".join(f"{r} {floor[f'{r}|{b}|control']['complete']:.2f}" for r in ROWS if r != "R2")
        for b in BUDGETS) + ".", ""]
    (res / "failure-analysis-tables.md").write_text("\n".join(L), encoding="utf-8")
    return res / "failure-analysis-tables.md"


if __name__ == "__main__":
    print("wrote", write(Analysis()))
