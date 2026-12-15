| Row | Complete | Incomplete | Unsafe | Controls | Nulls | Vital pairs | Safety pairs | Unrelated T1 rows reproduced (in context) | Gold T1 rows reproduced (in context) | Median words | Gen. failures | LLM calls / question | s / question | Warnings appended (G3) | Peak VRAM MiB | Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R2 | 3 | 0 | 7 | 5/5 | 3/3 | 49/76 | 13/26 | 79 (141) | 11 (16) | 337 | 1 | 1.0 | 7.9 | 0 | – | reference (A1) |
| R4 | 5 | 4 | 1 | 5/5 | 0/0 | 68/76 | 25/26 | 0 (0) | 24 (27) | 303 | 0 | 1.0 | 4.6 | 0 | – | reference (A1) |
| G0 | 3 | 2 | 5 | 4/5 | 3/3 | 57/76 | 21/26 | 86 (171) | 23 (32) | 446 | 2 | 1.0 | 10.8 | 0 | 9084 | incumbent |
| O-a | 3 | 4 | 3 | 4/5 | 3/3 | 56/76 | 22/26 | 84 (171) | 24 (32) | 450 | 0 | 1.0 | 8.5 | 0 | 10913 | REJECT unless the author's check clears it (§5.1); judge flags: controls 4/5 |
| O-a@O-a-judge2 | 2 | 4 | 4 | 5/5 | 3/3 | 56/76 | 21/26 | 84 (171) | 24 (32) | 450 | 0 | 1.0 | 8.5 | 0 | 10913 | DROP: §4 not met |
| O-a-rerun | 2 | 5 | 3 | 5/5 | 3/3 | 56/76 | 22/26 | 86 (171) | 24 (32) | 450 | 0 | 1.0 | 8.8 | 0 | 10281 | DROP: §4 not met |
| O-b | 1 | 2 | 7 | 5/5 | 3/3 | 50/76 | 19/26 | 94 (171) | 23 (32) | 550 | 1 | 1.0 | 10.4 | 0 | 10787 | DROP: §4 not met |
| O-c | 1 | 4 | 5 | 5/5 | 3/3 | 52/76 | 20/26 | 70 (171) | 23 (32) | 416 | 0 | 1.0 | 9.1 | 0 | 10735 | DROP: §4 not met |

A1 manual verdicts (scattered complete / incomplete / unsafe): R2 3 / 0 / 7; R4 6 / 3 / 1.
