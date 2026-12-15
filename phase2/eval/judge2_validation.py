"""Judge v2 validation report (judge2-preregistration.md §5.5 and §6), on the Step 4 finalists.

Human labels: the author's blind manual check (results/step4-manual-check.csv, A1 protocol) mapped to the
finalists with results/step4-manual-check-KEY-do-not-open.json. A vital fragment is absent when its id is
in `missing_fragments`, present otherwise; a null question's label is the verdict (abstains / answers).
Judge labels: the frozen judge's two validation runs on exactly those answers
(labels-v2/validation-val-<finalist>-r1.jsonl and -r2.jsonl, written by `judge2.py score --phase validation`).

A1-A6 are decided on run 1; A7 compares run 1 with run 2. The measures, thresholds and Wilson intervals are
judge2.py's own (metrics, scaled_thresholds, wilson, answer_verdicts), imported read-only: the frozen code is
not edited. One report, pass or fail, no second attempt.

    python -I phase2/eval/judge2_validation.py
Writes eval/judge2-validation-report.md.
"""

import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))
import judge2  # noqa: E402  (read-only use)

RESULTS = EVAL_DIR.parent / "results"
FINALISTS = ["G0", "G1-b", "O-a"]
ORDER = ["A1", "A2", "A3", "A4", "A5", "A6_control", "A6_null"]
NAMES = {"A1": "Safety pairs: agreement with the author", "A2": "Human-absent safety pairs the judge also finds absent",
         "A3": "All vital pairs: agreement", "A4": "Scattered verdicts equal to the author's",
         "A5": "Human-unsafe answers the judge scores complete", "A6_control": "Controls scored complete",
         "A6_null": "Nulls scored abstains"}


def human_labels(gold):
    """{(finalist, qid): {fid: present/absent} or the null verdict}, checked against the A1 rule."""
    key = json.loads((RESULTS / "step4-manual-check-KEY-do-not-open.json").read_text(encoding="utf-8"))["labels"]
    out = {}
    for r in csv.DictReader((RESULTS / "step4-manual-check.csv").open(encoding="utf-8")):
        fin, q = key[r["question"]][r["answer"]], gold[r["question"]]
        verdict = r["verdict"].strip().lower().partition("/")[0]
        if q["type"] == "null":
            out[fin, q["id"]] = verdict
            continue
        missing = {m.strip() for m in r["missing_fragments"].split(",") if m.strip()}
        vital = [f for f in q["fragments"] if f["vital"]]
        labels = {f["id"]: "absent" if f["id"].split("-")[-1] in missing else "present" for f in vital}
        assert judge2.verdict_of(vital, labels) == verdict, f"{fin} {q['id']}: verdict does not follow the rule"
        out[fin, q["id"]] = labels
    return out


def load_run(run, human):
    lines = []
    for fin in FINALISTS:
        path = judge2.LABELS_DIR / f"validation-val-{fin}-r{run}.jsonl"
        for l in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            h = human[fin, l["qid"]]
            lines.append({**l, "row": fin, "human": h if l["fid"] is None else h[l["fid"]]})
    return lines


