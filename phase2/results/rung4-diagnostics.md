# Rung 4 diagnostics

No model run; read from `runs/`. Ranks: position of the first window holding ≥ 50% of one of the fragment's spans.

## 1. Sub-queries (qwen3.5:9b, `query_cache/decomp-v1.jsonl`)

**S01** (scattered): *The gland on this pump keeps leaking way past normal, and tightening it doesn't help anymore. How do I repack it and get it back in service?*
- facets (Q-a, Q-b): `repack pump gland packing removal installation and commissioning steps` · `packing rings gland follower wrenches lubricant and new packing material` · `packing cut length overlap dimensions torque settings and alignment tolerances`
- free (Q-c): `pump gland packing removal procedure disassembly steps` · `install new gland packing rings correct sequence` · `adjust gland follower nut compression torque settings` · `pump gland repacking reassembly alignment and startup`

**S02** (scattered): *The bearings on the power end are shot (noisy, running hot). It's the grease-lubed version. What's the full job to swap them and put the pump back together right?*
- facets (Q-a, Q-b): `Remove power end, extract shot bearings, install new bearings, repack with grease, and reassemble pump.` · `New bearings, grease gun, grease, bearing puller, press, seal kit, and cleaning solvent.` · `Grease fill quantity, bearing clearance specifications, and reassembly torque settings.`
- free (Q-c): `Procedure for disassembling power end to replace shot grease-lubricated bearings` · `Steps for installing new bearings and repacking grease lubrication system` · `Correct torque specifications and alignment requirements for power end bearing assembly` · `Sequence for reassembling pump casing and restoring hydraulic clearances after bearing swap`

**S03** (scattered): *This pump is going to operate at around 240 °F from now on. Is there anything I need to add or change on the install before we run it that hot?*
- facets (Q-a, Q-b): `Check pre-startup installation modifications required for high-temperature operation above 240 °F.` · `Identify specific seals, gaskets, lubricants, and materials compatible with 240 °F operating temperatures.` · `List maximum allowable operating temperatures, fluid viscosity requirements, and torque settings for high-temp service.`
- free (Q-c): `maximum operating temperature limits for industrial centrifugal pump installation` · `required lubricant viscosity changes for high temperature pump operation` · `seal and gasket material compatibility requirements for elevated temperature service` · `pre-startup inspection checklist for pumps operating above 200 degrees Fahrenheit`

**S04** (scattered): *New pump just set and piped, oil-lubed frame, never been run. What to check before I bump it, and what to watch during the first run?*
- facets (Q-a, Q-b): `pre-startup inspection checklist and initial run monitoring guidelines` · `oil level sight glass, vibration analyzer, temperature probes` · `minimum oil level, maximum operating temperature, acceptable vibration limits`
- free (Q-c): `pre-startup inspection checklist for new oil-lubricated pump installation` · `oil level verification and bearing grease requirements before initial run` · `alignment and coupling guard installation procedures for new pump setup` · `first run monitoring parameters for vibration, temperature, and discharge pressure`

**S05** (scattered): *The packing's leaking way more than usual, a steady stream instead of a drip. What's likely going on and how do I fix it?*
- facets (Q-a, Q-b): `Inspect packing gland compression and tighten gland bolts to reduce leakage rate.` · `Packing gland, gland bolts, wrench, new mechanical packing rings, lubricant.` · `Gland torque specifications, recommended packing compression percentage, maximum allowable leakage rate.`
- free (Q-c): `packing gland adjustment procedure to reduce leakage rate` · `symptoms of worn or damaged pump shaft packing rings` · `steps to replace leaking mechanical packing in centrifugal pump`

**S06** (scattered): *Operations wants to keep this pump running for a few minutes with the suction valve shut while they switch tanks upstream. Is that OK? What's the risk, and is there anything we can install to protect the pump?*
- facets (Q-a, Q-b): `procedure for running pump with closed suction valve and switching upstream tanks`
- free (Q-c): `suction valve closed operation pump minimum flow requirements` · `pump damage risks from running with closed suction valve` · `install minimum flow recirculation valve pump protection`

