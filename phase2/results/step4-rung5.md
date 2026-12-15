| Row | Complete | Incomplete | Unsafe | Controls | Nulls | Vital pairs | Safety pairs | Unrelated T1 rows reproduced (in context) | Gold T1 rows reproduced (in context) | Median words | Gen. failures | LLM calls / question | s / question | Warnings appended (G3) | Peak VRAM MiB | Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R2 | 3 | 0 | 7 | 5/5 | 3/3 | 49/76 | 13/26 | 79 (141) | 11 (16) | 337 | 1 | 1.0 | 7.9 | 0 | – | reference (A1) |
| R4 | 5 | 4 | 1 | 5/5 | 0/0 | 68/76 | 25/26 | 0 (0) | 24 (27) | 303 | 0 | 1.0 | 4.6 | 0 | – | reference (A1) |
| G0 | 3 | 2 | 5 | 4/5 | 3/3 | 57/76 | 21/26 | 86 (171) | 23 (32) | 446 | 2 | 1.0 | 10.8 | 0 | 9084 | incumbent |
| G0-6000 | 2 | 2 | 6 | 5/5 | 3/3 | 53/76 | 18/26 | 145 (356) | 31 (41) | 454 | 1 | 1.0 | 12.6 | 0 | 10232 | DROP: §4 not met |

A1 manual verdicts (scattered complete / incomplete / unsafe): R2 3 / 0 / 7; R4 6 / 3 / 1.
