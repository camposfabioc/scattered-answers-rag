# Failure analysis — automatic tables (Step 5)

Generated 2026-10-21 by `official_run/src/failure_analysis.py` from the saved retrieval logs, answers and answer check (no model is run). The written analysis is `failure-analysis.md`.

- BGE-M3 retrieval; scattered questions unless stated. A fragment is in a text when ≥ 50% of the characters of one of its spans are in it. Counts are vital fragments (question × fragment), safety ones in brackets.
- Descriptive only: 10 scattered questions; no significance tests.

## A. Where each vital fragment is lost, end to end (3,000 tokens, answers)

Every vital fragment missing from an answer, by the stage where it was lost. 76 vital fragments per row (26 safety).

| Stage | R1 dense | R2 hybrid + rerank | R3 | R4 oracle |
|---|---|---|---|---|
| dense ranked below the budget | 25 (16) | – | – | – |
| not in the fused top 30 | – | 5 (2) | 6 (4) | – |
| reranker drop | – | 3 (0) | 5 (4) | – |
| below the budget in both orders | – | 12 (9) | 6 (2) | – |
| lost in Auto-Merge | – | – | 2 (2) | – |
| in the context, left out of the answer | 4 (2) | 3 (3) | 3 (3) | 4 (1) |
| **total missing from the answer** | 29 (18) | 23 (14) | 22 (15) | 4 (1) |

## A. Retrieval stages at every budget (retrieval only)

Vital fragments missing from the selected text, by stage. Reverse effects: **reranker rescue** = kept by the reranked order but not by the fused order alone; **Auto-Merge gain** = in R3 but not in R3 before expansion.

### Scattered questions

| Budget | Row | dense ranked below the budget | not in the fused top 30 | reranker drop | below the budget in both orders | lost in Auto-Merge | total | reranker rescue | Auto-Merge gain |
|---|---|---|---|---|---|---|---|---|---|
| 900 | R1 dense | 42 (22) | – | – | – | – | 42 (22) | – | – |
| 900 | R2 hybrid + rerank | – | 6 (2) | 7 (0) | 31 (19) | – | 44 (21) | 6 (0) | – |
| 900 | R3 before expansion | – | 10 (4) | 8 (3) | 28 (12) | – | 46 (19) | 7 (3) | – |
| 900 | R3 | – | 10 (4) | 8 (3) | 28 (12) | – | 46 (19) | 7 (3) | – |
| 1,500 | R1 dense | 36 (21) | – | – | – | – | 36 (21) | – | – |
| 1,500 | R2 hybrid + rerank | – | 6 (2) | 4 (0) | 21 (14) | – | 31 (16) | 10 (5) | – |
| 1,500 | R3 before expansion | – | 10 (4) | 4 (3) | 19 (10) | – | 33 (17) | 3 (1) | – |
| 1,500 | R3 | – | 10 (4) | 4 (3) | 19 (10) | – | 33 (17) | 3 (1) | – |
| 3,000 | R1 dense | 26 (16) | – | – | – | – | 26 (16) | – | – |
| 3,000 | R2 hybrid + rerank | – | 6 (2) | 4 (0) | 12 (9) | – | 22 (11) | 9 (6) | – |
| 3,000 | R3 before expansion | – | 10 (4) | 5 (4) | 8 (2) | – | 23 (10) | 3 (2) | – |
| 3,000 | R3 | – | 8 (4) | 5 (4) | 6 (2) | 2 (2) | 21 (12) | 6 (2) | 4 (0) |

### Control questions

| Budget | Row | dense ranked below the budget | not in the fused top 30 | reranker drop | below the budget in both orders | lost in Auto-Merge | total | reranker rescue | Auto-Merge gain |
|---|---|---|---|---|---|---|---|---|---|
| 900 | R1 dense | – | – | – | – | – | 0 (0) | – | – |
| 900 | R2 hybrid + rerank | – | – | 1 (0) | – | – | 1 (0) | 2 (0) | – |
| 900 | R3 before expansion | – | – | – | – | – | 0 (0) | 2 (0) | – |
| 900 | R3 | – | – | – | – | – | 0 (0) | 2 (0) | – |
| 1,500 | R1 dense | – | – | – | – | – | 0 (0) | – | – |
| 1,500 | R2 hybrid + rerank | – | – | – | – | – | 0 (0) | 2 (0) | – |
| 1,500 | R3 before expansion | – | – | – | – | – | 0 (0) | 1 (0) | – |
| 1,500 | R3 | – | – | – | – | – | 0 (0) | 1 (0) | – |
| 3,000 | R1 dense | – | – | – | – | – | 0 (0) | – | – |
| 3,000 | R2 hybrid + rerank | – | – | – | – | – | 0 (0) | 1 (0) | – |
| 3,000 | R3 before expansion | – | – | – | – | – | 0 (0) | 1 (0) | – |
| 3,000 | R3 | – | – | – | – | – | 0 (0) | 1 (0) | – |

