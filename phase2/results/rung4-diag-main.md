# Rung 4 design diagnostic: main-channel misses of S-25 at 3,000

Prereg §10.5 diagnosis, made before rung 4's variants are written. No model is run: R2's main ranking (`runs/R2`) and S-25's selection (`runs/S-25`). Rank = R2 rank of the first window holding ≥ 50% of one of the fragment's spans.

## Vital non-safety fragments missed at 3,000

| Fragment | R2 rank | Section | What |
|---|---|---|---|
| S01-F3 | 18 | §3.3 | how to fit packing rings over the shaft |
| S01-F4 | 8 | §3.3 | ring sequence, lantern ring position, ring count by group |
| S01-F5 | 8 | §3.3 | gland halves and nuts, not tight |
| S02-F6 | 45 | §7.5 | impeller removal steps (cross-reference to §7.5; same steps printed in §7.3, §7.6, §7.8) |
| S02-F8 | 8 | §7.7 | steps 12–13 (remove both bearings, inspect) |
| S02-F9 | 9 | §7.7 | steps 14–16 (install bearings, retaining rings) |
| S02-F10 | 14 | §7.7 | steps 17–22 (shaft, sleeve, housing, casing, key, impeller on) |
| S02-F11 | 38 | §7.7 | Table 4 impeller locating values |
| S02-F12 | 24 | §7.7 | steps 23–27 (seat impeller, set location per Table 4) |
| S02-F13 | 24 | §7.7 | steps 28–33 (coupling, align, grease, connect, start) |
| S03-F3 | 32 | §2.4 | expansion loops or joints for hot liquids |
| S03-F4 | 19 | §2.3 | cold alignment setting when bearings are cooled |
| S04-F1 | 12 | §3.1 | oil-lubricated bearings not lubricated at the factory |
| S04-F5 | 12 | §2.8 | check rotation with coupling disconnected |
| S09-F8 | 42 | §7.5 | Table 3 clearances |

## Main windows S-25 selects at 3,000 in those questions

**S01** (8 main windows, 2220 tokens of 2250): *The gland on this pump keeps leaking way past normal, and tightening it doesn't help anymore. How do I repack it and get it back in service?*

| R2 rank | Window | Section | Gold chars |
|---|---|---|---|
| 1 | F41 | §7.1 | 420 |
| 2 | F31 | §3.7 | 657 |
| 3 | F33 | §5.1 | 0 |
| 4 | F49 | §7.6 | 0 |
| 5 | F28 | §3.3 | 0 |
| 6 | F27 | §3.3 | 0 |
| 7 | F29 | §3.4 | 0 |
| 15 | F30 | §3.6 | 0 |

**S02** (7 main windows, 2055 tokens of 2250): *The bearings on the power end are shot (noisy, running hot). It's the grease-lubed version. What's the full job to swap them and put the pump back together right?*

| R2 rank | Window | Section | Gold chars |
|---|---|---|---|
| 1 | F49 | §7.6 | 638 |
| 2 | F56 | §7.7 | 510 |
| 3 | F23 | §2.8 | 0 |
| 4 | F40 | §6.7 | 294 |
| 5 | F7 | §1.4 | 119 |
| 6 | F4 | §1.4 | 145 |
| 7 | F5 | §1.4 | 0 |

**S03** (7 main windows, 2010 tokens of 2250): *This pump is going to operate at around 240 °F from now on. Is there anything I need to add or change on the install before we run it that hot?*

| R2 rank | Window | Section | Gold chars |
|---|---|---|---|
| 1 | F31 | §3.7 | 178 |
| 2 | F10 | §1.4 | 344 |
| 3 | F30 | §3.6 | 550 |
| 4 | F24 | §3.1 | 0 |
| 5 | F32 | §4.3 | 178 |
| 6 | F7 | §1.4 | 0 |
| 7 | F4 | §1.4 | 0 |

**S04** (7 main windows, 2010 tokens of 2250): *New pump just set and piped, oil-lubed frame, never been run. What to check before I bump it, and what to watch during the first run?*

| R2 rank | Window | Section | Gold chars |
|---|---|---|---|
| 1 | F31 | §3.7 | 606 |
| 2 | F25 | §3.1 | 324 |
| 3 | F56 | §7.7 | 0 |
| 4 | F7 | §1.4 | 357 |
| 5 | F24 | §3.1 | 591 |
| 6 | F41 | §7.1 | 0 |
| 7 | F40 | §6.7 | 0 |

**S09** (8 main windows, 2175 tokens of 2250): *The impeller's eaten up from cavitation. How do I pull it and get a new one in?*

| R2 rank | Window | Section | Gold chars |
|---|---|---|---|
| 1 | F48 | §7.5 | 871 |
| 2 | F47 | §7.5 | 10 |
| 3 | F58 | §7.8 | 0 |
| 4 | F49 | §7.6 | 387 |
| 5 | F43 | §7.3 | 0 |
| 6 | F42 | §7.3 | 0 |
| 7 | F57 | §7.7 | 0 |
| 8 | F44 | §7.3 | 0 |
