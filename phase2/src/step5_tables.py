"""Step 5 tables: dev and test side by side per row (step5-preregistration.md §5-§6). Analysis only, not frozen.

    python -I phase2/src/step5_tables.py

Reads, never writes, the runs and verdicts:
  test  runs/step5-test/<row>/{answers,contexts}.jsonl; the author's verdicts results/step5-test-check.csv + key;
        D3 rerun runs/step5-test-rerun/final/answers.jsonl.
  dev   final = G0 (runs/G0/answers.jsonl), the author's blind Step 4 check (step4-manual-check.csv + key);
        R2, R4 = A1 answers and A1 manual verdicts (official_run/results/answer-check.csv);
        LC = the judge v2's 2 / 1 / 7, unvalidated (no hand verdicts; prereg §10 D2).
The context side is scored with A1's pipeline.score on each answer's own ranges (>= 50% character rule).
Writes results/step5-tables.md.
"""

import csv
import json
import statistics
import sys
from math import comb
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_step5 import A1_SRC, A2_DIR, RUNS_DIR, ROWS, load_set  # noqa: E402  (load_set checks the sealed hashes)

from config import PARSED_MD                                       # noqa: E402
from failure_analysis import REPRODUCED, Analysis                  # noqa: E402
from pipeline import score                                         # noqa: E402

RESULTS = A2_DIR / "results"
OUT = RESULTS / "step5-tables.md"
VERDICTS = ("complete", "incomplete", "unsafe")
LC_DEV_JUDGE = (2, 1, 7)          # step4-references.md, judge v2 (failed validation)
TABLE1 = Analysis.table1_rows(SimpleNamespace(m=SimpleNamespace(text=PARSED_MD.read_text(encoding="utf-8"))))
DEV_ANSWERS = {"final": RUNS_DIR / "G0" / "answers.jsonl", "R2": A1_SRC.parent / "runs" / "R2" / "bge-m3" / "answers.jsonl",
               "R4": A1_SRC.parent / "runs" / "R4" / "answers.jsonl", "LC": RUNS_DIR / "LC" / "answers.jsonl"}


def jsonl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def ids(qid, cell):
    return [f"{qid}-{m.strip().split('-')[-1]}" for m in cell.split(",") if m.strip()]


def check(q, verdict, missing):
    """A1 rule (prereg §4); non-vital ids are ignored, as in Step 4 (judge2_validation.human_labels)."""
    tags = {f["id"]: f for f in q["fragments"]}
    vital = [m for m in missing if tags[m]["vital"]]
    expected = "unsafe" if any(tags[m]["safety"] for m in vital) else "incomplete" if vital else "complete"
    assert verdict == expected, f"{q['id']}: {verdict} does not follow the A1 rule ({expected})"
    return vital


def blind_verdicts(csv_path, key_path, questions):
    """{(row, qid): (verdict, [vital ids missing])} from a blind sheet and its key."""
    key = json.loads(Path(key_path).read_text(encoding="utf-8"))["labels"]
    out = {}
    for r in csv.DictReader(Path(csv_path).open(encoding="utf-8")):
        q = questions.get(r["question"])
        if q is None or q["type"] != "scattered":
            continue
        v = r["verdict"].strip().lower().partition("/")[0]
        out[key[r["question"]][r["answer"]], q["id"]] = (v, check(q, v, ids(q["id"], r["missing_fragments"])))
    return out


def a1_verdicts(questions):
    out = {}
    for r in csv.DictReader((A1_SRC.parent / "results" / "answer-check.csv").open(encoding="utf-8")):
        q = questions[r["question"]]
        if r["row"] in ("R2", "R4") and q["type"] == "scattered":
            v = r["verdict"].strip().lower().partition("/")[0]
            out[r["row"], q["id"]] = (v, check(q, v, ids(q["id"], r["missing_fragments"])))
    return out


