# Rung 5 diagnostics

No model run; read from `runs/`. Ranks are per single unit (window or warning); scoring uses the union of the selected text.

## 1. Rank of S-25's vital misses at 3,000 in each variant's ranking

Main channel holds 7–8 windows at 3,000; the safety channel's share holds about 14–27 units.

| Fragment | Channel | S-25 | R-a | R-b | R-c | R-d |
|---|---|---|---|---|---|---|
| S01-F3 | main | 18 | 10 ✓ | 11 ✓ | 35 | 15 |
| S01-F4 | main | 8 | 4 ✓ | 6 ✓ | 38 | 8 |
| S01-F5 | main | 8 | 4 ✓ | 6 ✓ | 38 | 8 |
| S02-F6 | main | 45 | 45 | 45 | 33 | 8 |
| S02-F8 | main | 8 | 8 ✓ | 7 ✓ | 8 | 9 |
| S02-F9 | main | 9 | 4 ✓ | 6 ✓ | 9 | 10 |
| S02-F10 | main | 14 | 7 ✓ | 3 ✓ | 13 | 14 |
| S02-F11 | main | 38 | 38 | 38 | 32 | 33 |
| S02-F12 | main | 24 | 14 | 15 | 43 | 23 |
| S02-F13 | main | 24 | 14 | 15 | 43 | 23 |
| S03-F3 | main | 32 | 32 | 32 | 13 | 13 |
| S03-F4 | main | 19 | 22 | 20 | 22 | 21 |
| S04-F1 | main | 12 | 3 ✓ | 3 ✓ | 12 | 12 |
| S04-F5 | main | 12 | 3 ✓ | 3 ✓ | 12 | 12 |
| S04-F6 | safety | 23 | 22 | 19 ✓ | 23 | 23 |
| S07-F7 | safety | 24 | 2 ✓ | 4 ✓ | 24 | 24 |
| S07-F9 | safety | 18 | 15 ✓ | 9 ✓ | 18 | 18 |
| S07-F10 | safety | 36 | 13 ✓ | 7 ✓ | 36 | 36 |
| S09-F1 | safety | 46 | 6 ✓ | 6 ✓ | 46 | 46 |
| S09-F8 | main | 42 | 42 | 42 | 39 | 59 |

✓ = retrieved at 3,000 in that row.

## 2. General warnings in the context at 3,000 (questions out of 18)

| Row | W01 (§1.2) | W09 (§1.4 opening) |
|---|---|---|
| S-25 | 14 | 16 |
| R-a | 18 | 18 |
| R-b | 10 | 17 |
| R-c | 13 | 16 |
| R-d | 13 | 16 |

## 3. Vital fragments S-25 gets at 3,000 and a variant loses

| Row | Lost |
|---|---|
| R-a | S01-F6, S02-F4, S09-F5 |
| R-b | S01-F6, S02-F4 |
| R-c | – |
| R-d | – |
