# Rung 6 diagnostics (3,000 tokens)

No model run; read from `runs/`. Found = references (B-a, B-b), continuations (B-b) or gap-query windows (B-c); k = cap on follow-ups.

| Row | Question | k | Found | Follow-ups in | Selected | Displaced | Vital gained | Vital lost |
|---|---|---|---|---|---|---|---|---|
| B-a | S01 | 2 | 8 | F25, F45 | F25 | F44, F43, P16, P17, P43 | – | – |
| B-a | S02 | 2 | 12 | F25, F44 | F25 | F23 | – | – |
| B-a | S03 | 2 | 1 | F44 | F44 | F34 | – | – |
| B-a | S04 | 2 | 7 | F24, F26 | F24, F26 | F36, P45, P5, P43 | – | – |
| B-a | S05 | 2 | 6 | F27, F25 | F27, F25 | F37, F26 | – | – |
| B-a | S07 | 2 | 5 | F44, F25 | F44, F25 | F36, F41 | – | – |
| B-a | S08 | 2 | 2 | F44 | F44 | F36, F34 | – | – |
| B-a | S09 | 2 | 3 | F44, F45 | F44, F45 | F55, F57, P83, P16, P20, P21 | – | – |
| B-a | S10 | 2 | 8 | F27, F45 | F27 | F29 | – | – |
| B-a | C01 | 2 | 11 | F45, F27 | F45 | F52, F23 | – | – |
| B-a | C02 | 2 | 4 | F31 | F31 | F50 | – | – |
| B-a | C03 | 2 | 1 | F44 | F44 | F8, F7, P24, P55, P46, P5, P38, P47, P41, P48, P39, P42, P36 | – | – |
| B-a | C04 | 2 | 2 | F25 | F25 | F3, P13 | – | – |
| B-a | C05 | 2 | 8 | F44, F23 | F44, F23 | F25, F13, P15, P19, P21, P83 | – | – |
| B-a | N01 | 2 | 4 | F45, F26 | F45 | F53 | – | – |
| B-a | N02 | 2 | 2 | F45, F27 | F45 | F59 | – | – |
| B-a | N03 | 2 | 7 | F24, F25 | F24, F25 | F27, F42 | – | – |
| B-b | S01 | 2 | 9 | F25, F60 | F25, F60 | F44, F43, P17, P43 | – | – |
| B-b | S02 | 2 | 15 | F57, F42 | F57, F42 | F50, F23 | S02-F6 | S02-F8 |
| B-b | S03 | 2 | 3 | F35, F44 | F35 | F13 | – | – |
| B-b | S04 | 2 | 10 | F24, F37 | F24, F37 | F36, F40, P45, P5, P43 | – | – |
| B-b | S05 | 2 | 7 | F42, F27 | F42, F27 | F37, F26, P3, P45 | – | – |
| B-b | S06 | 2 | 2 | F23, F37 | F23 | F3, P52, P31 | – | – |
| B-b | S07 | 2 | 7 | F42, F49 | F42, F49 | F36, F41 | – | – |
| B-b | S08 | 2 | 4 | F37, F23 | F37 | F34 | – | – |
| B-b | S09 | 2 | 7 | F44, F59 | F44, F59 | F55, F57, P83, P16, P20, P21 | – | – |
| B-b | S10 | 2 | 11 | F27, F42 | F27 | F29 | – | – |
| B-b | C01 | 2 | 15 | F45, F57 | F45 | F52, F23 | – | – |
| B-b | C02 | 2 | 7 | F51, F31 | F51 | F50 | – | – |
| B-b | C03 | 2 | 3 | F37, F44 | F37, F44 | F8, F7, P24, P55, P46, P5, P38, P47, P41, P48, P39, P42, P36 | – | – |
| B-b | C04 | 2 | 3 | F41, F25 | F41, F25 | F40, F3, P13, P46 | – | – |
| B-b | C05 | 2 | 11 | F44, F42 | F44, F42 | F25, F13, P51, P14, P17, P27, P41, P15, P19, P21, P83 | – | – |
| B-b | N01 | 2 | 7 | F59, F45 | F59 | F53 | – | – |
| B-b | N02 | 2 | 5 | F45, F60 | F45 | F59 | – | – |
| B-b | N03 | 2 | 9 | F24, F25 | F24, F25 | F27, F42 | – | – |
| B-c | S01 | 2 | 4 | F31, F28 | F31 | F44, F43 | S01-F6 | – |
| B-c | S02 | 2 | 4 | F57, F25 | F57 | F23 | S02-F6 | – |
| B-c | S03 | 2 | 4 | F33, F27 | F33 | F13 | – | – |
| B-c | S04 | 2 | 4 | F56, F22 | F56, F22 | F36, F40 | – | – |
| B-c | S05 | 2 | 4 | F36, F42 | F36, F42 | F37, F26 | – | – |
| B-c | S06 | 2 | 4 | F7, F8 | F7, F8 | F3, F22, P29 | – | – |
| B-c | S07 | 2 | 4 | F42, F58 | F42 | F41 | – | – |
| B-c | S08 | 2 | 4 | F5, F13 | F5 | F34 | – | – |
| B-c | S09 | 2 | 4 | F44, F53 | F44, F53 | F55, F57 | – | – |
| B-c | S10 | 2 | 4 | F56, F51 | F56 | F24, F29, P29 | – | – |
| B-c | C01 | 2 | 4 | F45, F53 | F45 | F52, F23 | – | – |
| B-c | C02 | 2 | 4 | F56, F52 | F56 | F50 | – | – |
| B-c | C03 | 2 | 4 | F22, F48 | F22, F48 | F8, F7, P24, P55, P46, P5, P38, P47, P41, P48, P39, P42, P36 | – | – |
| B-c | C04 | 2 | 4 | F7, F6 | F7, F6 | F40, F3 | – | – |
| B-c | C05 | 2 | 4 | F44, F45 | F44, F45 | F25, F13, P83 | – | – |
| B-c | N01 | 2 | 4 | F42, F59 | F42 | F48, F53, P16 | – | – |
| B-c | N02 | 2 | 4 | F39, F45 | F39 | F59 | – | – |
| B-c | N03 | 2 | 4 | F45, F39 | F45 | F27, F42 | – | – |

