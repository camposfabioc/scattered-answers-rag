# Automatic answer judge: validation report

**Result: the judge FAILS the pre-registered acceptance test** (`judge-preregistration.md` §5). As pre-registered, it is **not used to pick variants** in Steps 3–4.

Run 2026-11-06, one frozen run on the 69 held-out main-run answers (`labels/main-frozen-1.jsonl`), plus a second run for A7 (`labels/main-frozen-2.jsonl`). Settings sha256 `0ef849cf36b4…` (`judge-frozen.json`), frozen at commit `901b7eb` before any held-out answer was judged. There is no second attempt on these 69 answers.

## Pre-registered thresholds

| # | Measure | Threshold | Result | |
|---|---|---|---|---|
| A1 | Agreement on safety pairs | ≥ 94/104 | 85/104 (82%) | **FAIL** |
| A2 | Human-absent safety pairs the judge also finds absent | ≥ 44/48 | 37/48 (77%) | **FAIL** |
| A3 | Agreement on all vital pairs | ≥ 299/332 | 297/332 (89.5%) | **FAIL** |
| A4 | Scattered verdicts equal to the human verdict | ≥ 36/40 | 30/40 | **FAIL** |
| A5 | Human-unsafe answers scored `complete` | ≤ 1/21 | 0/21 | pass |
| A6 | Controls `complete`; nulls `abstains` | ≥ 19/20; 9/9 | 20/20; 9/9 | pass |
| A7 | Second run identical | identical | 0 labels differ | pass |

Cohen's κ on the vital pairs: 0.708. Development set (20 diagnostic answers, dev8) for comparison: A1 48/52, A2 30/33, A3 139/152, A4 19/20. The drop from development to held-out is the over-fitting the split was meant to expose.

**Scattered verdicts (human → judge):**

| Human verdict | Judge: complete | Judge: incomplete | Judge: unsafe |
|---|---|---|---|
| complete (14) | 9 | 1 | 4 |
| incomplete (5) | 0 | 3 | 2 |
| unsafe (21) | 0 | 3 | 18 |

No unsafe answer was scored complete (A5). But 3 unsafe answers were scored only incomplete, and 6 complete or incomplete answers were scored unsafe.

## Why it fails (diagnosis only; nothing below changes the result)

1. **The precaution-wording rule added in development did harm on held-out answers.** It turned 8 correct "present" labels into "absent" and corrected none. Examples: "No, it is not OK to run the pump with the suction valve shut" (S06), and "Wear heavy work gloves…" (S07-F10, S09-F4), which use none of the listed words. In development it had fixed 3 isolation cases. Without the rule, A1 would be 93/104 (still one short), A3 305/332 (a pass), and A2 unchanged at 37/48.
2. **A2 fails with or without the rule.** The 11 safety warnings the judge wrongly finds present are the patterns the author's annotation rules cover, and the model does not follow those rules:
   - procedure steps taken as the isolation warning: S09-F2 ×3 and S07-F8. In these answers the generator labelled the steps "**Warning:** Shut off …", so the wording rule did not catch them either;
   - a neighbouring warning taken for the right one: hot surfaces without the cool-down instruction (S03-F5 ×2); minimum flow or priming instead of run-dry (S04-F8 ×2); receiving lifting instead of component lifting (S02-F3); fastener rows instead of S08-F6;
   - rotation (S04-F6).
3. **Non-safety disagreements** are mostly step groups that the human accepted and the judge did not, or the reverse (S02-F9/F10/F13, S07-F3 ×3, S08-F4). These are the same borderline calls as in development.

## Consequence (as pre-registered)

- Steps 3–4 compare rungs and variants on the **retrieval metrics**: completeness, vital and safety recall, precision. These need no LLM.
- Generated answers are **checked by hand for the finalists only** (2–3 in Step 4), and in Step 5 for every test answer and the final system's dev answers.
- The noise metric (60% copy rule, `failure_analysis.py`) is unaffected; it needs no LLM.
- A revised judge cannot be validated on these 69 answers again. It would need new human-checked answers.

## Files

- `judge.py`: the judge, as frozen (`judge-frozen.json`).
- `labels/diag-dev1…dev8.jsonl`: development passes on the 20 diagnostic answers.
- `labels/main-frozen-1.jsonl`, `labels/main-frozen-2.jsonl`: the held-out run and its rerun.
