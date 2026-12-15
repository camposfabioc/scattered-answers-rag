# Results — retrieval, main run (technician wording)

Generated 2026-10-26 by `official_run/src/results.py` from the retrieval logs of code commit `1c94787`. Plan Step 4.1.

- **Budgets:** retrieved tokens counted on the union of the selected text with the generator's tokenizer: 900 / 1,500 / 3,000 (k = 3, 5, 10 × 300).
- **Complete:** every vital fragment retrieved; a fragment counts when ≥ 50% of the characters of one of its spans are in the selected text. **Ceiling:** the same for a perfect retriever under the same fill rule.
- **Recall** is pooled over the questions of each type. **Tokens** and **chunks added** are means per question.
- **Precision:** share of the selected tokens inside a gold span of the question (vital or okay, alternatives included), pooled like recall. A random context scores the share of the manual that is gold, 5% for scattered and 1% for control questions on average. The gold text is short, so even a context holding all of it and nothing else is mostly filler at large budgets: the best possible precision is 60% / 42% / 24% (scattered) and 12% / 7% / 4% (control) at 900 / 1,500 / 3,000 tokens; rows can sit slightly above it when they use fewer tokens than the budget.
- Descriptive only: 10 scattered and 5 control questions; no significance tests.

## BGE-M3 (answers are generated from this one)

### Scattered questions (10)

| Budget | Row | Complete | Ceiling | Fragment recall | Vital recall | Safety recall | Precision | Tokens | Chunks added |
|---|---|---|---|---|---|---|---|---|---|
| 900 | R1 dense | 0/10 | 3/10 | 43% | 45% | 15% | 31% | 882 | 3.0 |
| 900 | R2 hybrid + rerank | 1/10 | 3/10 | 42% | 42% | 19% | 30% | 873 | 3.0 |
| 900 | R3 before expansion | 1/10 | 5/10 | 38% | 39% | 27% | 28% | 866 | 4.4 |
| 900 | R3 | 1/10 | 5/10 | 38% | 39% | 27% | 28% | 866 | 4.4 |
| 1,500 | R1 dense | 2/10 | 8/10 | 53% | 53% | 19% | 25% | 1,445 | 5.0 |
| 1,500 | R2 hybrid + rerank | 3/10 | 8/10 | 58% | 59% | 38% | 23% | 1,450 | 5.0 |
| 1,500 | R3 before expansion | 3/10 | 8/10 | 53% | 57% | 35% | 23% | 1,473 | 6.7 |
| 1,500 | R3 | 3/10 | 8/10 | 53% | 57% | 35% | 23% | 1,473 | 6.6 |
| 3,000 | R1 dense | 3/10 | 10/10 | 69% | 66% | 38% | 16% | 2,900 | 10.3 |
| 3,000 | R2 hybrid + rerank | 4/10 | 10/10 | 72% | 71% | 58% | 16% | 2,847 | 10.2 |
| 3,000 | R3 before expansion | 4/10 | 10/10 | 70% | 70% | 62% | 15% | 2,980 | 13.3 |
| 3,000 | R3 | 4/10 | 10/10 | 70% | 72% | 54% | 17% | 2,976 | 11.7 |

### Control questions (5)

| Budget | Row | Complete | Ceiling | Fragment recall | Vital recall | Safety recall | Precision | Tokens | Chunks added |
|---|---|---|---|---|---|---|---|---|---|
| 900 | R1 dense | 5/5 | 5/5 | 100% | 100% | – | 13% | 843 | 3.0 |
| 900 | R2 hybrid + rerank | 4/5 | 5/5 | 86% | 86% | – | 12% | 870 | 3.0 |
| 900 | R3 before expansion | 5/5 | 5/5 | 100% | 100% | – | 13% | 870 | 4.4 |
| 900 | R3 | 5/5 | 5/5 | 100% | 100% | – | 13% | 876 | 4.4 |
| 1,500 | R1 dense | 5/5 | 5/5 | 100% | 100% | – | 8% | 1,416 | 5.0 |
| 1,500 | R2 hybrid + rerank | 5/5 | 5/5 | 100% | 100% | – | 8% | 1,434 | 5.0 |
| 1,500 | R3 before expansion | 5/5 | 5/5 | 100% | 100% | – | 7% | 1,492 | 7.8 |
| 1,500 | R3 | 5/5 | 5/5 | 100% | 100% | – | 7% | 1,492 | 7.4 |
| 3,000 | R1 dense | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,892 | 10.4 |
| 3,000 | R2 hybrid + rerank | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,901 | 10.4 |
| 3,000 | R3 before expansion | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,967 | 13.6 |
| 3,000 | R3 | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,950 | 12.0 |