Questions with no follow-up and no change are left out.

| Row | Follow-ups in (18 q.) | Selected | Questions with a follow-up |
|---|---|---|---|
| B-a | 29 | 23 | 17 |
| B-b | 36 | 28 | 18 |
| B-c | 36 | 25 | 18 |

## B-c gap queries at 3,000 (`query_cache/gap-v1.jsonl`; empty lists: 0 of 108 calls)

- **S01**: `How to install stuffing box packing rings and lantern ring in stuffing box` · `How to install gland halves and tighten gland nuts evenly on stuffing box`
- **S02**: `How to install grease-lubed bearings with shields and grease seals correctly?` · `What grease type and quantity to use when re-lubricating grease-lubed bearings?`
- **S03**: `What are the specific installation requirements for frame cooling water and quench gland connections when operating temperature exceeds 220°F?` · `Does the manual specify any additional lubrication oil grades or bearing cooling measures required for continuous operation above 180°F?`
- **S04**: `What specific oil grade and viscosity are recommended for oil-lubed pump frames?` · `What are the correct steps to prime the pump and verify rotation direction before starting?`
- **S05**: `How to adjust stuffing box gland nuts evenly while pump is running to fix excessive leakage` · `What causes stuffing box packing to wear out or fail to seal properly in industrial pumps`
- **S06**: `protective devices for running pump with closed suction valve` · `risks of operating pump with blocked suction line`
- **S07**: `How to measure wear ring clearance between impeller hub and casing wearing ring` · `Procedure for removing impeller to inspect suction and discharge wearing ring clearances`
- **S08**: `What specific valve types and their required locations are mandated for the discharge line during installation?` · `How should the discharge line be supported and aligned to prevent imposing strain on the pump flanges?`
- **S09**: `How to install new impeller on shaft after replacing wearing rings` · `Steps to assemble pump casing and suction cover after impeller installation`
- **S10**: `How much grease to add when grease appears at relief fitting and annual overhaul interval` · `What specific grease type and consistency is required for pump bearing housings`
- **C01**: `What is the specific oil grade and viscosity required for oil-lubed bearing frames?` · `What are the oil capacity specifications for Groups S, M, and L oil-lubed frames?`
- **C02**: `spider insert coupling gap specification` · `jaw coupling spider insert gap distance`
- **C03**: `How to drain pump casing and remove liquid before winter storage in unheated building` · `Procedure for winterizing pump to prevent freezing and cracking of casing`
- **C04**: `pump manual high amps tripping overload pump side causes mechanical defects` · `pump manual excessive power consumption causes impeller clearance shaft binding misalignment`
- **C05**: `What specific spare parts are recommended for each pump group size in section 7.9?` · `Which parts are interchangeable among pumps of the same group size according to section 7.9?`
- **N01**: `impeller nut torque specification ft-lbs` · `impeller nut tightening torque requirements`
- **N02**: `NPSHr curve performance data duty point specific pump model` · `NPSH required rating table operating conditions flow rate head`
- **N03**: `mechanical seal replacement interval hours` · `mechanical seal life expectancy maintenance schedule`
