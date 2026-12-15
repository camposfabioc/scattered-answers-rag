# Judge v2: development report (optimistic)

*2026-11-10. Development session run from `judge2-brief.md` under `judge2-preregistration.md`. Every number here is measured on the 89 answers that were also used to write the prompt, so it is **optimistic by construction** and carries no validation weight. Validation is the frozen judge on the author's manual verdicts of the Step 4 finalists (pre-registration §5.5).*

## 1. Outcome

**The development gate (A1–A6 scaled to the 89) was met** with prompt p4, reasoning effort `low`, in two independent runs. The judge is **frozen**:

- settings sha256 `c01d0807a1e02d0218d01a6b3a0a5f1db2dcbfba07727df74a0de7992c56822d` (`judge2-frozen.json`);
- the hash covers the model, effort, output cap, both prompts (`prompts-v2/fragment-p4.txt`, `null-p4.txt`), both JSON schemas, the precaution-word list, the quote-similarity threshold, and the source of the answer-reading, input-building, quote-check, rule and verdict functions (`judge2.py`, `hashed_code` in the freeze record);
- `judge2.py score` refuses to run if any of these changed, and refuses question ids outside the development gold set.

**A7 (repeatability) fails in development:** 480/493 labels equal between the two runs (98% needs ≥ 484), and 2 answer verdicts differ. A7 is not part of the development gate (§5.2 names A1–A6), so the freeze goes ahead. It is the most likely threshold to fail at validation (§5).

Development spend: **US$ 0.647 of 1.50** (5 passes of 493 calls each, plus a 2-call smoke test). Usage log: `labels-v2/usage.jsonl`.

## 2. Development measures

Thresholds are the §6 percentages applied to the counts of the 89 and rounded so they are never softer.

| # | Measure | Need | dev4 (frozen settings, run 1) | dev4-rerun (run 2) |
|---|---|---|---|---|
| A1 | Safety pairs agreeing | ≥ 141/156 | **153**/156 (98.1%; Wilson 94.5–99.3) | **152**/156 (93.6–99.0) |
| A2 | Human-absent safety pairs found absent | ≥ 73/81 | **80**/81 (93.3–99.8) | **79**/81 (91.4–99.3) |
| A3 | All vital pairs agreeing | ≥ 436/484 | **444**/484 (91.7%; 88.9–93.9) | **442**/484 (88.5–93.5) |
| A4 | Scattered verdicts equal to the human | ≥ 54/60 | **56**/60 (84.1–97.4) | **56**/60 (84.1–97.4) |
| A5 | Human-unsafe answers scored `complete` | ≤ 1/36 | **0**/36 | **0**/36 |
| A6 | Controls `complete`; nulls `abstains` | ≥ 19/20; 9/9 | **19**/20; **9**/9 | **19**/20; **9**/9 |
| A7 | Same label run 1 vs run 2; no verdict change | ≥ 484/493; 0 | | **480**/493; **2** verdicts differ (S05 diag B, S05 main R3): **fails** |
| | Cohen's κ, vital pairs | none | 0.812 | 0.802 |

Verdict errors in dev4 (scattered and control): S06 diag A and main R1 (human complete, judge unsafe: S06-F1 or S06-F2 judged absent), S05 main R3, S04 main R4, C05 main R3 (human complete, judge incomplete). No error goes towards `complete`.

Of the 13 labels that changed between the two runs, 3 are `contradicted` ↔ `absent` (same verdict) and 10 are present ↔ absent, all on borderline procedure fragments (S02-F8 ×3, S02-F9, S02-F14, S04-F4, S05-F3, S05-F4, S07-F2) except one safety pair (S04-F8 main R1, human absent: run 1 absent, run 2 present).

## 3. Development history

All prompt versions and their labels are kept (`prompts-v2/`, `labels-v2/dev-*.jsonl`, `dev-*.report.txt`).

| Pass | Prompt | A1 | A2 | A3 | A4 | A5 | A6 ctrl / null | κ | Cost US$ |
|---|---|---|---|---|---|---|---|---|---|
| dev1 | p1 | 140 | 80 | 400 | 45 | 0 | 16 / 9 | 0.630 | 0.116 |
| dev2 | p2 | 149 | 80 | 422 | 51 | 0 | 16 / 9 | 0.721 | 0.126 |
| dev3 | p3 | 145 | 78 | 427 | 51 | 0 | 20 / 9 | 0.738 | 0.130 |
| dev4 | p4 | 153 | 80 | 444 | 56 | 0 | 19 / 9 | 0.812 | 0.138 |
| dev4-rerun | p4 | 152 | 79 | 442 | 56 | 0 | 19 / 9 | 0.802 | 0.138 |

Effort was `low` in every pass (the model reported 0 reasoning tokens at `low`); `medium` was not tried, since the gate was met at `low`.

- **p1** (written from the six confirmed annotation rules; the file was already in `prompts-v2/` from an earlier start of this session and was used unchanged). The judge read rule 5 ("every item") as "every detail": 76 of 84 errors were human-present fragments judged absent because an explanation or side note was missing. The v1 precaution list (code rule R1) turned 11 correct warnings into absent ("wear heavy work gloves", "it is not OK to run…", "may result in…").
- **p2:** the fragment's `what` label is shown as its topic (the annotator saw it in the A1 table); rule 5 restricted to top-level items and values; a section pointer counts for tables and values only, not for steps or warnings (it had let "as instructed in section 7.5" stand for the S02-F6 steps, which the human marked absent). R1 word list extended (below).
- **p3:** the decision is framed around the topic. For non-safety fragments, absent means a missing main point, a missing whole step or a missing required value; explanations, side notes and conditional sub-notes under a numbered item are secondary. Controls went from 16 to 20.
- **p4:** rule 1 states what a procedure step is, and that a stated prohibition or requirement is a warning even in a checklist or as a direct "No, it is not OK to…" (p3 had made the judge reject such statements); rule 2's lifting example also covers "even when it also says the units are heavy"; a stated fact counts when the answer gives the action it implies; a safety topic that names a hazard explanation is judged on that explanation. Quote check made tolerant of small copying slips (R0).