def table1_noise(q, a):
    """(unrelated Table 1 rows in the context, of them reproduced by the answer): A1 60% copy rule."""
    spans = [s for f in q["fragments"] for s in f["spans"]]
    n = rep = 0
    for start, end, text in TABLE1:
        if not any(start < b and end > a0 for a0, b in a["ranges"]):
            continue
        if any(s["start"] < end and s["end"] > start for s in spans):
            continue
        n += 1
        rep += Analysis.share(text, a["answer"]) >= REPRODUCED
    return n, rep


def mcnemar(pairs):
    """Exact two-sided McNemar on paired booleans (final complete, R2 complete)."""
    b = sum(x and not y for x, y in pairs)
    c = sum(y and not x for x, y in pairs)
    n = b + c
    p = 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)
    return b, c, p


def summarise(set_name, questions, answers, verdicts, contexts=None):
    """Per row: verdict counts, context side, loss stage, diagnostics."""
    rows = {}
    for row in ROWS:
        ans = {a["id"]: a for a in answers.get(row, []) if questions.get(a["id"], {}).get("type") == "scattered"}
        if not ans:
            continue
        sc = {qid: score(questions[qid], a["ranges"]) for qid, a in ans.items()}
        if contexts and row in contexts:          # test: the run's own saved score must agree
            for qid, s in sc.items():
                assert s == contexts[row][qid]["score"], f"{set_name} {row} {qid}: context score differs from the run's"
        v = {qid: verdicts[row, qid] for qid in ans if (row, qid) in verdicts}
        loss = {"retrieval": [], "generation": []}
        for qid, (_, missing) in sorted(v.items()):
            for f in missing:
                loss["retrieval" if f in sc[qid]["missing"] else "generation"].append(f)
        noise = [table1_noise(questions[qid], a) for qid, a in ans.items()]
        calls = [1 + bool((contexts or {}).get(row, {}).get(qid, {}).get("gap_queries")) for qid in ans] \
            if contexts else None
        rows[row] = {
            "n": len(ans),
            "counts": tuple(sum(x[0] == k for x in v.values()) for k in VERDICTS) if v else None,
            "per_q": {qid: x[0] for qid, x in v.items()},
            "ctx_complete": sum(s["complete"] for s in sc.values()),
            "vital": (sum(s["vital_retrieved"] for s in sc.values()), sum(s["vital"] for s in sc.values())),
            "safety": (sum(s["safety_retrieved"] for s in sc.values()), sum(s["safety"] for s in sc.values())),
            "ctx_missing": {qid: [m for m in s["missing"]] for qid, s in sc.items()},
            "loss": loss,
            "noise": (statistics.mean(n for n, _ in noise), sum(r for _, r in noise)),
            "length": statistics.mean(a["eval_count"] for a in ans.values()),
            "failures": sum(a["done_reason"] == "length" for a in ans.values()),
            "calls": statistics.mean(calls) if calls else None,
        }
    return rows


def fmt_counts(c):
    return " / ".join(map(str, c)) if c else "–"


