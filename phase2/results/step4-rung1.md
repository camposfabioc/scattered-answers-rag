| Row | Complete | Incomplete | Unsafe | Controls | Nulls | Vital pairs | Safety pairs | Unrelated T1 rows reproduced (in context) | Gold T1 rows reproduced (in context) | Median words | Gen. failures | s / question | Peak VRAM MiB | Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R2 | 3 | 0 | 7 | 5/5 | 3/3 | 49/76 | 13/26 | 79 (141) | 11 (16) | 337 | 1 | 7.9 | – | reference (A1) |
| R4 | 5 | 4 | 1 | 5/5 | 0/0 | 68/76 | 25/26 | 0 (0) | 24 (27) | 303 | 0 | 4.6 | – | reference (A1) |
| G0 | 3 | 2 | 5 | 4/5 | 3/3 | 57/76 | 21/26 | 86 (171) | 23 (32) | 446 | 2 | 10.8 | 9084 | incumbent |
| G4-a | 3 | 2 | 5 | 2/5 | 3/3 | 35/76 | 13/26 | 82 (171) | 16 (32) | 160 | 11 | 95.3 | 9106 | DROP: §4 not met; controls 2/5; generation failures 11 > 2 |
| G4-b | 0 | 2 | 8 | 3/5 | 3/3 | 40/76 | 17/26 | 49 (171) | 22 (32) | 348 | 0 | 5.8 | 13622 | DROP: §4 not met; controls 3/5 |
| G4-c | 1 | 2 | 7 | 4/5 | 3/3 | 31/76 | 15/26 | 58 (171) | 21 (32) | 332 | 2 | 26.4 | 13631 | DROP: §4 not met; controls 4/5 |

A1 manual verdicts (scattered complete / incomplete / unsafe): R2 3 / 0 / 7; R4 6 / 3 / 1.