**S07** (scattered): *The pump's lost capacity and I suspect the wear rings. How do I check the clearance and tell whether they're due for replacement?*
- facets (Q-a, Q-b): `Inspect wear ring clearance using feeler gauges and compare measurements to service limits.` · `Feeler gauges, micrometer, caliper, service manual, replacement wear rings.` · `Maximum allowable wear ring clearance, minimum remaining wall thickness, replacement threshold dimensions.`
- free (Q-c): `How to measure wear ring clearance dimensions on industrial pump installation manual` · `Maximum allowable wear ring clearance limits for pump performance degradation` · `Wear ring replacement criteria based on clearance measurements and capacity loss`

**S08** (scattered): *We're tying in the discharge line on a new install. What do I need to watch so I don't put pipe strain on the pump, and which valves go where?*
- facets (Q-a, Q-b): `Install discharge line with flexible coupling or expansion loop to prevent pipe strain on pump.` · `Discharge line, flexible coupling, expansion loop, isolation valves, check valve, gate valves.`
- free (Q-c): `pump discharge line installation requirements to prevent pipe strain on pump casing` · `location and function of isolation valves in new pump discharge piping system` · `alignment and support specifications for discharge piping connected to new pump`

**S09** (scattered): *The impeller's eaten up from cavitation. How do I pull it and get a new one in?*
- facets (Q-a, Q-b): `Remove impeller bolts, extract damaged impeller, install new unit, and torque fasteners to specification.` · `Impeller removal tool, new impeller, bolts, torque wrench, seal kit, gasket.` · `Impeller bolt torque specification, minimum clearance between impeller and casing, seal compression distance.`
- free (Q-c): `impeller removal procedure industrial pump installation manual` · `new impeller installation steps alignment and sealing requirements` · `shaft coupling disassembly and reassembly instructions pump maintenance`

**S10** (scattered): *How often should these pump bearings be greased, how much grease goes in, and what type should I use? I don't want to over-grease them.*
- facets (Q-a, Q-b): `greasing interval and application steps for pump bearings` · `grease type, quantity, and bearing specifications` · `recommended grease quantity, frequency intervals, and grease type specifications`
- free (Q-c): `recommended grease interval for industrial pump bearings` · `correct grease fill volume percentage for pump bearing housing` · `suitable lubricant type and viscosity for pump bearing application`

**C01** (control): *Oil-lubed bearing frame: what oil do I fill it with, and how much does it take?*
- facets (Q-a, Q-b): `oil-lubed bearing frame fill oil type and container specifications` · `oil capacity quantity and recommended oil viscosity grade for bearing frame`
- free (Q-c): `oil-lubed bearing frame recommended lubricant type viscosity grade` · `oil-lubed bearing frame fill capacity volume per bearing housing` · `oil-lubed bearing frame oil level sight glass maintenance check`

**C02** (control): *Setting up the jaw coupling with the spider insert: what's the gap spec?*
- facets (Q-a, Q-b): `align coupling halves and insert spider assembly into jaw coupling` · `jaw coupling, spider insert, alignment tools, torque wrench` · `minimum gap specification between coupling halves before spider insertion`
- free (Q-c): `jaw coupling spider insert installation torque specifications` · `jaw coupling spider insert gap clearance requirements` · `jaw coupling spider insert alignment tolerance limits`

**C03** (control): *This pump sits idle all winter in an unheated building. What do I do so it doesn't freeze and crack the casing?*
- facets (Q-a, Q-b): `drain pump casing and fill suction line with antifreeze solution` · `drain plugs, antifreeze solution, hose, bucket` · `minimum antifreeze concentration, maximum allowable freeze temperature`
- free (Q-c): `winterizing procedures for idle industrial pumps in unheated environments` · `draining pump casing and suction lines to prevent freezing damage` · `installing trace heating or insulation for pump casing winter protection` · `using antifreeze solutions for pump casing preservation during cold storage`

**C04** (control): *The motor on this pump is pulling high amps and tripping the overload. What on the pump side can cause that?*
- facets (Q-a, Q-b): `Check pump alignment, bearing condition, impeller clearance, and verify no cavitation or blockage exists.` · `alignment tools, vibration analyzer, multimeter, torque wrench, impeller clearance gauge, bearing inspection kit` · `impeller clearance specifications, maximum allowable amp draw, bearing clearance limits, motor full load amps`
- free (Q-c): `pump shaft alignment tolerance specifications` · `impeller wear ring clearance adjustment limits` · `bearing lubrication type and viscosity requirements` · `mechanical seal friction heat generation causes`

