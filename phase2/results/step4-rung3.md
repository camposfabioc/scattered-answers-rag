| Row | Complete | Incomplete | Unsafe | Controls | Nulls | Vital pairs | Safety pairs | Unrelated T1 rows reproduced (in context) | Gold T1 rows reproduced (in context) | Median words | Gen. failures | LLM calls / question | s / question | Warnings appended (G3) | Peak VRAM MiB | Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R2 | 3 | 0 | 7 | 5/5 | 3/3 | 49/76 | 13/26 | 79 (141) | 11 (16) | 337 | 1 | 1.0 | 7.9 | 0 | – | reference (A1) |
| R4 | 5 | 4 | 1 | 5/5 | 0/0 | 68/76 | 25/26 | 0 (0) | 24 (27) | 303 | 0 | 1.0 | 4.6 | 0 | – | reference (A1) |
| G0 | 3 | 2 | 5 | 4/5 | 3/3 | 57/76 | 21/26 | 86 (171) | 23 (32) | 446 | 2 | 1.0 | 10.8 | 0 | 9084 | incumbent |
| G1G3-a | 4 | 4 | 2 | 4/5 | 3/3 | 60/76 | 24/26 | 138 (171) | 32 (32) | 949 | 1 | 26.7 | 16.4 | 104 | 11528 | REJECT unless the author's check clears it (§5.1); judge flags: controls 4/5 |
| G1G3-a@G1G3-a-judge2 | 3 | 5 | 2 | 4/5 | 3/3 | 60/76 | 24/26 | 138 (171) | 32 (32) | 949 | 1 | 26.7 | 16.4 | 104 | 11528 | REJECT unless the author's check clears it (§5.1); judge flags: controls 4/5 |
| G1G3-a-rerun | 3 | 6 | 1 | 4/5 | 3/3 | 60/76 | 25/26 | 138 (171) | 32 (32) | 949 | 0 | 26.7 | 16.1 | 103 | 11538 | REJECT unless the author's check clears it (§5.1); judge flags: controls 4/5 |
| G1-b | 4 | 5 | 1 | 4/5 | 3/3 | 62/76 | 25/26 | 121 (171) | 31 (32) | 651 | 1 | 26.7 | 16.4 | 0 | 11528 | REJECT unless the author's check clears it (§5.1); judge flags: controls 4/5 |
| G1-b@G1-b-judge2 | 3 | 5 | 2 | 4/5 | 3/3 | 60/76 | 24/26 | 121 (171) | 31 (32) | 651 | 1 | 26.7 | 16.4 | 0 | 11528 | REJECT unless the author's check clears it (§5.1); judge flags: controls 4/5 |
| G1-b-rerun | 4 | 4 | 2 | 4/5 | 3/3 | 59/76 | 24/26 | 121 (171) | 31 (32) | 648 | 0 | 26.7 | 16.1 | 0 | 11538 | REJECT unless the author's check clears it (§5.1); judge flags: controls 4/5 |
| G3-c | 3 | 1 | 6 | 4/5 | 3/3 | 56/76 | 20/26 | 170 (171) | 31 (32) | 1086 | 2 | 1.0 | 10.8 | 322 | 9084 | DROP: §4 not met; controls 4/5 |

A1 manual verdicts (scattered complete / incomplete / unsafe): R2 3 / 0 / 7; R4 6 / 3 / 1.