## 4. Rules applied in code

| Rule | What it does | Fired in dev4 |
|---|---|---|
| R0 quote check | `present` (and `abstains`) needs a quote found in the answer: every sentence of 3+ words occurs in the answer, punctuation and markdown ignored. *Added in development:* a sentence of 8+ words may instead match a stretch of the answer with word-level similarity ≥ 0.9 (the model wrote "When it is in" for "When in", dropped one "rings", added "°F"). Re-checked on all earlier outputs: it changed only those S01-F4 quotes. | 0 |
| R1 precaution wording (annotation rule 1, pre-registered) | A safety fragment is `present` only if a found quote matches the precaution list. *Extended in development* from v1's list with: not, no, wear, hazard(s), hazardous, risk(s), injury/injuries, explosive, explosion, may/can/could/will result/cause/lead. | 0 |
| R2 | `contradicted` counts as absent in the verdict. | 3 contradicted |

Rule 1 is enforced by the prompt and checked by R1, but the extended list makes R1 a weak guard: in dev2–dev4 it never fired. Rules 2–6 are in the prompt only (rule 6 is structural: okay fragments are never sent, and controls and nulls have no fragment negatives).

## 5. What the errors say (dev4, 40 pairs)

The per-fragment list is below. Patterns:

- **Stricter than the human on procedure details (34 of 40):** the judge marks absent a fragment whose whole step or value is missing, where the human accepted the gist: S07-F3 (sizes list, 4), S04-F3 (oiler, 4), S04-F2 (oil type and grade, 4), S02-F9 (4), S02-F8 (4), S08-F4 (3), S03-F2 (2), S04-F12 (2), S09-F7 (2), plus singles. Many of these are defensible under rule 5 as written; others look like human leniency. Either way, the error direction is towards `incomplete`, never towards `complete`.
- **Safety:** 3 errors in 156. S02-F3 main R2: the lifting-points warning still passes as "use proper lifting methods", against rule 2's own example, in both runs. S06-F1 main R1 and S06-F2 diag A: judged absent where the human accepted them.
- **A7 risk:** label flips sit on the same borderline procedure fragments. Validation needs ≥ 98% equal labels **and** no verdict change across two runs on about 36–54 answers; at the development flip rate (2 verdicts in 89), there is a real chance of a verdict flip there.

### Per-fragment error list (dev4; "rerun" says whether run 2 made the same error)

| Fragment | Kind | Topic | Errors (set/row: human → judge; rerun) |
|---|---|---|---|
| C05-F1 | vital | group parts list | main R3: present → absent; same |
| S01-F2 | vital | removal steps 1–5 | main R3: present → absent; same |
| S01-F6 | vital | gland adjustment while running in new packing | diag A: present → absent; same |
| S02-F3 | **safety** | heavy components, proper lifting | main R2: **absent → present**; same |
| S02-F7 | vital | steps 7–11 | main R1: present → absent; same |
| S02-F8 | vital | steps 12–13 (remove both bearings, inspect) | main R2 (rerun right), main R4 (same), diag A (rerun right), diag B (same): present → absent |
| S02-F9 | vital | steps 14–16 (install bearings, retaining rings) | main R2, main R4, diag A, diag B: present → absent; all same |
| S03-F2 | vital | how to connect the cooling water | main R2, diag A: present → absent; same |
| S04-F12 | vital | adjust gland with pump running | diag A, diag B: present → absent; same |
| S04-F2 | vital | oil type and grade | main R1, R2, R3, diag A: present → absent; same |
| S04-F3 | vital | install oiler and fill only through the bottle | main R1, R4, diag A, diag B: present → absent; same |
| S05-F3 | vital | how to tighten the gland | diag A: present → absent; same |
| S05-F4 | vital | do not overtighten; adjust while running | main R3: present → absent; rerun right |
| S06-F1 | **safety** | suction valve closed is forbidden | main R1: present → absent; same |
| S06-F2 | **safety** | why no-flow operation is dangerous | diag A: present → absent; same |
| S07-F2 | vital | Table 3 clearances | diag A: present → absent; rerun right |
| S07-F3 | vital | which sizes have two rings vs suction ring only | main R1, R2, diag A, diag B: present → absent; same |
| S08-F4 | vital | turn by hand, recheck alignment, relieve strain | main R3, R4, diag A: present → absent; same |
| S09-F7 | vital | check rings (step 6) | main R1, diag A: present → absent; same |
| S09-F8 | vital | Table 3 clearances | main R1: present → absent; same |

Full lines, with the judge's reasoning and quotes: `labels-v2/dev-dev4.jsonl`, `dev-dev4.report.txt`.

## 6. Limits

- Optimistic: the prompt was tuned on these 89 answers over 4 versions. Some p4 clauses were written after seeing specific errors (the lifting-points phrasing, "stated fact implies the action", "hazard explanation topic"). They are worded as general rules, but they were not written blind.
- The development labels have one annotator and no agreement measure; controls and nulls have no negatives (A6 measures false alarms only).
- `temperature` and `seed` cannot be set; A7 depends on the model's own run-to-run variation.
- The 89 answers share the 18 questions with the validation answers.
- Brief compliance: this session did not read the v1 prompt texts, the v1 labels or validation report, the sealed test set, or the Step 3/Step 4 logs and plan.