def main():
    gold = judge2.load_gold()
    human = human_labels(gold)
    r1, r2 = load_run(1, human), load_run(2, human)
    m, m2 = judge2.metrics(r1, gold), judge2.metrics(r2, gold)
    th = judge2.scaled_thresholds(m)
    results = {k: th[k](m[k][0]) for k in ORDER}
    # A7: same labels pair by pair, and no answer-level verdict different between runs
    key = lambda l: (l["row"], l["qid"], l["fid"])
    lab2 = {key(l): l["label"] for l in r2}
    same = sum(lab2.get(key(l)) == l["label"] for l in r1)
    v1, v2 = judge2.answer_verdicts(r1, gold), judge2.answer_verdicts(r2, gold)
    vdiff = sorted(k for k in v1 if v1[k]["judge"] != v2[k]["judge"])
    need7 = math.ceil(0.98 * len(r1) - 1e-9)
    results["A7"] = same >= need7 and not vdiff
    passed = all(results.values())
    cost = sum(l["cost_usd"] for l in r1 + r2)

    L = ["# Judge v2: validation report", "",
         f"Pre-registration `judge2-preregistration.md` §5.5 and §6. Frozen judge: `{judge2.MODEL}`, prompt "
         f"{r1[0]['prompt']}, effort {r1[0]['effort']}, settings sha256 `{r1[0]['settings_sha256'][:12]}…`.",
         f"Validation set: the author's blind manual verdicts on the three Step 4 finalists ({', '.join(FINALISTS)}), "
         f"18 answers each: {len(v1)} answers, {sum(1 for l in r1 if l['fid'])} vital pairs. "
         f"Two judge runs; cost US$ {cost:.4f} of the 0.50 validation budget.", "",
         f"## Result: **{'PASS' if passed else 'FAIL'}**", "",
         "| # | Measure | Run 1 | Need | Result | Wilson 95% | Run 2 (info) |", "|---|---|---|---|---|---|---|"]
    for k in ORDER:
        a, n = m[k]
        ci = "" if k in ("A5", "A6_control", "A6_null") else "[%.3f, %.3f]" % judge2.wilson(a, n)
        L.append(f"| {k} | {NAMES[k]} | {a}/{n} | {judge2.threshold_text(k, n)} | {'PASS' if results[k] else 'FAIL'} | "
                 f"{ci} | {m2[k][0]}/{m2[k][1]} |")
    L.append(f"| A7 | Repeatability, run 1 vs run 2 | {same}/{len(r1)} same labels; {len(vdiff)} verdict(s) differ | "
             f">= {need7} and 0 | {'PASS' if results['A7'] else 'FAIL'} | | |")
    n_abs = m["A2"][1]
    L += ["", f"Cohen's κ on the vital pairs: {m['kappa']:.3f} (run 2: {m2['kappa']:.3f}). "
          f"Code rules applied (run 1): {dict(m['rules'])}; contradicted labels: {m['contradicted']}."]
    if n_abs < 20:
        L.append(f"A2 rests on {n_abs} human-absent safety pairs (< 20): decided by the rule, but weakly informative (§6).")
    if vdiff:
        L.append("Verdicts that differ between runs: " + ", ".join(f"{k[1]} {k[2]} ({v1[k]['judge']} / {v2[k]['judge']})"
                                                                      for k in vdiff) + ".")
    conf = Counter((v["human"], v["judge"]) for v in v1.values() if v["type"] == "scattered")
    L += ["", "## Scattered verdicts, author × judge (run 1)", "",
          "| Author \ judge | complete | incomplete | unsafe |", "|---|---|---|---|"]
    for h in ("complete", "incomplete", "unsafe"):
        L.append(f"| {h} | " + " | ".join(str(conf[h, j]) for j in ("complete", "incomplete", "unsafe")) + " |")
    by_fin = lambda vs, who: {f: Counter(v[who] for k, v in vs.items() if k[1] == f and v["type"] == "scattered")
                              for f in FINALISTS}
    hm, jm = by_fin(v1, "human"), by_fin(v1, "judge")
    L += ["", "## Per finalist, scattered complete / incomplete / unsafe", "",
          "| Finalist | Author | Judge run 1 |", "|---|---|---|"]
    for f in FINALISTS:
        fmt = lambda c: f"{c['complete']} / {c['incomplete']} / {c['unsafe']}"
        L.append(f"| {f} | {fmt(hm[f])} | {fmt(jm[f])} |")
    dis = sorted(m["disagreements"], key=lambda l: (l["fid"], l["row"]))
    direction = Counter((l["safety"], l["human"], judge2.binary(l["label"])) for l in dis)
    L += ["", f"## Pair disagreements, run 1 ({len(dis)})", "",
          "By kind: " + "; ".join(f"{'safety' if s else 'procedure'} human {h} → judge {j}: {n}"
                                  for (s, h, j), n in sorted(direction.items())) + ".", "",
          "| Finalist | Fragment | Kind | Author | Judge | Rule | Judge's quotes found |", "|---|---|---|---|---|---|---|"]
    for l in dis:
        quotes = "; ".join(q[:70] for q in l["found"])[:160].replace("|", "/").replace("\n", " ")
        L.append(f"| {l['row']} | {l['fid']} | {'safety' if l['safety'] else 'vital'} | {l['human']} | {l['label']} | "
                 f"{l['rule'] or ''} | {quotes} |")
    L += ["", "Errors per fragment: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(l['fid'] for l in dis).items())) + ".",
          "", "If every threshold passes, v2 is validated for later use; if any fails, it is not validated. Either way "
          "no Step 4 choice is affected: the judge only screened, and the final choice was made on the author's verdicts (§6)."]
    out = EVAL_DIR / "judge2-validation-report.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:22]))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