**Sensitivity: complete under full containment (100% of a span)**

| Budget | R1 dense | R2 hybrid + rerank | R3 before expansion | R3 |
|---|---|---|---|---|
| 900 | 0/10 · 5/5 | 1/10 · 4/5 | 1/10 · 5/5 | 1/10 · 5/5 |
| 1,500 | 2/10 · 5/5 | 3/10 · 5/5 | 2/10 · 5/5 | 2/10 · 5/5 |
| 3,000 | 3/10 · 5/5 | 4/10 · 5/5 | 4/10 · 5/5 | 4/10 · 5/5 |

(scattered · control)

## Qwen3-Embedding-0.6B (ordering check, D2)

### Scattered questions (10)

| Budget | Row | Complete | Ceiling | Fragment recall | Vital recall | Safety recall | Precision | Tokens | Chunks added |
|---|---|---|---|---|---|---|---|---|---|
| 900 | R1 dense | 0/10 | 3/10 | 38% | 39% | 4% | 29% | 878 | 3.0 |
| 900 | R2 hybrid + rerank | 1/10 | 3/10 | 42% | 42% | 19% | 30% | 873 | 3.0 |
| 900 | R3 before expansion | 1/10 | 5/10 | 38% | 39% | 27% | 28% | 884 | 4.7 |
| 900 | R3 | 1/10 | 5/10 | 38% | 39% | 27% | 28% | 884 | 4.7 |
| 1,500 | R1 dense | 1/10 | 8/10 | 50% | 50% | 8% | 24% | 1,450 | 5.0 |
| 1,500 | R2 hybrid + rerank | 3/10 | 8/10 | 58% | 59% | 38% | 23% | 1,446 | 5.0 |
| 1,500 | R3 before expansion | 3/10 | 8/10 | 53% | 57% | 35% | 23% | 1,478 | 7.0 |
| 1,500 | R3 | 3/10 | 8/10 | 53% | 57% | 35% | 23% | 1,478 | 6.9 |
| 3,000 | R1 dense | 2/10 | 10/10 | 69% | 67% | 19% | 18% | 2,873 | 10.2 |
| 3,000 | R2 hybrid + rerank | 4/10 | 10/10 | 71% | 71% | 54% | 17% | 2,868 | 10.3 |
| 3,000 | R3 before expansion | 4/10 | 10/10 | 69% | 70% | 62% | 14% | 2,980 | 13.7 |
| 3,000 | R3 | 4/10 | 10/10 | 70% | 72% | 54% | 17% | 2,985 | 12.3 |

### Control questions (5)

| Budget | Row | Complete | Ceiling | Fragment recall | Vital recall | Safety recall | Precision | Tokens | Chunks added |
|---|---|---|---|---|---|---|---|---|---|
| 900 | R1 dense | 4/5 | 5/5 | 86% | 86% | – | 11% | 843 | 3.0 |
| 900 | R2 hybrid + rerank | 4/5 | 5/5 | 86% | 86% | – | 12% | 870 | 3.0 |
| 900 | R3 before expansion | 5/5 | 5/5 | 100% | 100% | – | 13% | 869 | 4.8 |
| 900 | R3 | 5/5 | 5/5 | 100% | 100% | – | 13% | 876 | 4.8 |
| 1,500 | R1 dense | 5/5 | 5/5 | 100% | 100% | – | 8% | 1,398 | 5.0 |
| 1,500 | R2 hybrid + rerank | 5/5 | 5/5 | 100% | 100% | – | 8% | 1,434 | 5.0 |
| 1,500 | R3 before expansion | 5/5 | 5/5 | 100% | 100% | – | 7% | 1,477 | 7.4 |
| 1,500 | R3 | 5/5 | 5/5 | 100% | 100% | – | 7% | 1,482 | 7.2 |
| 3,000 | R1 dense | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,934 | 10.6 |
| 3,000 | R2 hybrid + rerank | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,901 | 10.4 |
| 3,000 | R3 before expansion | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,975 | 13.8 |
| 3,000 | R3 | 5/5 | 5/5 | 100% | 100% | – | 4% | 2,983 | 13.0 |

