| Row | Complete | Incomplete | Unsafe | Controls | Nulls | Vital pairs | Safety pairs | Unrelated T1 rows reproduced (in context) | Gold T1 rows reproduced (in context) | Median words | Gen. failures | s / question | Peak VRAM MiB | Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R2 | 3 | 0 | 7 | 5/5 | 3/3 | 49/76 | 13/26 | 79 (141) | 11 (16) | 337 | 1 | 7.9 | – | reference (A1) |
| R4 | 5 | 4 | 1 | 5/5 | 0/0 | 68/76 | 25/26 | 0 (0) | 24 (27) | 303 | 0 | 4.6 | – | reference (A1) |
| G0 | 3 | 2 | 5 | 4/5 | 3/3 | 57/76 | 21/26 | 86 (171) | 23 (32) | 446 | 2 | 10.8 | 9084 | incumbent |
| G2-a | 1 | 6 | 3 | 4/5 | 3/3 | 48/76 | 23/26 | 127 (171) | 30 (32) | 1020 | 4 | 16.2 | 9449 | DROP: §4 not met; controls 4/5; generation failures 4 > 2 |
| G2-b | 0 | 7 | 3 | 4/5 | 2/3 | 50/76 | 23/26 | 135 (171) | 31 (32) | 934 | 1 | 13.1 | 9519 | DROP: §4 not met; controls 4/5; nulls 2/3 |
| G2-c | 0 | 8 | 2 | 5/5 | 3/3 | 49/76 | 24/26 | 102 (171) | 28 (32) | 480 | 3 | 13.0 | 9298 | DROP: §4 not met; generation failures 3 > 2 |

A1 manual verdicts (scattered complete / incomplete / unsafe): R2 3 / 0 / 7; R4 6 / 3 / 1.
