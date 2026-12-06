# Simulation report: S0-S3 on FF-SLP-002

> **SYNTHETIC data.** Process variability (CV 0.2), transport speed (1 m/s), load/unload time (1 min) and the calendars are unvalidated placeholders. Numbers come from `scripts/run_simulation.py` (30 replications, common random numbers, 95% t-intervals, run on 2026-12-06). They describe this model, not a real plant. Full tables: `data/processed/simulation/report.md` (regenerate with the script).

## The plant is overloaded under the declared calendar
With 2 shifts x 8 h (16 working h/day) the offered load is **1.28 at D05** and **1.11 at D06** (all four layouts, because loads do not depend on the layout). Total demand is 1001 units/day; the simulated throughput is 848 [840, 855] units/day, so about 85% of demand is served and a backlog builds (about 97 batches still in the system at the end). The queue time (22.6 h) and WIP (about 1990 units) are therefore products of the 320 h horizon, not steady-state values.

A declared sensitivity calendar of 3 shifts x 8 h (same 20 days, 24 working h/day) brings offered load to 0.86 (D05) and 0.74 (D06): throughput 994 [980, 1008] units/day (about 99% of demand), lead time 9.4 h, queue time 3.2 h. I did not change any input data; the calendar is a configuration choice.

## Layout effect (paired differences vs S0, same seeds)

| Metric | S2 (CP-SAT) base | S2 3-shift | S3 base | S3 3-shift |
|---|---:|---:|---:|---:|
| Throughput, units/day | 0.000 (CI [0,0]) | 0.000 | -0.033 [-0.102, 0.035] | 0.000 |
| Lead time, h | -0.020 [-0.021, -0.018] | -0.020 | -0.010 | -0.010 |
| Loaded distance, m/day | -1781 [-1795, -1767] | -2131 | -873 | -1069 |
| Handling cost, currency/day | -194 [-195, -192] | -231 | -94 | -115 |
| Transporter utilization | -0.021 | -0.016 | -0.010 | -0.008 |

S1 (CRAFT) is identical to S0 in every replication, as expected: it returned the baseline layout.

## Reading these results
1. **Distance and handling cost fall as the optimizer intended.** S2 cuts simulated loaded distance by about 30% and handling cost by about 30% (642 to 448 currency/day), consistent with the 33% reduction in handling cost per day predicted by the Phase 3 objective (707.8 to 476.1; the simulation counts only routing transitions, so the two are close but not identical).
2. **Throughput does not change.** Throughput is limited by D05/D06 (base calendar) and by demand (3-shift calendar). Transporters are used only 12 to 14% of the time and never queue (mean transport wait about 0.00004 h). Shorter distance reduces lead time by 0.020 h (1.2 minutes out of 28.7 h in the base calendar, 9.4 h in the 3-shift one). The paired CI excludes zero, but the effect is practically negligible. Statistical significance here only reflects the tight pairing under common random numbers.
3. **Layout S3 sits between S0 and S2 on every distance metric** and has no throughput effect either.
4. **Consequence for decisions:** under this model, relocating departments pays off only through handling cost and distance. It does not relieve the real bottleneck. Adding capacity at D05/D06 (or a third shift) would matter far more than the layout, but that conclusion depends on placeholder times and is not a recommendation.

## Precision
Relative half-widths of the base-calendar S0 intervals: throughput 0.9%, loaded distance 0.8%, handling cost 0.8%, transporter utilization 0.8%, lead time 6.2%, queue time 7.8%, WIP 7.1%. Thirty replications are enough for the throughput and distance metrics; lead time, queue and WIP are wider because the backlog makes them depend strongly on the horizon.

## Not covered
Validation against real data, warm-up and steady-state analysis, transporter congestion, buffer limits, S4 (demand sensitivity), dispatching rules.