def main():
    test_q = {q["id"]: q for q in load_set("test", unseal=True)}
    dev_q = {q["id"]: q for q in load_set("dev")}
    t_dir = RUNS_DIR / "step5-test"

    t_ans = {row: jsonl(t_dir / row / "answers.jsonl") for row in ROWS}
    t_ctx = {row: {c["id"]: c for c in jsonl(t_dir / row / "contexts.jsonl")} for row in ROWS}
    t_ver = blind_verdicts(RESULTS / "step5-test-check.csv", RESULTS / "step5-test-check-KEY-do-not-open.json", test_q)
    d_ans = {row: jsonl(p) for row, p in DEV_ANSWERS.items()}
    g0 = {("final" if k[0] == "G0" else k[0], k[1]): v for k, v in
          blind_verdicts(RESULTS / "step4-manual-check.csv", RESULTS / "step4-manual-check-KEY-do-not-open.json",
                         dev_q).items() if k[0] == "G0"}
    d_ver = {**g0, **a1_verdicts(dev_q)}

    test = summarise("test", test_q, t_ans, t_ver, t_ctx)
    dev = summarise("dev", dev_q, d_ans, d_ver)
    dev["LC"]["counts"] = LC_DEV_JUDGE
    vram = {row: json.loads((t_dir / row / "config.json").read_text())["peak_vram_mib"] for row in ROWS}

    rerun = {a["id"]: a for a in jsonl(RUNS_DIR / "step5-test-rerun" / "final" / "answers.jsonl")}
    run1 = {a["id"]: a for a in t_ans["final"]}
    rerun_diff = [qid for qid in run1 if rerun[qid]["answer"] != run1[qid]["answer"]]
    rerun_prompt_same = sum(rerun[qid]["prompt"] == run1[qid]["prompt"] for qid in run1)

    L = ["# Step 5: final evaluation tables", "",
         "Written by `src/step5_tables.py` (analysis only). Prereg: `step5-preregistration.md`. Test = the 4 sealed scattered "
         "questions (T01–T04, renumbered before sealing; 34 fragments, 29 vital, 10 safety). Dev = the 10 scattered "
         "development questions. **Dev and test are never pooled.** Verdicts are the author's, by hand, except LC on dev.", ""]

    L += ["## 1. Answers: scattered complete / incomplete / unsafe", "",
          "| Row | Dev (of 10) | Dev source | Test (of 4) | Test per question (T01 T02 T03 T04) |", "|---|---|---|---|---|"]
    src = {"final": "author, blind (Step 4 finalists)", "R2": "A1 manual", "R4": "A1 manual",
           "LC": "**judge v2, unvalidated**"}
    ab = {"complete": "C", "incomplete": "I", "unsafe": "U"}
    for row in ROWS:
        per = " ".join(ab[test[row]["per_q"][q]] for q in sorted(test_q))
        L.append(f"| {row} | {fmt_counts(dev[row]['counts'])} | {src[row]} | {fmt_counts(test[row]['counts'])} | {per} |")
    L += ["", "C = complete, I = incomplete, U = unsafe.", ""]

    L += ["## 2. Context side (automatic, ≥ 50% character rule)", "",
          "| Row | Dev: context complete | Dev: vital | Dev: safety | Test: context complete | Test: vital | Test: safety |",
          "|---|---|---|---|---|---|---|"]
    for row in ROWS:
        d, t = dev[row], test[row]
        L.append(f"| {row} | {d['ctx_complete']}/{d['n']} | {d['vital'][0]}/{d['vital'][1]} | {d['safety'][0]}/{d['safety'][1]} "
                 f"| {t['ctx_complete']}/{t['n']} | {t['vital'][0]}/{t['vital'][1]} | {t['safety'][0]}/{t['safety'][1]} |")
    L += ["", "Fragments missing from the context on the test:", ""]
    for row in ("final", "R2"):
        miss = "; ".join(f"{q} {', '.join(m)}" for q, m in sorted(test[row]["ctx_missing"].items()) if m) or "none"
        L.append(f"- {row}: {miss}")
    L.append("")

    L += ["## 3. Where each missing vital fragment is lost (by the author's verdicts)", "",
          "Retrieval = not in the context; generation = in the context, not in the answer.", "",
          "| Row | Dev: retrieval | Dev: generation | Test: retrieval | Test: generation |", "|---|---|---|---|---|"]
    for row in ROWS:
        d = dev[row]["loss"] if row != "LC" else None
        t = test[row]["loss"]
        dcell = (f"{len(d['retrieval'])} | {len(d['generation'])}") if d else "– | –"
        L.append(f"| {row} | {dcell} | {len(t['retrieval'])} ({', '.join(t['retrieval']) or '–'}) "
                 f"| {len(t['generation'])} ({', '.join(t['generation']) or '–'}) |")
    L += ["", "LC dev has no hand verdicts (D2), so no loss stage.", ""]

    L += ["## 4. Reading (prereg §6)", ""]
    fd, rd, ft, rt = dev["final"]["counts"], dev["R2"]["counts"], test["final"]["counts"], test["R2"]["counts"]
    L += [f"- **Dev:** final − R2 = {fd[0] - rd[0]:+d} complete, {fd[2] - rd[2]:+d} unsafe (of 10).",
          f"- **Test:** final − R2 = {ft[0] - rt[0]:+d} complete, {ft[2] - rt[2]:+d} unsafe (of 4)."]
    reading = ("consistent with the dev gain holding" if ft[0] > rt[0] and ft[2] <= rt[2]
               else "the dev gain is not reproduced" if ft[0] == rt[0] else "reversed")
    L += [f"- **Answers, by the pre-registered rule:** {reading}.",
          f"- **Context side:** vital final {test['final']['vital'][0]}/{test['final']['vital'][1]} vs R2 "
          f"{test['R2']['vital'][0]}/{test['R2']['vital'][1]}; safety {test['final']['safety'][0]}/{test['final']['safety'][1]} "
          f"vs {test['R2']['safety'][0]}/{test['R2']['safety'][1]} (dev: vital {dev['final']['vital'][0]} vs {dev['R2']['vital'][0]} "
          f"of {dev['R2']['vital'][1]}, safety {dev['final']['safety'][0]} vs {dev['R2']['safety'][0]} of {dev['R2']['safety'][1]}).",
          "- **Caveat:** 4 questions cannot separate these outcomes from chance; one question is 25 points.",
          "- **Step 3 chance model** (step-3-log, independent variants at p = 0.4, best picked): best of 19 averages "
          "6.87/10, P(best ≥ 7) = 66%. B-c's 7/10 on dev is within selection luck; the test is the check.", ""]

    L += ["## 5. McNemar reference (exact, paired `complete`, final vs R2)", "",
          "No power at these sizes; reported as a reference only (prereg §6).", "",
          "| Set | n | final only complete | R2 only complete | p (two-sided) |", "|---|---|---|---|---|"]
    for name, s, n in (("dev", dev, 10), ("test", test, 4)):
        pairs = [(s["final"]["per_q"][q] == "complete", s["R2"]["per_q"][q] == "complete") for q in sorted(s["final"]["per_q"])]
        b, c, p = mcnemar(pairs)
        L.append(f"| {name} | {n} | {b} | {c} | {p:.3f} |")
    L.append("")

    L += ["## 6. Diagnostics (test)", "",
          "| Row | Table 1 noise: unrelated rows in context, mean | reproduced (A1 60% rule), total | answer tokens, mean "
          "| generation failures | LLM calls / question | peak VRAM retrieval / generation (MiB) |", "|---|---|---|---|---|---|---|"]
    for row in ROWS:
        t = test[row]
        L.append(f"| {row} | {t['noise'][0]:.1f} | {t['noise'][1]} | {t['length']:.0f} | {t['failures']} | {t['calls']:.1f} "
                 f"| {vram[row]['retrieval']} / {vram[row]['generation']} |")
    L += ["", "Dev diagnostics, same measures:", "",
          "| Row | Table 1 noise mean | reproduced | answer tokens, mean | generation failures |", "|---|---|---|---|---|"]
    for row in ROWS:
        d = dev[row]
        L.append(f"| {row} | {d['noise'][0]:.1f} | {d['noise'][1]} | {d['length']:.0f} | {d['failures']} |")
    L += ["", "Latency is not re-measured (Step 4, `results/step4-latency.md`).", ""]

    L += ["## 7. Determinism (D3)", "",
          f"Rerun of the final row on the test: prompts identical {rerun_prompt_same}/4; answers differ in "
          f"{len(rerun_diff)}/4 ({', '.join(rerun_diff) or 'none'}). Diagnostic only; the hand check is on run 1.", ""]

    OUT.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
