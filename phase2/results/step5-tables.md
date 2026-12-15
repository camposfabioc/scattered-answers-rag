# Step 5: final evaluation tables

Written by `src/step5_tables.py` (analysis only). Prereg: `step5-preregistration.md`. Test = the 4 sealed scattered questions (T01–T04, renumbered before sealing; 34 fragments, 29 vital, 10 safety). Dev = the 10 scattered development questions. **Dev and test are never pooled.** Verdicts are the author's, by hand, except LC on dev.

## 1. Answers: scattered complete / incomplete / unsafe

| Row | Dev (of 10) | Dev source | Test (of 4) | Test per question (T01 T02 T03 T04) |
|---|---|---|---|---|
| final | 7 / 3 / 0 | author, blind (Step 4 finalists) | 3 / 0 / 1 | U C C C |
| R2 | 3 / 0 / 7 | A1 manual | 2 / 0 / 2 | U U C C |
| R4 | 6 / 3 / 1 | A1 manual | 4 / 0 / 0 | C C C C |
| LC | 2 / 1 / 7 | **judge v2, unvalidated** | 0 / 1 / 3 | U U U I |

C = complete, I = incomplete, U = unsafe.

## 2. Context side (automatic, ≥ 50% character rule)

| Row | Dev: context complete | Dev: vital | Dev: safety | Test: context complete | Test: vital | Test: safety |
|---|---|---|---|---|---|---|
| final | 7/10 | 69/76 | 25/26 | 2/4 | 26/29 | 10/10 |
| R2 | 4/10 | 54/76 | 15/26 | 2/4 | 23/29 | 5/10 |
| R4 | 10/10 | 76/76 | 26/26 | 4/4 | 29/29 | 10/10 |
| LC | 10/10 | 76/76 | 26/26 | 4/4 | 29/29 | 10/10 |

Fragments missing from the context on the test:

- final: T01 T01-F13, T01-F14, T01-F15; T04 T04-F2
- R2: T01 T01-F3, T01-F4, T01-F5, T01-F12, T01-F15; T02 T02-F3, T02-F9

## 3. Where each missing vital fragment is lost (by the author's verdicts)

Retrieval = not in the context; generation = in the context, not in the answer.

| Row | Dev: retrieval | Dev: generation | Test: retrieval | Test: generation |
|---|---|---|---|---|
| final | 4 | 1 | 0 (–) | 3 (T01-F2, T01-F3, T01-F4) |
| R2 | 20 | 3 | 5 (T01-F3, T01-F4, T01-F5, T02-F3, T02-F9) | 2 (T01-F1, T02-F2) |
| R4 | 0 | 4 | 0 (–) | 0 (–) |
| LC | – | – | 0 (–) | 6 (T01-F4, T01-F5, T02-F3, T03-F1, T04-F1, T04-F3) |

LC dev has no hand verdicts (D2), so no loss stage.

## 4. Reading (prereg §6)

- **Dev:** final − R2 = +4 complete, -7 unsafe (of 10).
- **Test:** final − R2 = +1 complete, -1 unsafe (of 4).
- **Answers, by the pre-registered rule:** consistent with the dev gain holding.
- **Context side:** vital final 26/29 vs R2 23/29; safety 10/10 vs 5/10 (dev: vital 69 vs 54 of 76, safety 25 vs 15 of 26).
- **Caveat:** 4 questions cannot separate these outcomes from chance; one question is 25 points.
- **Step 3 chance model** (step-3-log, independent variants at p = 0.4, best picked): best of 19 averages 6.87/10, P(best ≥ 7) = 66%. B-c's 7/10 on dev is within selection luck; the test is the check.

## 5. McNemar reference (exact, paired `complete`, final vs R2)

No power at these sizes; reported as a reference only (prereg §6).

| Set | n | final only complete | R2 only complete | p (two-sided) |
|---|---|---|---|---|
| dev | 10 | 4 | 0 | 0.125 |
| test | 4 | 1 | 0 | 1.000 |

## 6. Diagnostics (test)

| Row | Table 1 noise: unrelated rows in context, mean | reproduced (A1 60% rule), total | answer tokens, mean | generation failures | LLM calls / question | peak VRAM retrieval / generation (MiB) |
|---|---|---|---|---|---|---|
| final | 14.2 | 29 | 887 | 0 | 2.0 | 11356 / 9771 |
| R2 | 9.8 | 25 | 946 | 0 | 1.0 | 9758 / 9730 |
| R4 | 0.0 | 0 | 534 | 0 | 1.0 | 9663 / 9714 |
| LC | 38.5 | 38 | 898 | 0 | 1.0 | 9689 / 9962 |

Dev diagnostics, same measures:

| Row | Table 1 noise mean | reproduced | answer tokens, mean | generation failures |
|---|---|---|---|---|
| final | 17.1 | 86 | 1354 | 1 |
| R2 | 14.1 | 79 | 848 | 0 |
| R4 | 0.0 | 0 | 625 | 0 |
| LC | 37.9 | 89 | 1142 | 0 |

Latency is not re-measured (Step 4, `results/step4-latency.md`).

## 7. Determinism (D3)

Rerun of the final row on the test: prompts identical 4/4; answers differ in 2/4 (T01, T02). Diagnostic only; the hand check is on run 1.