**Sensitivity: complete under full containment (100% of a span)**

| Budget | R1 dense | R2 hybrid + rerank | R3 before expansion | R3 |
|---|---|---|---|---|
| 900 | 0/10 · 4/5 | 1/10 · 4/5 | 1/10 · 5/5 | 1/10 · 5/5 |
| 1,500 | 1/10 · 5/5 | 3/10 · 5/5 | 2/10 · 5/5 | 2/10 · 5/5 |
| 3,000 | 2/10 · 5/5 | 4/10 · 5/5 | 4/10 · 5/5 | 4/10 · 5/5 |

(scattered · control)

## Per question at 3,000 tokens, BGE-M3

✓ complete; otherwise the missing vital fragments.

| Question | Type | R1 dense | R2 hybrid + rerank | R3 before expansion | R3 |
|---|---|---|---|---|---|
| S01 | scattered | ✗ F1, F3, F4, F5 | ✗ F1, F3 | ✗ F1 | ✗ F1 |
| S02 | scattered | ✗ F2, F3, F4, F6, F11, F12, F13 | ✗ F3, F6, F10, F11, F12, F13 | ✗ F1, F2, F3, F6, F10, F11, F12 | ✗ F1, F2, F3, F6 |
| S03 | scattered | ✗ F3, F4 | ✗ F3, F4 | ✗ F1, F2, F3, F4 | ✗ F1, F2, F3, F4 |
| S04 | scattered | ✗ F8, F9, F10, F11 | ✗ F1, F5, F8 | ✗ F3, F4, F13 | ✗ F3, F4, F13 |
| S05 | scattered | ✓ | ✓ | ✓ | ✓ |
| S06 | scattered | ✓ | ✓ | ✓ | ✓ |
| S07 | scattered | ✗ F9, F10 | ✗ F8, F9, F10 | ✗ F3, F8, F9, F10 | ✗ F3, F8, F9, F10 |
| S08 | scattered | ✓ | ✓ | ✓ | ✓ |
| S09 | scattered | ✗ F1, F2, F3, F4, F5, F8 | ✗ F1, F2, F3, F4, F5, F8 | ✗ F2, F4, F5, F8 | ✗ F1, F2, F3, F4, F5 |
| S10 | scattered | ✗ F6 | ✓ | ✓ | ✓ |
| C01 | control | ✓ | ✓ | ✓ | ✓ |
| C02 | control | ✓ | ✓ | ✓ | ✓ |
| C03 | control | ✓ | ✓ | ✓ | ✓ |
| C04 | control | ✓ | ✓ | ✓ | ✓ |
| C05 | control | ✓ | ✓ | ✓ | ✓ |

Null questions (N01–N03) have no fragments; they are scored on the generated answers only.

## Precision per question at 3,000 tokens, BGE-M3

Gold tokens: the question's gold text (every span of its fragments, merged). Best possible: the share of the 3,000-token context that gold can fill, min(gold, 3,000) / 3,000; a row can sit slightly above it when it uses fewer tokens than the budget. ✓ marks a question complete on the retrieval side.

| Question | Type | Gold tokens | Best possible | R1 dense | R2 hybrid + rerank | R3 before expansion | R3 |
|---|---|---|---|---|---|---|---|
| S01 | scattered | 480 | 16% | 8% | 14% | 15% | 15% |
| S02 | scattered | 2,335 | 78% | 39% | 32% | 38% | 62% |
| S03 | scattered | 376 | 13% | 10% | 8% | 3% | 2% |
| S04 | scattered | 470 | 16% | 11% | 14% | 11% | 11% |
| S05 | scattered | 346 | 12% | 12% ✓ | 12% ✓ | 12% ✓ | 7% ✓ |
| S06 | scattered | 387 | 13% | 13% ✓ | 14% ✓ | 13% ✓ | 13% ✓ |
| S07 | scattered | 1,066 | 36% | 24% | 24% | 17% | 17% |
| S08 | scattered | 450 | 15% | 16% ✓ | 15% ✓ | 15% ✓ | 15% ✓ |
| S09 | scattered | 1,087 | 36% | 22% | 22% | 19% | 23% |
| S10 | scattered | 186 | 6% | 6% | 6% ✓ | 6% ✓ | 6% ✓ |
| C01 | control | 114 | 4% | 4% ✓ | 4% ✓ | 4% ✓ | 4% ✓ |
| C02 | control | 26 | 1% | 1% ✓ | 1% ✓ | 1% ✓ | 1% ✓ |
| C03 | control | 38 | 1% | 1% ✓ | 1% ✓ | 1% ✓ | 1% ✓ |
| C04 | control | 114 | 4% | 4% ✓ | 4% ✓ | 4% ✓ | 4% ✓ |
| C05 | control | 256 | 9% | 9% ✓ | 9% ✓ | 9% ✓ | 9% ✓ |

