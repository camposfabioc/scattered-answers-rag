# Judge v2: validation report

Pre-registration `judge2-preregistration.md` §5.5 and §6. Frozen judge: `gpt-6-luna`, prompt p4, effort low, settings sha256 `c01d0807a1e0…`.
Validation set: the author's blind manual verdicts on the three Step 4 finalists (G0, G1-b, O-a), 18 answers each: 54 answers, 249 vital pairs. Two judge runs; cost US$ 0.1712 of the 0.50 validation budget.

## Result: **FAIL**

| # | Measure | Run 1 | Need | Result | Wilson 95% | Run 2 (info) |
|---|---|---|---|---|---|---|
| A1 | Safety pairs: agreement with the author | 68/78 | >= 71 | FAIL | [0.780, 0.929] | 65/78 |
| A2 | Human-absent safety pairs the judge also finds absent | 1/1 | >= 1 | PASS | [0.207, 1.000] | 1/1 |
| A3 | All vital pairs: agreement | 207/249 | >= 225 | FAIL | [0.780, 0.873] | 206/249 |
| A4 | Scattered verdicts equal to the author's | 18/30 | >= 27 | FAIL | [0.423, 0.754] | 15/30 |
| A5 | Human-unsafe answers the judge scores complete | 0/1 | <= 1 | PASS |  | 0/1 |
| A6_control | Controls scored complete | 13/15 | >= 15 | FAIL |  | 13/15 |
| A6_null | Nulls scored abstains | 9/9 | = 9 | PASS |  | 9/9 |
| A7 | Repeatability, run 1 vs run 2 | 247/258 same labels; 5 verdict(s) differ | >= 253 and 0 | FAIL | | |

Cohen's κ on the vital pairs: 0.363 (run 2: 0.356). Code rules applied (run 1): {'R1': 1}; contradicted labels: 1.
A2 rests on 1 human-absent safety pairs (< 20): decided by the rule, but weakly informative (§6).
Verdicts that differ between runs: G0 S03 (incomplete / unsafe), G1-b S02 (unsafe / incomplete), G1-b S04 (incomplete / unsafe), O-a S04 (incomplete / unsafe), O-a S10 (complete / unsafe).

## Scattered verdicts, author × judge (run 1)

| Author \ judge | complete | incomplete | unsafe |
|---|---|---|---|
| complete | 10 | 3 | 6 |
| incomplete | 0 | 7 | 3 |
| unsafe | 0 | 0 | 1 |

## Per finalist, scattered complete / incomplete / unsafe

| Finalist | Author | Judge run 1 |
|---|---|---|
| G0 | 7 / 3 / 0 | 3 / 2 / 5 |
| G1-b | 6 / 4 / 0 | 4 / 4 / 2 |
| O-a | 6 / 3 / 1 | 3 / 4 / 3 |

## Pair disagreements, run 1 (42)

By kind: procedure human absent → judge present: 2; procedure human present → judge absent: 30; safety human present → judge absent: 10.

| Finalist | Fragment | Kind | Author | Judge | Rule | Judge's quotes found |
|---|---|---|---|---|---|---|
| G0 | S01-F1 | safety | present | absent |  |  |
| G0 | S01-F3 | vital | present | absent |  |  |
| G1-b | S01-F3 | vital | present | absent |  |  |
| O-a | S01-F3 | vital | present | absent |  |  |
| G0 | S01-F6 | vital | present | absent |  |  |
| O-a | S01-F6 | vital | present | absent |  |  |
| G0 | S02-F10 | vital | present | absent |  |  |
| G1-b | S02-F10 | vital | present | absent |  |  |
| O-a | S02-F11 | vital | present | absent |  |  |
| O-a | S02-F12 | vital | present | absent |  |  |
| G0 | S02-F13 | vital | present | absent |  |  |
| G1-b | S02-F13 | vital | present | absent |  |  |
| O-a | S02-F13 | vital | present | absent |  |  |
| O-a | S02-F3 | safety | present | absent | R1 | Assembled units and components are heavy. Lift only at identified poin |
| G1-b | S02-F4 | safety | present | absent |  |  |
| G0 | S02-F6 | vital | present | absent |  |  |
| G1-b | S02-F6 | vital | present | absent |  |  |
| O-a | S02-F6 | vital | present | absent |  |  |
| G0 | S02-F8 | vital | present | absent |  |  |
| G0 | S02-F9 | vital | present | absent |  |  |
| O-a | S02-F9 | vital | present | absent |  |  |
| O-a | S04-F1 | vital | present | absent |  |  |
| G0 | S04-F13 | vital | absent | present |  | Final alignment can only be accomplished after the unit has been run u |
| O-a | S04-F13 | vital | absent | present |  | Final alignment can only be accomplished after the unit has been run u |
| G0 | S04-F2 | vital | present | absent |  |  |
| O-a | S04-F2 | vital | present | absent |  |  |
| G0 | S04-F3 | vital | present | absent |  |  |
| G1-b | S04-F3 | vital | present | absent |  |  |
| O-a | S04-F3 | vital | present | absent |  |  |
| G0 | S04-F6 | safety | present | absent |  |  |
| G0 | S05-F5 | safety | present | absent |  |  |
| G1-b | S06-F2 | safety | present | absent |  |  |
| G0 | S07-F10 | safety | present | absent |  |  |
| G0 | S07-F3 | vital | present | absent |  |  |
| G1-b | S07-F3 | vital | present | absent |  |  |
| O-a | S07-F3 | vital | present | absent |  |  |
| O-a | S07-F9 | safety | present | absent |  |  |
| G0 | S08-F3 | vital | present | contradicted |  |  |
| G0 | S08-F6 | safety | present | absent |  |  |
| O-a | S08-F6 | safety | present | absent |  |  |
| O-a | S09-F7 | vital | present | absent |  |  |
| O-a | S09-F8 | vital | present | absent |  |  |

Errors per fragment: S01-F1 1, S01-F3 3, S01-F6 2, S02-F10 2, S02-F11 1, S02-F12 1, S02-F13 3, S02-F3 1, S02-F4 1, S02-F6 3, S02-F8 1, S02-F9 2, S04-F1 1, S04-F13 2, S04-F2 2, S04-F3 3, S04-F6 1, S05-F5 1, S06-F2 1, S07-F10 1, S07-F3 3, S07-F9 1, S08-F3 1, S08-F6 2, S09-F7 1, S09-F8 1.

If every threshold passes, v2 is validated for later use; if any fails, it is not validated. Either way no Step 4 choice is affected: the judge only screened, and the final choice was made on the author's verdicts (§6).