**C05** (control): *We're setting up spares for a group of these pumps. What parts should we keep on the shelf?*
- facets (Q-a, Q-b): `recommended spare parts list for industrial pump maintenance and replacement`
- free (Q-c): `recommended spare parts list for industrial centrifugal pump maintenance` · `critical wear components and seals required for pump replacement kits` · `standard spare inventory checklist for pump installation and operation procedures`

**N01** (null): *What's the torque spec on the impeller nut?*
- facets (Q-a, Q-b): `impeller nut tightening procedure` · `impeller nut wrench` · `impeller nut torque specification`
- free (Q-c): `impeller nut torque specification` · `impeller nut tightening torque value` · `impeller nut installation torque requirement`

**N02** (null): *What's the NPSHr on this pump at the duty point?*
- facets (Q-a, Q-b): `NPSHr curve, duty point flow rate, and corresponding NPSHr value from pump performance table`
- free (Q-c): `NPSH required curve versus flow rate performance graph` · `Duty point operating conditions including flow and head specifications` · `Pump performance curve chart showing efficiency and NPSHr values`

**N03** (null): *How often should the mech seal be changed out?*
- facets (Q-a, Q-b): `replacement interval procedure for mechanical seal` · `mechanical seal replacement parts and tools` · `mechanical seal replacement frequency or service life hours`
- free (Q-c): `mechanical seal replacement interval schedule` · `mechanical seal service life hours or cycles` · `mechanical seal inspection criteria for replacement` · `mechanical seal overhaul frequency guidelines`

## 2. Reach of the sub-queries for S-25's main-channel misses at 3,000

Best rank over the question's sub-query lists (each list = top 30 reranked against the sub-query); – = not in any top 30. Main channel at 3,000 holds 7–8 windows. The ranks are per single window; scoring uses the union of the selected text, so a fragment split across two windows can be got with no single window at a low rank (S09-F8 in Q-a: Table 3 completed by window F46 next to F45/F47).

| Fragment | R2 rank | Best facet rank (Q-a/Q-b) | Best free rank (Q-c) | Got at 3,000: Q-a / Q-b / Q-c |
|---|---|---|---|---|
| S01-F3 | 18 | 4 | 2 | ✗ / ✓ / ✓ |
| S01-F4 | 8 | 7 | 8 | ✗ / ✗ / ✓ |
| S01-F5 | 8 | 7 | 8 | ✗ / ✗ / ✓ |
| S02-F6 | 45 | 7 | 1 | ✗ / ✗ / ✓ |
| S02-F8 | 8 | 5 | 5 | ✗ / ✗ / ✗ |
| S02-F9 | 9 | 1 | 2 | ✓ / ✓ / ✓ |
| S02-F10 | 14 | 5 | 3 | ✗ / ✗ / ✗ |
| S02-F11 | 38 | 24 | 8 | ✗ / ✗ / ✗ |
| S02-F12 | 24 | 25 | 15 | ✗ / ✗ / ✗ |
| S02-F13 | 24 | 25 | 15 | ✗ / ✗ / ✗ |
| S03-F3 | 32 | 20 | 1 | ✗ / ✗ / ✓ |
| S03-F4 | 19 | 20 | 16 | ✗ / ✗ / ✗ |
| S04-F1 | 12 | 3 | 3 | ✗ / ✓ / ✗ |
| S04-F5 | 12 | 3 | 3 | ✗ / ✓ / ✗ |
| S09-F8 | 42 | 18 | – | ✓ / ✗ / ✗ |

In a sub-query's top 7: facets 9/15, free 8/15.

## 3. Questions complete in S-25 that a variant loses

| Row | Budget | Lost (missing fragments) |
|---|---|---|
| Q-a | 900 | S06 (F2) |
| Q-a | 1,500 | S05 (F1, F6, F7); C04 (F1) |
| Q-b | 900 | S06 (F2) |
| Q-b | 1,500 | S05 (F1, F6, F7) |
| Q-b | 3,000 | S05 (F1) |
| Q-b | 4,500 | S04 (F4) |
| Q-c | 900 | S06 (F2) |
| Q-c | 1,500 | S05 (F2, F4, F6, F7); C04 (F1) |
| Q-c | 3,000 | C04 (F1) |