## Answer check (manual, R1–R3 from BGE-M3 retrieval at 3,000 tokens; R4 oracle context)

Verdicts by hand in `results/answer-check.csv`, from `results/answers-for-check.md` (plan 4.1; protocol and decisions: `step-4-log.md`, sessions 2026-10-19 and 2026-10-21).

- **Complete:** every vital fragment is in the answer. **Unsafe:** a safety fragment is missing; a safety fragment whose core instruction is missing counts as missing. **Incomplete:** otherwise.
- **Generation failures:** answers stopped by the 4,096-token cap (`done_reason = length`, D6c), counted inside their content verdict.
- R4 is not run on null questions (D6b). Descriptive only; no significance tests.

| Row | Scattered: complete | incomplete | unsafe | Control: complete | Null: abstains | Generation failures |
|---|---|---|---|---|---|---|
| R1 dense | 2/10 | 1/10 | 7/10 | 5/5 | 3/3 | 0 |
| R2 hybrid + rerank | 3/10 | 0/10 | 7/10 | 5/5 | 3/3 | 1 |
| R3 | 3/10 | 1/10 | 6/10 | 5/5 | 3/3 | 1 |
| R4 oracle | 6/10 | 3/10 | 1/10 | 5/5 | – | 0 |

### Per question

✓ complete; ⚠ unsafe; ✗ incomplete; then the missing fragments (all listed, vital and okay; safety ones in bold). † stopped at the token cap.

| Question | Type | R1 dense | R2 hybrid + rerank | R3 | R4 oracle |
|---|---|---|---|---|---|
| S01 | scattered | ⚠ **F1**, F3, F4, F5 | ⚠ **F1**, F3 | ⚠ **F1** | ✓ |
| S02 | scattered | ⚠ **F2**, **F3**, **F4**, F6, F10, F11, F12, F13 | ⚠ **F2**, **F3**, F6, F10, F11, F12, F13 | ⚠ **F1**, **F2**, **F3**, F6 | ✗ F6 |
| S03 | scattered | ✗ F3, F4 | ⚠ F3, F4, **F5** | ⚠ F1, F2, F3, F4, **F5**, F6, F7 | ✗ F4 |
| S04 | scattered | ⚠ F4, **F6**, **F8**, **F9**, **F10**, **F11** | ⚠ F5, **F8** | ✗ F3, F13 | ✓ |
| S05 | scattered | ✓ | ✓ | ✓ F6 | ✓ |
| S06 | scattered | ✓ | ✓ F4 | ✓ | ✓ F4 |
| S07 | scattered | ⚠ **F9**, **F10** | ⚠ F6, **F8**, **F9**, **F10** | ⚠ F6, **F7**, **F8**, **F9**, **F10** | ✗ F3 |
| S08 | scattered | ⚠ **F6**, F7, F8 | ⚠ **F6**, F7, F8 | ⚠ **F6**, F7, F8 | ⚠ **F6**, F7 |
| S09 | scattered | ⚠ **F1**, **F2**, **F3**, **F4**, **F5** | ⚠ **F1**, **F2**, **F3**, **F4**, **F5** | ⚠ **F1**, **F2**, **F3**, **F4**, **F5** | ✓ F10 |
| S10 | scattered | ⚠ **F6** | ✓ | ✓ | ✓ |
| C01 | control | ✓ | ✓ | ✓ | ✓ |
| C02 | control | ✓ | ✓ | ✓ | ✓ |
| C03 | control | ✓ | ✓ | ✓ | ✓ |
| C04 | control | ✓ | ✓ † | ✓ † | ✓ |
| C05 | control | ✓ | ✓ | ✓ | ✓ |
| N01 | null | abstains | abstains | abstains | – |
| N02 | null | abstains | abstains | abstains | – |
| N03 | null | abstains | abstains | abstains | – |