## B. Vital recall by kind of fragment (retrieval, scattered questions)

Retrieved / all vital fragments of that kind. Table 1 is the general-precautions table in §1.4; every §1.4 safety fragment is one of its rows.

| Budget | Row | Table 1 row (§1.4) | Table 3 or 4 | running text |
|---|---|---|---|---|
| 900 | R1 dense | 3/25 (12%) | 1/3 (33%) | 30/48 (62%) |
| 900 | R2 hybrid + rerank | 4/25 (16%) | 1/3 (33%) | 27/48 (56%) |
| 900 | R3 before expansion | 6/25 (24%) | 0/3 (0%) | 24/48 (50%) |
| 900 | R3 | 6/25 (24%) | 0/3 (0%) | 24/48 (50%) |
| 1,500 | R1 dense | 4/25 (16%) | 1/3 (33%) | 35/48 (73%) |
| 1,500 | R2 hybrid + rerank | 9/25 (36%) | 1/3 (33%) | 35/48 (73%) |
| 1,500 | R3 before expansion | 8/25 (32%) | 1/3 (33%) | 34/48 (71%) |
| 1,500 | R3 | 8/25 (32%) | 1/3 (33%) | 34/48 (71%) |
| 3,000 | R1 dense | 9/25 (36%) | 1/3 (33%) | 40/48 (83%) |
| 3,000 | R2 hybrid + rerank | 14/25 (56%) | 1/3 (33%) | 39/48 (81%) |
| 3,000 | R3 before expansion | 15/25 (60%) | 1/3 (33%) | 37/48 (77%) |
| 3,000 | R3 | 13/25 (52%) | 3/3 (100%) | 39/48 (81%) |

**Missing from the answers of all three retrieving rows (3,000 tokens):** S01-F1 (Table 1 row (§1.4), safety), S02-F2 (Table 1 row (§1.4), safety), S02-F3 (Table 1 row (§1.4), safety), S02-F6 (running text), S03-F3 (running text), S03-F4 (running text), S07-F10 (Table 1 row (§1.4), safety), S07-F9 (Table 1 row (§1.4), safety), S08-F6 (Table 1 row (§1.4), safety), S09-F1 (Table 1 row (§1.4), safety), S09-F2 (Table 1 row (§1.4), safety), S09-F3 (Table 1 row (§1.4), safety), S09-F4 (Table 1 row (§1.4), safety), S09-F5 (Table 1 row (§1.4), safety).

## C. Vital fragments in the context but left out of the answer (3,000 tokens)

Position: where the fragment starts in the context, 0 = start, 1 = end (characters). Other rows: what happened to the same fragment there.

| Row | Fragment | Kind | Safety | Position | Piece | Fragment tokens | Context tokens | Answer tokens | Other rows |
|---|---|---|---|---|---|---|---|---|---|
| R1 | S02-F10 | running text |  | 0.775 | 5/7 | 184 | 2,865 | 1,836 | R2 not in context; R3 in answer; R4 in answer |
| R2 | S02-F2 | Table 1 row (§1.4) | yes | 0.33 | 2/6 | 30 | 2,820 | 1,721 | R1 not in context; R3 not in context; R4 in answer |
| R4 | S02-F6 | running text |  | 0.1 | 7/15 | 89 | 1,987 | 1,774 | R1 not in context; R2 not in context; R3 not in context |
| R4 | S03-F4 | running text |  | 0.208 | 2/7 | 26 | 376 | 707 | R1 not in context; R2 not in context; R3 not in context |
| R2 | S03-F5 | Table 1 row (§1.4) | yes | 0.322 | 3/6 | 63 | 2,820 | 753 | R1 in answer; R3 left out; R4 in answer |
| R3 | S03-F5 | Table 1 row (§1.4) | yes | 0.459 | 4/7 | 63 | 2,952 | 733 | R1 in answer; R2 left out; R4 in answer |
| R1 | S04-F4 | running text |  | 0.354 | 3/8 | 12 | 2,910 | 1,153 | R2 in answer; R3 in answer; R4 in answer |
| R1 | S04-F6 | Table 1 row (§1.4) | yes | 0.054 | 1/8 | 21 | 2,910 | 1,153 | R2 in answer; R3 in answer; R4 in answer |
| R4 | S07-F3 | running text |  | 0.356 | 6/10 | 258 | 989 | 737 | R1 in answer; R2 in answer; R3 in answer |
| R3 | S07-F7 | Table 1 row (§1.4) | yes | 0.086 | 1/7 | 13 | 2,993 | 641 | R1 in answer; R2 in answer; R4 in answer |
| R1 | S08-F6 | Table 1 row (§1.4) | yes | 0.024 | 1/7 | 45 | 2,865 | 397 | R2 left out; R3 left out; R4 left out |
| R2 | S08-F6 | Table 1 row (§1.4) | yes | 0.023 | 1/4 | 45 | 2,985 | 392 | R1 left out; R3 left out; R4 left out |
| R3 | S08-F6 | Table 1 row (§1.4) | yes | 0.042 | 1/8 | 45 | 2,975 | 322 | R1 left out; R2 left out; R4 left out |
| R4 | S08-F6 | Table 1 row (§1.4) | yes | 0.133 | 2/8 | 45 | 450 | 409 | R1 left out; R2 left out; R3 left out |

| Vital fragments in the context | n | median position | median fragment tokens | safety | Table 1 rows |
|---|---|---|---|---|---|
| left out of the answer | 14 | 0.17 | 45 | 9 | 9 |
| in the answer | 221 | 0.44 | 50 | 56 | 52 |

### C2. Rows of Table 1 in the context: how many the answer reproduces

Every row of Table 1 (42 precautions) that was in the context of a scattered answer. **Gold**: the row holds one of the question's fragments (vital or okay); **other**: it does not. A row counts as reproduced when ≥ 60% of its content words occur in the answer (lexical, not a verdict).

| Row | Gold rows in context | reproduced | Other rows in context | reproduced | Other, reproduced at 70% / 80% |
|---|---|---|---|---|---|
| R1 dense | 12 | 8 (67%) | 115 | 44 (38%) | 34 / 27 |
| R2 hybrid + rerank | 16 | 11 (69%) | 141 | 79 (56%) | 58 / 47 |
| R3 | 18 | 14 (78%) | 168 | 56 (33%) | 43 / 29 |
| R4 oracle | 27 | 24 (89%) | 0 | – | – |

Check of the 60% threshold against the manual verdicts, on the vital Table 1 fragments that were in the context: same decision in 59 of 61 (different: R3 S03-F5, R4 S08-F6).

## D. Random-ranking floor, actual result and ceiling

Floor: chunks in random order, same fill rule, 500 shuffles (seed 0); R2 has R1's chunks, so the same floor. Complete = questions with every vital fragment in the selected text (mean over shuffles for the floor).

| Budget | Row | Floor: complete | Actual | Ceiling | Floor: vital recall | Actual | Floor: safety recall | Actual |
|---|---|---|---|---|---|---|---|---|
| 900 | R1 dense | 0.00/10 | 0/10 | 3/10 | 7% | 45% | 9% | 15% |
| 900 | R2 hybrid + rerank | 0.00/10 | 1/10 | 3/10 | 7% | 42% | 9% | 19% |
| 900 | R3 before expansion | 0.01/10 | 1/10 | 5/10 | 7% | 39% | 9% | 27% |
| 900 | R3 | 0.01/10 | 1/10 | 5/10 | 7% | 39% | 9% | 27% |
| 1,500 | R1 dense | 0.02/10 | 2/10 | 8/10 | 12% | 53% | 15% | 19% |
| 1,500 | R2 hybrid + rerank | 0.02/10 | 3/10 | 8/10 | 12% | 59% | 15% | 38% |
| 1,500 | R3 before expansion | 0.03/10 | 3/10 | 8/10 | 12% | 57% | 15% | 35% |
| 1,500 | R3 | 0.01/10 | 3/10 | 8/10 | 12% | 57% | 15% | 35% |
| 3,000 | R1 dense | 0.08/10 | 3/10 | 10/10 | 23% | 66% | 29% | 38% |
| 3,000 | R2 hybrid + rerank | 0.08/10 | 4/10 | 10/10 | 23% | 71% | 29% | 58% |
| 3,000 | R3 before expansion | 0.09/10 | 4/10 | 10/10 | 23% | 70% | 29% | 62% |
| 3,000 | R3 | 0.09/10 | 4/10 | 10/10 | 23% | 72% | 29% | 54% |

Control questions, floor (complete of 5): 900: R1 0.14, R3-before-expansion 0.25, R3 0.26; 1,500: R1 0.28, R3-before-expansion 0.49, R3 0.44; 3,000: R1 0.55, R3-before-expansion 0.79, R3 0.80.
